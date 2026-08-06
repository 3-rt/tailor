import contextlib
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.library.embedder import get_embedder
from app.library.search import search_library
from app.mcp.auth import BearerToken
from app.mcp.server import build_mcp_server
from app.queue import get_redis
from app.routes.jobs import router as jobs_router
from app.routes.review import router as review_router


def health() -> dict:
    """Liveness. Deliberately dependency-free.

    The ALB replaces a task whose liveness probe fails. If this consulted the database, a database
    blip would cycle every task instead of reporting a degraded service, turning a recoverable
    outage into a restart loop. Dependency state belongs in `/health/ready`.
    """
    return {"status": "ok"}


def health_ready(
    session: Session = Depends(get_session),
    redis=Depends(get_redis),
):
    """Readiness: can this task actually serve a pipeline run right now?

    Names which components failed and nothing else. Exception text here would leak the RDS hostname,
    the Redis endpoint, and occasionally credential errors to anything that can route to the task.
    """
    failed: list[str] = []

    try:
        session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        failed.append("database")

    try:
        redis.ping()
    except Exception:  # noqa: BLE001
        failed.append("redis")

    try:
        artifacts = Path(settings.artifacts_dir)
        artifacts.mkdir(parents=True, exist_ok=True)
        # Existence is not enough: an EFS mount can be present and read-only, and compiled resumes
        # would then fail at the end of a pipeline run instead of here. Writing and immediately
        # removing a zero-byte file is the cheapest honest check.
        with tempfile.NamedTemporaryFile(dir=artifacts, delete=True):
            pass
    except Exception:  # noqa: BLE001
        failed.append("artifacts")

    if failed:
        return JSONResponse(
            {"status": "not_ready", "failed": failed}, status_code=503
        )
    return {"status": "ready"}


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
        # DNS-rebinding protection stays on, so every Host and Origin that should be answered has to
        # be named explicitly. Behind the ALB the Host arrives as the public hostname and from the
        # web task as the Cloud Map name, so both live in the deployed allowlist. Disabling this to
        # get a smoke test through would leave the bearer token reachable from any hostname that
        # resolves to the task.
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=settings.mcp_hosts,
            allowed_origins=settings.mcp_origins,
        ),
        host="0.0.0.0",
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
    app.get("/health/ready")(health_ready)
    app.get("/library/search")(library_search)
    return app


app = create_app()
