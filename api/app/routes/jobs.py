import json
import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db import get_session, get_session_factory
from app.models import Event, Job
from app.queue import enqueue, get_redis

router = APIRouter(prefix="/jobs", tags=["jobs"])

TERMINAL_EVENTS = {"run.finished", "run.failed"}
STREAM_POLL_SECONDS = 0.5
STREAM_TIMEOUT_SECONDS = 900


class CreateJob(BaseModel):
    source: str

    @field_validator("source")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("source must not be empty")
        return v.strip()


def _classify(source: str) -> str:
    return "url" if source.startswith(("http://", "https://")) else "text"


def _job_dict(job: Job, include_state: bool = False) -> dict:
    body = {
        "id": str(job.id),
        "status": job.status,
        "source_kind": job.source_kind,
        "source_value": job.source_value,
        "company": job.company,
        "role": job.role,
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }
    if include_state:
        body["state"] = job.state
    return body


def _event_dict(event: Event) -> dict:
    return {
        "id": event.id,
        "type": event.type,
        "node": event.node,
        "data": event.data,
        "input_tokens": event.input_tokens,
        "output_tokens": event.output_tokens,
        "web_searches": event.web_searches,
        "duration_ms": event.duration_ms,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


@router.post("", status_code=201)
def create_job(body: CreateJob, session: Session = Depends(get_session)) -> dict:
    existing = session.scalars(
        select(Job).where(Job.source_value == body.source).order_by(Job.created_at)
    ).first()

    job = Job(status="saved", source_kind=_classify(body.source), source_value=body.source)
    session.add(job)
    session.commit()

    return {**_job_dict(job), "duplicate_of": str(existing.id) if existing else None}


@router.get("")
def list_jobs(session: Session = Depends(get_session)) -> list[dict]:
    jobs = session.scalars(select(Job).order_by(Job.created_at.desc(), Job.id.desc())).all()
    return [_job_dict(j) for j in jobs]


@router.get("/{job_id}")
def get_job(job_id: uuid.UUID, session: Session = Depends(get_session)) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _job_dict(job, include_state=True)


@router.post("/{job_id}/run", status_code=202)
def run_job(job_id: uuid.UUID, session: Session = Depends(get_session), redis_client=Depends(get_redis)) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    enqueue(redis_client, str(job.id))
    return {"id": str(job.id), "queued": True}


@router.get("/{job_id}/events")
def list_events(job_id: uuid.UUID, after_id: int = 0, session: Session = Depends(get_session)) -> list[dict]:
    events = session.scalars(
        select(Event).where(Event.job_id == job_id, Event.id > after_id).order_by(Event.id)
    ).all()
    return [_event_dict(e) for e in events]


@router.get("/{job_id}/events/stream")
def stream_events(
    job_id: uuid.UUID,
    after_id: int | None = None,
    last_event_id: int | None = Header(default=None, alias="Last-Event-ID"),
    session_factory: sessionmaker = Depends(get_session_factory),
) -> StreamingResponse:
    """Replay everything after the cursor, then tail until the run reaches a terminal event.

    Opens a short-lived session per poll rather than using the request-scoped one: this generator
    outlives the request, and a single session would hold one snapshot and never see the rows the
    worker commits while the stream is open. A run that outlives the deadline ends the stream with an
    explicit `stream.timeout` frame, since the client cannot tell a silent close from a dropped
    connection and the run itself may still be executing.
    """

    def frames():
        cursor = after_id if after_id is not None else (last_event_id or 0)
        deadline = time.monotonic() + STREAM_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            with session_factory() as session:
                events = session.scalars(
                    select(Event).where(Event.job_id == job_id, Event.id > cursor).order_by(Event.id)
                ).all()
                payloads = [_event_dict(e) for e in events]

            for payload in payloads:
                cursor = payload["id"]
                yield f"id: {payload['id']}\ndata: {json.dumps(payload)}\n\n"
                if payload["type"] in TERMINAL_EVENTS:
                    return

            if not payloads:
                # Comment frame keeps proxies from closing an idle connection.
                yield ": keepalive\n\n"
                time.sleep(STREAM_POLL_SECONDS)

        yield f"data: {json.dumps({'type': 'stream.timeout', 'after_id': cursor})}\n\n"

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
