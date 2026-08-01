import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job
from app.pipeline.events import record_event
from app.queue import enqueue_raw

BOARD_STATUSES = (
    "saved",
    "researched",
    "drafted",
    "in_review",
    "ready",
    "submitted",
    "replied",
)
ACTIVE_RUN_STATUSES = {"queued", "running"}


def save_job(session: Session, source: str) -> tuple[Job, Job | None]:
    """Save one posting and report the earliest existing job with the identical source.

    Duplicate detection is a flag rather than a block: the same posting legitimately gets saved
    twice, and only Basil can say whether it is the same application. Shared so the REST route and
    the MCP tool cannot drift apart on what saving a job means.
    """
    existing = session.scalars(
        select(Job)
        .where(Job.source_value == source)
        .order_by(Job.created_at, Job.id)
    ).first()
    job = Job(
        status="saved",
        source_kind="url" if source.startswith(("http://", "https://")) else "text",
        source_value=source,
    )
    session.add(job)
    session.commit()
    return job, existing


def work_payload(kind: str, id: str) -> str:
    return json.dumps(
        {"kind": kind, "id": id},
        separators=(",", ":"),
        sort_keys=True,
    )


def queue_job(session: Session, redis_client, job: Job) -> None:
    """Persist queue ownership before publishing one idempotent work item.

    Committing first is what makes a duplicate queue entry harmless: claim() only accepts a run the
    database already marked queued, so the second entry is a no-op rather than a second run.
    """
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise ValueError("job already queued or running")
    job.run_status = "queued"
    job.current_stage = None
    session.commit()
    try:
        enqueue_raw(redis_client, work_payload("pipeline", str(job.id)))
    except Exception:
        # Nothing will ever pop this run, so leaving it `queued` would strand it forever.
        job.run_status = "failed"
        session.commit()
        raise


def move_job(
    session: Session,
    job: Job,
    target: str,
    actor: str = "human",
) -> None:
    """Move one card on the application board and log who moved it.

    `actor` is recorded now so a future Gmail watcher can reuse this exact path for Replied.
    """
    if target not in BOARD_STATUSES:
        raise ValueError(f"unknown board status: {target}")
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise RuntimeError(
            "wait for the active run to finish before moving this job"
        )
    if target == job.status:
        return
    previous = job.status
    job.status = target
    record_event(
        session,
        job.id,
        "job.status_changed",
        data={"from": previous, "to": target, "actor": actor},
    )
    session.commit()
