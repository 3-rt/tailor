import uuid
from collections.abc import Callable
from typing import Literal

from mcp.server import MCPServer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.jobs import BOARD_STATUSES, queue_job, save_job
from app.library.embedder import Embedder
from app.models import Job, Memory, ProfileFact
from app.review import latest_drafts, latest_edit

MemoryType = Literal["voice_rule", "fact", "preference"]


class SavedJob(BaseModel):
    job_id: str
    status: str
    source_kind: str
    queued: bool
    duplicate_of: str | None = None


class PipelineCard(BaseModel):
    job_id: str
    status: str
    run_status: str
    company: str | None = None
    role: str | None = None
    question_count: int


class Pipeline(BaseModel):
    counts: dict[str, int]
    jobs: list[PipelineCard]


class DraftAnswer(BaseModel):
    question: str
    answer: str
    version: int
    word_limit: int | None = None
    char_limit: int | None = None
    over_limit: bool
    citations: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)


class JobDrafts(BaseModel):
    job_id: str
    company: str | None = None
    role: str | None = None
    status: str
    answers: list[DraftAnswer] = Field(default_factory=list)


class StoredMemory(BaseModel):
    memory_id: str
    type: str
    scope: str
    content: str


class ProfileFactOut(BaseModel):
    key: str
    label: str
    value: str


class ProfileFacts(BaseModel):
    facts: list[ProfileFactOut] = Field(default_factory=list)


def _job_or_raise(session: Session, job_id: str) -> Job:
    try:
        pk = uuid.UUID(job_id)
    except ValueError as exc:
        raise ValueError(f"no job with id {job_id}") from exc
    job = session.get(Job, pk)
    if job is None:
        raise ValueError(f"no job with id {job_id}")
    return job


def register_tools(
    server: MCPServer,
    *,
    sessions: Callable[[], Session],
    redis_factory: Callable[[], object],
    embedder_factory: Callable[[], Embedder],
) -> None:
    """Register every tool against injected dependencies.

    The dependencies are parameters rather than module-level singletons for the same reason the
    pipeline nodes take NodeDeps: it is what lets the tools be tested against the test database
    without a running server or a live Redis.
    """

    @server.tool()
    def ingest_job(source: str, run: bool = False) -> SavedJob:
        """Save a job posting from a URL or pasted text.

        Saves into the Saved column without starting work. Pass run=true to also queue the
        four-stage pipeline. Reports duplicate_of when the identical source was saved before.
        """
        cleaned = source.strip()
        if not cleaned:
            raise ValueError("source must not be empty")
        with sessions() as session:
            job, existing = save_job(session, cleaned)
            queued = False
            if run:
                queue_job(session, redis_factory(), job)
                queued = True
            return SavedJob(
                job_id=str(job.id),
                status=job.status,
                source_kind=job.source_kind,
                queued=queued,
                duplicate_of=str(existing.id) if existing else None,
            )

    @server.tool()
    def get_pipeline() -> Pipeline:
        """List every application on the board with a count per column."""
        with sessions() as session:
            jobs = session.scalars(
                select(Job).order_by(Job.created_at.desc(), Job.id.desc())
            ).all()
            counts = {status: 0 for status in BOARD_STATUSES}
            cards: list[PipelineCard] = []
            for job in jobs:
                counts[job.status] = counts.get(job.status, 0) + 1
                parsed = job.state.get("parsed") or {}
                cards.append(
                    PipelineCard(
                        job_id=str(job.id),
                        status=job.status,
                        run_status=job.run_status,
                        company=job.company,
                        role=job.role,
                        question_count=len(parsed.get("questions", [])),
                    )
                )
            return Pipeline(counts=counts, jobs=cards)

    @server.tool()
    def get_drafts(job_id: str) -> JobDrafts:
        """Read the current answer to every application question for one job.

        Returns the accepted text when Basil has edited an answer, otherwise the generated draft.
        Each citation reads "claim [source_ref]"; unsupported_claims are claims no verified library
        entry backs.
        """
        with sessions() as session:
            job = _job_or_raise(session, job_id)
            answers: list[DraftAnswer] = []
            for draft in latest_drafts(session, job):
                edit = latest_edit(session, draft.id)
                answers.append(
                    DraftAnswer(
                        question=draft.question,
                        answer=edit.after_text if edit is not None else draft.answer,
                        version=draft.version,
                        word_limit=draft.word_limit,
                        char_limit=draft.char_limit,
                        over_limit=draft.over_limit,
                        citations=[
                            f"{citation.get('claim')} [{citation.get('source_ref')}]"
                            for citation in draft.citations
                        ],
                        unsupported_claims=list(draft.unsupported_claims),
                    )
                )
            return JobDrafts(
                job_id=str(job.id),
                company=job.company,
                role=job.role,
                status=job.status,
                answers=answers,
            )

    @server.tool()
    def add_memory(
        text: str,
        type: MemoryType = "preference",
        scope: str = "global",
    ) -> StoredMemory:
        """Teach Tailor one reusable rule about how to write for Basil.

        Use voice_rule for style, fact for a correction about Basil, preference for emphasis. Keep
        scope global unless the rule is genuinely specific, in which case use company:<name> or
        role:<name>. The rule is retrieved into future resumes and answers as an instruction; it can
        never become a citation.
        """
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("memory text must not be blank")
        with sessions() as session:
            memory = Memory(
                type=type,
                scope=scope,
                content=cleaned,
                embedding=embedder_factory().embed([cleaned])[0],
            )
            session.add(memory)
            session.commit()
            return StoredMemory(
                memory_id=str(memory.id),
                type=memory.type,
                scope=memory.scope,
                content=memory.content,
            )

    @server.tool()
    def get_profile_facts() -> ProfileFacts:
        """Read Basil's curated answers to standard application form fields.

        Work authorization, sponsorship, salary expectation, links and EEO answers. These are stored
        facts, never generated. Use them verbatim and never guess a value that is not listed.
        """
        with sessions() as session:
            rows = session.scalars(
                select(ProfileFact).order_by(ProfileFact.label, ProfileFact.key)
            ).all()
            return ProfileFacts(
                facts=[
                    ProfileFactOut(key=row.key, label=row.label, value=row.value)
                    for row in rows
                ]
            )
