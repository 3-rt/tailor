from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from app.db import get_session
from app.library.embedder import get_embedder
from app.library.search import search_library
from app.routes.jobs import router as jobs_router
from app.routes.review import router as review_router

app = FastAPI(title="Tailor API")
app.include_router(jobs_router)
app.include_router(review_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/library/search")
def library_search(
    q: str, k: int = 8, verified_only: bool = False, session: Session = Depends(get_session)
) -> list[dict]:
    """Debug view over the library. Defaults to showing unverified entries too, unlike the pipeline."""
    return [
        {
            "entry_id": r.entry_id,
            "source_ref": r.source_ref,
            "title": r.title,
            "snippet": r.content[:300],
            "source": r.source,
            "category": r.category,
            "verified": r.verified,
            "score": r.score,
        }
        for r in search_library(session, get_embedder(), q, k=k, verified_only=verified_only)
    ]
