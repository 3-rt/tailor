from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.library.embedder import Embedder

# Small on purpose. This corpus is one person's accumulated preferences, not a document store, so a
# wider k mostly adds older and less relevant rules to every prompt and pays tokens for them on every
# question.
DRAFT_K = 6
TAILOR_K = 4
GENERATIVE_MEMORY_TYPES = ("voice_rule", "preference")

# Scope and safe generative types are filtered inside the query rather than afterwards, for the same
# reason the library search filters `verified` inside its CTEs: inapplicable rows must not consume k
# slots. Fact memories stay in the ledger, but cannot enter prompts until claims can be validated.
SQL = """
SELECT id, type, scope, content,
       1 - (embedding <=> CAST(:qvec AS vector)) AS similarity
FROM memories
WHERE active
  AND scope = ANY(CAST(:scopes AS text[]))
  AND type = ANY(CAST(:types AS text[]))
ORDER BY embedding <=> CAST(:qvec AS vector)
LIMIT :k
"""


@dataclass(frozen=True)
class RetrievedMemory:
    memory_id: str
    type: str
    scope: str
    content: str
    similarity: float


def applicable_scopes(company: str | None, role: str | None) -> list[str]:
    """Global memories plus the two scopes this posting opts into.

    An allowlist rather than a ranking hint: a memory the extractor scoped to one company must not
    leak into an application to anyone else, and ranking alone would eventually let it.
    """
    scopes = ["global"]
    if company:
        scopes.append(f"company:{company}")
    if role:
        scopes.append(f"role:{role}")
    return scopes


def retrieve_memories(
    session: Session,
    embedder: Embedder,
    query: str,
    *,
    company: str | None,
    role: str | None,
    k: int = DRAFT_K,
) -> list[RetrievedMemory]:
    """Active memories safe to inject for this job, nearest first.

    Deliberately has no similarity floor. The corpus is tiny and there is no labelled data to pick a
    threshold from, so a number here would be invented rather than measured. Day 6's retrieval eval
    is where a cut-off earns its place. Fact memories are stored and visible but excluded here until
    claim-level validation can prove their free text against verified library entries.
    """
    qvec = embedder.embed([query])[0]
    rows = session.execute(
        text(SQL),
        {
            "qvec": str(qvec),
            "scopes": applicable_scopes(company, role),
            "types": list(GENERATIVE_MEMORY_TYPES),
            "k": k,
        },
    ).all()
    return [
        RetrievedMemory(
            memory_id=str(row.id),
            type=row.type,
            scope=row.scope,
            content=row.content,
            similarity=float(row.similarity),
        )
        for row in rows
    ]


def format_memories(memories: list[RetrievedMemory]) -> str:
    return "\n".join(f"- [{m.type}] {m.content}" for m in memories)
