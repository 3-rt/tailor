import json
import time
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db import get_session, get_session_factory
from app.jobs import ACTIVE_RUN_STATUSES, move_job, queue_job
from app.models import Event, Job
from app.pipeline.events import record_event
from app.pipeline.rerun import INVALIDATED_STAGES, invalidate_from
from app.queue import get_redis
from app.review import latest_drafts, latest_resume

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


class MoveJob(BaseModel):
    status: Literal[
        "saved",
        "researched",
        "drafted",
        "in_review",
        "ready",
        "submitted",
        "replied",
    ]


class RerunJob(BaseModel):
    stage: Literal["ingest", "research", "tailor", "draft"]


def _classify(source: str) -> str:
    return "url" if source.startswith(("http://", "https://")) else "text"


def _job_dict(job: Job, include_state: bool = False) -> dict:
    parsed = job.state.get("parsed") or {}
    body = {
        "id": str(job.id),
        "status": job.status,
        "run_status": job.run_status,
        "current_stage": job.current_stage,
        "source_kind": job.source_kind,
        "source_value": job.source_value,
        "company": job.company,
        "role": job.role,
        "question_count": len(parsed.get("questions", [])),
        "created_at": (
            job.created_at.isoformat() if job.created_at else None
        ),
        "updated_at": (
            job.updated_at.isoformat() if job.updated_at else None
        ),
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


@router.get("/{job_id}/artifacts")
def get_artifacts(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> dict:
    """The reviewable output of a run: the latest resume plus the current answer per question."""
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    resume = latest_resume(session, job_id)
    drafts = latest_drafts(session, job)
    return {
        "resume": None
        if resume is None
        else {
            "id": str(resume.id),
            "rationale": resume.plan.get("rationale"),
            "dropped": resume.plan.get("dropped", []),
            "pdf_available": resume.pdf_path is not None,
            "compile_error": resume.compile_error,
        },
        "drafts": [
            {
                "id": str(d.id),
                "question": d.question,
                "word_limit": d.word_limit,
                "char_limit": d.char_limit,
                "answer": d.answer,
                "citations": d.citations,
                "unsupported_claims": d.unsupported_claims,
                "over_limit": d.over_limit,
            }
            for d in drafts
        ],
    }


@router.get("/{job_id}/resume.pdf")
def get_resume_pdf(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> FileResponse:
    """Serve the compiled resume. 404 covers both "never compiled" and "compile failed"."""
    resume = latest_resume(session, job_id)
    if resume is None or resume.pdf_path is None:
        raise HTTPException(
            status_code=404,
            detail="no compiled resume for this job",
        )

    root = Path(settings.artifacts_dir).resolve()
    path = (root / resume.pdf_path).resolve()
    # pdf_path is written by the tailor node, not by a user, but a containment check costs one line
    # and turns a future bug into a 404 instead of an arbitrary file read.
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="no compiled resume for this job",
        )
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"resume-{job_id}.pdf",
    )


@router.post("/{job_id}/run", status_code=202)
def run_job(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="job is already queued or running",
        )
    # A finished run would skip every satisfied checkpoint and rebuild nothing, so silently
    # accepting it would look like work that never happened. Re-runs name their stage.
    if job.run_status == "completed" and job.state.get("answers") is not None:
        raise HTTPException(
            status_code=409,
            detail="finished jobs require an explicit rerun stage",
        )
    queue_job(session, redis_client, job)
    return {"id": str(job.id), "queued": True}


@router.patch("/{job_id}/status")
def update_status(
    job_id: uuid.UUID,
    body: MoveJob,
    session: Session = Depends(get_session),
) -> dict:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    try:
        move_job(session, job, body.status)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _job_dict(job)


@router.post("/{job_id}/rerun", status_code=202)
def rerun_job(
    job_id: uuid.UUID,
    body: RerunJob,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    """Invalidate one stage plus its dependents, then queue the rebuild of that suffix."""
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.run_status in ACTIVE_RUN_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="job is already queued or running",
        )
    try:
        invalidate_from(job, body.stage)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.commit()
    queue_job(session, redis_client, job)
    record_event(
        session,
        job.id,
        "run.rerun_requested",
        node=body.stage,
        data={"invalidated": INVALIDATED_STAGES[body.stage]},
    )
    session.commit()
    return {
        "id": str(job.id),
        "queued": True,
        "stage": body.stage,
        "invalidated": INVALIDATED_STAGES[body.stage],
    }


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
