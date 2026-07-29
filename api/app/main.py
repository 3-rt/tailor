from dataclasses import asdict

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from app.db import get_session
from app.library.embedder import get_embedder
from app.library.search import search_library

app = FastAPI(title="Tailor API")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/library/search")
def library_search(q: str, k: int = 8, session: Session = Depends(get_session)) -> list[dict]:
    return [asdict(r) for r in search_library(session, get_embedder(), q, k)]
