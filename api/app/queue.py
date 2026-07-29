import uuid

import redis as redis_lib
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Job
from app.pipeline.graph import run_pipeline

QUEUE_KEY = "tailor:runs"
RUNNABLE = ("saved", "failed", "researched")

# How long one blocking pop waits on the server for a job to arrive.
BLOCK_SECONDS = 5
# redis-py 8 defaults socket_timeout to 5s, so a 5s blocking pop races its own socket read and loses.
# The read timeout has to outlast the block, with margin, or every empty poll raises.
SOCKET_TIMEOUT_SECONDS = BLOCK_SECONDS + 5


def get_redis() -> redis_lib.Redis:
    return redis_lib.Redis.from_url(
        settings.redis_url, decode_responses=True, socket_timeout=SOCKET_TIMEOUT_SECONDS
    )


def enqueue(redis_client, job_id: str) -> None:
    redis_client.lpush(QUEUE_KEY, str(job_id))


def dequeue(redis_client, timeout: int = BLOCK_SECONDS) -> str | None:
    try:
        item = redis_client.brpop(QUEUE_KEY, timeout=timeout)
    except redis_lib.TimeoutError:
        # A read timeout during a blocking pop means nothing was popped. Treat it as an empty queue
        # so a slow round trip makes the worker poll again rather than crash.
        return None
    if item is None:
        return None
    _, job_id = item
    return job_id


def claim(session: Session, job_id: str) -> Job | None:
    """Take ownership of a job by moving it to `running`.

    This is the idempotency key for the whole pipeline: a job already running is not claimable, so a
    duplicate queue entry is a no-op rather than a second concurrent run.
    """
    try:
        pk = uuid.UUID(job_id)
    except ValueError:
        return None

    job = session.get(Job, pk, with_for_update=True)
    if job is None or job.status not in RUNNABLE:
        return None
    job.status = "running"
    session.flush()
    return job


def process_one(session: Session, redis_client, llm_client) -> bool:
    """Pop one job and run it. Returns False when the queue was empty."""
    job_id = dequeue(redis_client)
    if job_id is None:
        return False

    job = claim(session, job_id)
    if job is None:
        return False
    session.commit()

    try:
        run_pipeline(session, job, llm_client)
    except Exception:
        # The pipeline handles LLM failures itself, so reaching here means something unexpected broke.
        # Release the claim so the job is retryable instead of stuck in `running` forever.
        session.rollback()
        stuck = session.get(Job, job.id)
        if stuck is not None:
            stuck.status = "failed"
            session.commit()
        raise
    return True
