import json
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.library.embedder import Embedder
from app.models import LibraryEntry
from app.pipeline.state import ParsedJD, Question, ResearchBrief


class SnapshotEntry(BaseModel):
    """One verified library entry, without its embedding.

    Embeddings are recomputed on install rather than committed: they are large, they are opaque in a
    diff, and they would pin the corpus to whichever embedding model was current the day it was
    exported.
    """

    source_ref: str
    title: str
    content: str
    source: str
    category: str | None = None
    details: dict = Field(default_factory=dict)
    verified: bool = True


class EvalCase(BaseModel):
    """One application question in the context of one real posting.

    Deliberately the parsed JD rather than raw posting prose: the harness evaluates the draft stage,
    and feeding raw text would make every score depend on ingest parsing and live web research too.
    """

    case_id: str
    company: str
    role: str
    requirements: list[str] = Field(default_factory=list)
    brief: str
    question: str
    word_limit: int | None = None
    char_limit: int | None = None


class RetrievalCase(BaseModel):
    """A query and the entries that should come back for it.

    Keyed on source_ref because entry ids are regenerated on every re-import, which would silently
    decay an id-keyed label file to zero recall.
    """

    case_id: str
    query: str
    relevant_refs: list[str]


class VoiceSample(BaseModel):
    question: str
    answer: str


def corpus_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "evals" / "corpus"


def labels_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "evals" / "labels"


def baselines_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "evals" / "baselines"


def _read_jsonl(jsonl_path: Path) -> list[dict]:
    if not jsonl_path.exists():
        return []
    rows = []
    for number, line in enumerate(jsonl_path.read_text().splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{jsonl_path.name} line {number} is not valid JSON: {exc}"
            ) from exc
    return rows


def _require_unique(items: list, field: str, name: str) -> None:
    seen = set()
    for item in items:
        value = getattr(item, field)
        if value in seen:
            raise ValueError(f"{name} has a duplicate {field}: {value}")
        seen.add(value)


def load_snapshot(path: Path | None = None) -> list[SnapshotEntry]:
    """Load the library corpus and reject a missing private snapshot.

    A fresh clone or CI run without the secret has no real snapshot. Treating that as an empty
    library would quietly report zero recall and unsupported claims as though they were measured.
    """
    path = path or corpus_dir() / "library_snapshot.jsonl"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing. It is gitignored on purpose because it holds Basil's real library. "
            "Locally: `python -m app.evals.cli export-library`. "
            "In CI: set the TAILOR_EVAL_CORPUS secret and run `unpack-secret` first."
        )
    entries = [SnapshotEntry.model_validate(row) for row in _read_jsonl(path)]
    _require_unique(entries, "source_ref", "library_snapshot.jsonl")
    return entries


def load_cases(path: Path | None = None) -> list[EvalCase]:
    cases = [
        EvalCase.model_validate(row)
        for row in _read_jsonl(path or corpus_dir() / "jd_cases.jsonl")
    ]
    _require_unique(cases, "case_id", "jd_cases.jsonl")
    return cases


def load_retrieval_cases(
    path: Path | None = None,
    known_refs: set[str] | None = None,
) -> list[RetrievalCase]:
    """Load retrieval labels and reject references that do not exist."""
    cases = [
        RetrievalCase.model_validate(row)
        for row in _read_jsonl(path or corpus_dir() / "retrieval_cases.jsonl")
    ]
    _require_unique(cases, "case_id", "retrieval_cases.jsonl")
    for case in cases:
        if not case.relevant_refs:
            raise ValueError(f"retrieval case {case.case_id} labels no relevant entries")
        if known_refs is None:
            continue
        for ref in case.relevant_refs:
            if ref not in known_refs:
                raise ValueError(
                    f"retrieval case {case.case_id} names an unknown entry: {ref}"
                )
    return cases


def load_voice_samples(path: Path | None = None) -> list[VoiceSample]:
    return [
        VoiceSample.model_validate(row)
        for row in _read_jsonl(path or corpus_dir() / "voice_samples.jsonl")
    ]


def install_snapshot(
    session: Session,
    embedder: Embedder,
    entries: list[SnapshotEntry],
) -> int:
    """Replace the library in this eval or test database with the supplied snapshot."""
    existing = session.scalars(select(LibraryEntry)).all()
    for row in existing:
        session.delete(row)
    session.flush()

    vectors = (
        embedder.embed([f"{entry.title}\n{entry.content}" for entry in entries])
        if entries
        else []
    )
    for entry, vector in zip(entries, vectors, strict=True):
        session.add(
            LibraryEntry(
                source=entry.source,
                source_ref=entry.source_ref,
                title=entry.title,
                content=entry.content,
                category=entry.category,
                details=entry.details,
                verified=entry.verified,
                embedding=vector,
            )
        )
    session.flush()
    return len(entries)


def case_to_parsed(case: EvalCase) -> ParsedJD:
    return ParsedJD(
        company=case.company,
        role=case.role,
        requirements=list(case.requirements),
        questions=[
            Question(
                text=case.question,
                word_limit=case.word_limit,
                char_limit=case.char_limit,
            )
        ],
    )


def case_to_brief(case: EvalCase) -> ResearchBrief:
    """Return the fixed brief that keeps draft-stage eval runs comparable."""
    return ResearchBrief(summary=case.brief)
