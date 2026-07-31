import json
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import redis as redis_lib
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.memory.worker import process_memory
from app.models import Job
from app.pipeline.deps import NodeDeps
from app.pipeline.events import record_event
from app.pipeline.graph import run_pipeline

QUEUE_KEY = "tailor:runs"
PROCESSING_KEY = "tailor:runs:processing"

# How long one blocking pop waits on the server for a job to arrive.
BLOCK_SECONDS = 5
# redis-py 8 defaults socket_timeout to 5s, so a 5s blocking pop races its own socket read and loses.
# The read timeout has to outlast the block, with margin, or every empty poll raises.
SOCKET_TIMEOUT_SECONDS = BLOCK_SECONDS + 5


@lru_cache(maxsize=1)
def get_redis() -> redis_lib.Redis:
    # Cached like get_client in llm.py: this is a FastAPI dependency, and from_url builds a whole
    # connection pool per call, so the API would open one for every single LPUSH without this.
    return redis_lib.Redis.from_url(
        settings.redis_url, decode_responses=True, socket_timeout=SOCKET_TIMEOUT_SECONDS
    )


@dataclass(frozen=True)
class WorkItem:
    kind: Literal["pipeline", "memory"]
    id: str
    raw: str


def decode_work(raw: str) -> WorkItem:
    """Accept current tagged items and pre-Day-4 raw job UUIDs."""
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        return WorkItem(kind="pipeline", id=raw, raw=raw)
    kind = body.get("kind") if isinstance(body, dict) else None
    id = body.get("id") if isinstance(body, dict) else None
    if kind not in {"pipeline", "memory"} or not isinstance(id, str):
        raise ValueError(f"invalid work item: {raw}")
    return WorkItem(kind=kind, id=id, raw=raw)


def enqueue_raw(redis_client, raw: str) -> None:
    redis_client.lpush(QUEUE_KEY, raw)


def dequeue(redis_client, timeout: int = BLOCK_SECONDS) -> str | None:
    try:
        item = redis_client.blmove(QUEUE_KEY, PROCESSING_KEY, timeout, src="RIGHT", dest="LEFT")
    except redis_lib.TimeoutError:
        # A read timeout during a blocking pop means nothing was popped. Treat it as an empty queue
        # so a slow round trip makes the worker poll again rather than crash.
        return None
    if item is None:
        return None
    return item


def acknowledge(redis_client, job_id: str) -> None:
    redis_client.lrem(PROCESSING_KEY, 1, job_id)


def recover_pending(redis_client) -> int:
    recovered = 0
    while redis_client.lmove(PROCESSING_KEY, QUEUE_KEY, src="RIGHT", dest="LEFT") is not None:
        recovered += 1
    return recovered


def claim(session: Session, job_id: str) -> Job | None:
    """Claim one queued pipeline run without mutating its board column.

    This is the idempotency key for the whole pipeline: only a run someone explicitly queued is
    claimable, so a duplicate queue entry is a no-op rather than a second concurrent run.
    """
    try:
        pk = uuid.UUID(job_id)
    except ValueError:
        return None

    job = session.get(Job, pk, with_for_update=True)
    if job is None or job.run_status != "queued":
        return None
    job.run_status = "running"
    job.current_stage = None
    session.flush()
    return job


def recover_orphans(session: Session) -> int:
    """Mark runs owned by a dead worker retryable while preserving board state.

    A SIGKILL, an OOM, or a container restart skips process_one's failure handler, so the row keeps a
    `running` lifecycle that claim() will never accept again and only a manual database edit could
    clear. This deployment runs a single worker, and that is what makes the sweep safe: when the
    worker boots, no run is in progress, so every running row belongs to a process that is already
    gone. The checkpoint in jobs.state survives, so a re-queued run resumes at the node that was
    interrupted rather than starting over.
    """
    orphans = session.scalars(
        select(Job).where(Job.run_status == "running")
    ).all()
    for job in orphans:
        job.run_status = "failed"
        # The SSE contract is that a run always ends on a terminal frame, and this is the moment the
        # interrupted run is known to be over, so a stream still open on it can stop waiting.
        record_event(
            session,
            job.id,
            "run.failed",
            node=job.current_stage,
            data={"error": "worker restarted mid-run"},
        )
    session.commit()
    return len(orphans)


def _process_pipeline(
    session: Session,
    job_id: str,
    llm_client,
    embedder,
) -> bool:
    job = claim(session, job_id)
    if job is None:
        return False
    session.commit()

    deps = NodeDeps(
        llm=llm_client,
        session=session,
        embedder=embedder,
        artifacts_dir=Path(settings.artifacts_dir),
    )
    try:
        run_pipeline(session, job, deps)
    except Exception:
        # The pipeline handles LLM failures itself, so reaching here means something unexpected broke.
        # Release the claim so the job is retryable instead of stuck in `running` forever.
        session.rollback()
        stuck = session.get(Job, job.id)
        if stuck is not None:
            stuck.run_status = "failed"
            session.commit()
        raise
    return True


def process_one(
    session: Session,
    redis_client,
    llm_client,
    embedder,
) -> bool:
    """Pop one work item and run it. Returns False when the queue was empty.

    Acknowledgement removes the byte-identical item from the processing list, so the raw string is
    what travels; only the decoded id addresses a row. One shared `finally` owns the acknowledgement
    so neither branch can drop or repeat it.
    """
    raw = dequeue(redis_client)
    if raw is None:
        return False
    try:
        item = decode_work(raw)
    except ValueError:
        # An item nothing can route would otherwise be recovered and retried forever.
        acknowledge(redis_client, raw)
        return False

    try:
        if item.kind == "memory":
            process_memory(
                session,
                item.id,
                llm_client,
                embedder,
            )
            return True
        return _process_pipeline(
            session,
            item.id,
            llm_client,
            embedder,
        )
    finally:
        acknowledge(redis_client, item.raw)
