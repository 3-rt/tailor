from collections.abc import Callable

from mcp.server import MCPServer
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.library.embedder import Embedder, get_embedder
from app.mcp.tools import register_tools
from app.queue import get_redis

INSTRUCTIONS = """Tailor is Basil's job-application copilot.

Send it a posting with ingest_job, watch the board with get_pipeline, read grounded answers with
get_drafts, and teach it a writing rule with add_memory. Nothing here submits an application: every
answer is drafted for Basil to review and approve.

Every factual claim in a generated answer is cited to an entry in Basil's verified experience
library. Claims listed in unsupported_claims are flagged rather than trusted. Never present an
answer as final without saying which claims were flagged."""


def build_mcp_server(
    *,
    sessions: Callable[[], Session] = SessionLocal,
    redis_factory: Callable[[], object] = get_redis,
    embedder_factory: Callable[[], Embedder] = get_embedder,
) -> MCPServer:
    server = MCPServer(
        name="tailor",
        version="0.1.0",
        instructions=INSTRUCTIONS,
    )
    register_tools(
        server,
        sessions=sessions,
        redis_factory=redis_factory,
        embedder_factory=embedder_factory,
    )
    return server
