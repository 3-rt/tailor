from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.library.embedder import Embedder

RRF_K = 60
CANDIDATES = 20

SQL = """
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r
    FROM library_entries
    ORDER BY embedding <=> CAST(:qvec AS vector)
    LIMIT :cand
),
fts AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank(tsv, plainto_tsquery('english', :q)) DESC) AS r
    FROM library_entries
    WHERE tsv @@ plainto_tsquery('english', :q)
    ORDER BY r
    LIMIT :cand
)
SELECT e.id, e.title, e.content, e.source, e.verified,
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
    title: str
    snippet: str
    source: str
    verified: bool
    score: float


def search_library(session: Session, embedder: Embedder, query: str, k: int = 8) -> list[SearchResult]:
    qvec = embedder.embed([query])[0]
    rows = session.execute(
        text(SQL), {"qvec": str(qvec), "q": query, "cand": CANDIDATES, "rrf": RRF_K, "k": k}
    ).all()
    return [
        SearchResult(str(r.id), r.title, r.content[:300], r.source, r.verified, float(r.score))
        for r in rows
    ]
