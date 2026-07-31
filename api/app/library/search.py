from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.library.embedder import Embedder

RRF_K = 60
CANDIDATES = 20

# The verified filter sits inside both candidate CTEs rather than on the outer query. Filtering after
# the fact would let unverified rows consume candidate slots and silently shrink the pool the ranking
# actually sees.
SQL = """
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r
    FROM library_entries
    WHERE (NOT CAST(:verified_only AS boolean) OR verified)
      AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text))
    ORDER BY embedding <=> CAST(:qvec AS vector)
    LIMIT :cand
),
fts AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank(tsv, plainto_tsquery('english', :q)) DESC) AS r
    FROM library_entries
    WHERE tsv @@ plainto_tsquery('english', :q)
      AND (NOT CAST(:verified_only AS boolean) OR verified)
      AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text))
    ORDER BY r
    LIMIT :cand
)
SELECT e.id, e.source_ref, e.title, e.content, e.source, e.verified,
       e.category, e.details,
       COALESCE(1.0 / (:rrf + vec.r), 0) + COALESCE(1.0 / (:rrf + fts.r), 0) AS score
FROM library_entries e
LEFT JOIN vec ON vec.id = e.id
LEFT JOIN fts ON fts.id = e.id
WHERE vec.id IS NOT NULL OR fts.id IS NOT NULL
ORDER BY score DESC
LIMIT :k
"""


@dataclass(frozen=True)
class SearchResult:
    entry_id: str
    source_ref: str
    title: str
    content: str
    source: str
    verified: bool
    score: float
    category: str | None = None
    details: dict[str, object] = field(default_factory=dict)


def format_search_results(results: list[SearchResult]) -> str:
    return "\n\n".join(
        f"[{result.entry_id}] {result.title} ({result.source_ref})\n"
        f"{result.content}"
        for result in results
    )


def search_library(
    session: Session,
    embedder: Embedder,
    query: str,
    *,
    k: int = 8,
    verified_only: bool,
    category: str | None = None,
) -> list[SearchResult]:
    """Hybrid RRF search over the library.

    `verified_only` is deliberately required. Drafts may only cite entries Basil has approved, and a
    default here would eventually let an unapproved GitHub entry become a citation in a real
    application without anyone choosing that.
    """
    qvec = embedder.embed([query])[0]
    rows = session.execute(
        text(SQL),
        {
            "qvec": str(qvec),
            "q": query,
            "cand": CANDIDATES,
            "rrf": RRF_K,
            "k": k,
            "verified_only": verified_only,
            "category": category,
        },
    ).all()
    return [
        SearchResult(
            entry_id=str(row.id),
            source_ref=row.source_ref,
            title=row.title,
            content=row.content,
            source=row.source,
            verified=row.verified,
            score=float(row.score),
            category=row.category,
            details=row.details or {},
        )
        for row in rows
    ]
