import contextlib
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from app.db import get_session
from app.library.embedder import get_embedder
from app.library.search import search_library
from app.mcp.auth import BearerToken
from app.mcp.server import build_mcp_server
from app.routes.jobs import router as jobs_router
from app.routes.review import router as review_router


def health() -> dict:
    return {"status": "ok"}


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


def create_app() -> FastAPI:
    mcp_server = build_mcp_server()
    # stateless_http because a single-user server gains nothing from server-side session affinity and
    # loses the ability to run behind more than one task on Day 7.
    mcp_app = mcp_server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
    )

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # The session manager owns the task group every MCP connection runs in, so it has to stay open
        # for the life of the process rather than per request.
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(title="Tailor API", lifespan=lifespan)
    app.include_router(jobs_router)
    app.include_router(review_router)
    app.mount("/mcp", BearerToken(mcp_app))
    app.get("/health")(health)
    app.get("/library/search")(library_search)
    return app


app = create_app()
