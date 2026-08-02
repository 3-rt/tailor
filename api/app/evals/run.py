import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.orm import Session

from app.config import settings
from app.evals.corpus import (
    EvalCase,
    VoiceSample,
    case_to_brief,
    case_to_parsed,
)
from app.evals.judge import AXES, judge_answer
from app.evals.retrieval import RetrievalReport
from app.library.embedder import Embedder
from app.library.search import search_library
from app.models import Job
from app.pipeline.deps import NodeDeps
from app.pipeline.nodes.draft import RETRIEVAL_K, draft_node
from app.pipeline.state import JobState

DEFAULT_DATABASE_PORTS = {"postgresql": 5432}


@dataclass(frozen=True)
class CitedEvidence:
    claim: str
    source_ref: str
    title: str
    content: str

    def to_dict(self) -> dict:
        return {
            "claim": self.claim,
            "source_ref": self.source_ref,
            "title": self.title,
            "content": self.content,
        }


@dataclass(frozen=True)
class CaseOutcome:
    case_id: str
    question: str = ""
    requirements: list[str] = field(default_factory=list)
    answer: str = ""
    cited_evidence: list[CitedEvidence] = field(default_factory=list)
    unsupported_claims: list[str] = field(default_factory=list)
    over_limit: bool = False
    scores: dict[str, int] = field(default_factory=dict)
    rationales: dict[str, str] = field(default_factory=dict)
    error: str | None = None

    @property
    def citation_count(self) -> int:
        return len(self.cited_evidence)

    @property
    def unsupported_count(self) -> int:
        return len(self.unsupported_claims)

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "question": self.question,
            "requirements": self.requirements,
            "answer": self.answer,
            "cited_evidence": [item.to_dict() for item in self.cited_evidence],
            "unsupported_claims": self.unsupported_claims,
            "citation_count": self.citation_count,
            "unsupported_count": self.unsupported_count,
            "over_limit": self.over_limit,
            "scores": self.scores,
            "rationales": self.rationales,
            "error": self.error,
        }


@dataclass(frozen=True)
class EvalReport:
    generated_at: str
    model: str
    judge_model: str
    case_count: int
    voice_corpus_size: int
    outcomes: list[CaseOutcome]
    retrieval: RetrievalReport | None = None

    @property
    def failed_cases(self) -> int:
        return sum(outcome.error is not None for outcome in self.outcomes)

    @property
    def answers_with_unsupported_claims(self) -> int:
        return sum(outcome.unsupported_count > 0 for outcome in self.outcomes)

    @property
    def answers_over_limit(self) -> int:
        return sum(outcome.over_limit for outcome in self.outcomes)

    def axis_scores(self, axis: str) -> list[int]:
        return [
            outcome.scores[axis]
            for outcome in self.outcomes
            if axis in outcome.scores
        ]

    def axis_mean(self, axis: str) -> float | None:
        scores = self.axis_scores(axis)
        return sum(scores) / len(scores) if scores else None

    def skipped_axes(self) -> list[str]:
        return [axis for axis in AXES if not self.axis_scores(axis)]

    def to_dict(self) -> dict:
        axes = {}
        for axis in AXES:
            scores = self.axis_scores(axis)
            if not scores:
                continue
            axes[axis] = {
                "mean": sum(scores) / len(scores),
                "min": min(scores),
                "max": max(scores),
                "n": len(scores),
            }
        return {
            "generated_at": self.generated_at,
            "model": self.model,
            "judge_model": self.judge_model,
            "evaluates": "draft stage only",
            "case_count": self.case_count,
            "failed_cases": self.failed_cases,
            "voice_corpus_size": self.voice_corpus_size,
            "axes": axes,
            "skipped_axes": self.skipped_axes(),
            "deterministic": {
                "answers_with_unsupported_claims": (
                    self.answers_with_unsupported_claims
                ),
                "answers_over_limit": self.answers_over_limit,
                "mean_citations_per_answer": (
                    sum(outcome.citation_count for outcome in self.outcomes)
                    / len(self.outcomes)
                    if self.outcomes
                    else 0.0
                ),
            },
            "retrieval": self.retrieval.to_dict() if self.retrieval else None,
            "outcomes": [outcome.to_dict() for outcome in self.outcomes],
        }


def _database_target(url: URL) -> tuple[str, str | None, int | None, str]:
    database = url.database
    if not database:
        raise ValueError("database URL must include a database name")
    backend = url.get_backend_name()
    host = url.host.casefold() if url.host else None
    port = url.port or DEFAULT_DATABASE_PORTS.get(backend)
    return backend, host, port, database


def evals_engine() -> Engine:
    """Create and migrate the dedicated eval database, then return its engine."""
    live_url = make_url(settings.database_url)
    evals_url = make_url(settings.evals_database_url)
    if _database_target(live_url) == _database_target(evals_url):
        raise ValueError(
            "EVALS_DATABASE_URL must target a different database from DATABASE_URL"
        )

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    database_name = evals_url.database
    if not database_name:
        raise ValueError("EVALS_DATABASE_URL must include a database name")
    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": database_name},
        ).scalar()
        if not exists:
            quoted_name = connection.dialect.identifier_preparer.quote(
                database_name
            )
            connection.execute(text(f"CREATE DATABASE {quoted_name}"))
    admin.dispose()

    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", settings.evals_database_url)
    command.upgrade(config, "head")
    return create_engine(settings.evals_database_url)


def _run_one(
    session: Session,
    llm,
    embedder: Embedder,
    case: EvalCase,
    artifacts_dir: Path,
) -> tuple[JobState, list]:
    """Draft one case through the production node and delete its throwaway job."""
    job = Job(
        id=uuid.uuid4(),
        source_kind="text",
        source_value=f"eval:{case.case_id}",
        status="saved",
        run_status="idle",
    )
    session.add(job)
    session.flush()

    parsed = case_to_parsed(case)
    state = JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value=f"eval:{case.case_id}",
        parsed=parsed,
        brief=case_to_brief(case),
    )
    dependencies = NodeDeps(
        llm=llm,
        session=session,
        embedder=embedder,
        artifacts_dir=artifacts_dir,
    )
    try:
        result, _usage = draft_node(state, dependencies)
        entries = search_library(
            session,
            embedder,
            f"{parsed.role} {case.question}",
            k=RETRIEVAL_K,
            verified_only=True,
        )
        return result, entries
    finally:
        session.delete(job)
        session.flush()


def run_eval(
    session: Session,
    llm,
    judge_llm,
    embedder: Embedder,
    cases: list[EvalCase],
    voice_samples: list[VoiceSample],
    *,
    artifacts_dir: Path | None = None,
    retrieval_report: RetrievalReport | None = None,
) -> EvalReport:
    """Draft and score every case while isolating failures to one outcome."""
    artifacts_dir = artifacts_dir or Path(settings.artifacts_dir)
    outcomes: list[CaseOutcome] = []

    for case in cases:
        try:
            state, entries = _run_one(
                session,
                llm,
                embedder,
                case,
                artifacts_dir,
            )
        except Exception as exc:  # noqa: BLE001
            outcomes.append(
                CaseOutcome(
                    case_id=case.case_id,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
            continue

        if state.failed_node is not None or not state.answers:
            outcomes.append(
                CaseOutcome(
                    case_id=case.case_id,
                    error=state.error or "draft node produced no answer",
                )
            )
            continue

        answer = state.answers[0]
        entries_by_id = {entry.entry_id: entry for entry in entries}
        verdict = judge_answer(
            judge_llm,
            case,
            answer,
            entries,
            voice_samples,
        )
        outcomes.append(
            CaseOutcome(
                case_id=case.case_id,
                question=case.question,
                requirements=list(case.requirements),
                answer=answer.answer,
                cited_evidence=[
                    CitedEvidence(
                        claim=citation.claim,
                        source_ref=citation.source_ref,
                        title=entries_by_id[citation.entry_id].title,
                        content=entries_by_id[citation.entry_id].content,
                    )
                    for citation in answer.citations
                ],
                unsupported_claims=list(answer.unsupported_claims),
                over_limit=answer.over_limit,
                scores=verdict.scores,
                rationales=verdict.rationales,
                error=verdict.error,
            )
        )

    return EvalReport(
        generated_at=datetime.now(UTC).isoformat(),
        model=settings.anthropic_model,
        judge_model=settings.judge_model,
        case_count=len(cases),
        voice_corpus_size=len(voice_samples),
        outcomes=outcomes,
        retrieval=retrieval_report,
    )
