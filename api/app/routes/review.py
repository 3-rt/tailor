import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import get_session
from app.jobs import work_payload
from app.memory.distance import edit_distance
from app.models import Draft, Edit, Job, Memory, ProfileFact
from app.pipeline.events import record_event
from app.pipeline.state import ResearchBrief
from app.queue import enqueue_raw, get_redis
from app.review import (
    build_review,
    edit_dict,
    latest_edit,
    latest_resume,
    memory_dict,
)

router = APIRouter(tags=["review"])


class SaveEdit(BaseModel):
    before_text: str
    after_text: str

    @field_validator("after_text")
    @classmethod
    def after_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("accepted answer must not be blank")
        return value.strip()


def _job_or_404(session: Session, job_id: uuid.UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


def _draft_or_404(
    session: Session,
    draft_id: uuid.UUID,
    *,
    with_for_update: bool = False,
) -> Draft:
    draft = session.get(Draft, draft_id, with_for_update=with_for_update)
    if draft is None:
        raise HTTPException(status_code=404, detail="draft not found")
    return draft


def _edit_or_404(session: Session, edit_id: uuid.UUID) -> Edit:
    edit = session.get(Edit, edit_id)
    if edit is None:
        raise HTTPException(status_code=404, detail="edit not found")
    return edit


@router.get("/jobs/{job_id}/review")
def get_review(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> dict:
    return build_review(session, _job_or_404(session, job_id))


@router.get("/jobs/{job_id}/resume.tex")
def get_resume_tex(
    job_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> PlainTextResponse:
    """The fallback when a compile failed: the .tex is always stored, the PDF is not."""
    _job_or_404(session, job_id)
    resume = latest_resume(session, job_id)
    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="no tailored resume for this job",
        )
    return PlainTextResponse(
        resume.tex,
        headers={
            "Content-Disposition": (
                f'attachment; filename="resume-{job_id}-v{resume.version}.tex"'
            )
        },
    )


@router.patch("/jobs/{job_id}/brief")
def update_brief(
    job_id: uuid.UUID,
    body: ResearchBrief,
    session: Session = Depends(get_session),
) -> dict:
    """Correct the research brief in place. Generated artifacts are untouched by design."""
    job = _job_or_404(session, job_id)
    if not job.state.get("parsed"):
        raise HTTPException(
            status_code=409,
            detail="run ingest before editing the research brief",
        )
    state = {
        **job.state,
        "brief": body.model_dump(mode="json"),
    }
    job.state = state
    if job.status == "saved":
        job.status = "researched"
    record_event(
        session,
        job.id,
        "review.brief_updated",
        node="research",
        data={"actor": "human"},
    )
    session.commit()
    return body.model_dump(mode="json")


@router.post("/drafts/{draft_id}/edits", status_code=201)
def save_edit(
    draft_id: uuid.UUID,
    body: SaveEdit,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    """Persist one accepted answer, then learn from it in the background.

    The edit is authoritative user input and commits before anything is queued, so a memory queue
    that is down loses the learning rather than the answer.
    """
    draft = _draft_or_404(session, draft_id, with_for_update=True)
    current = latest_edit(session, draft.id)
    current_text = (
        current.after_text if current is not None else draft.answer
    )
    if body.before_text != current_text:
        raise HTTPException(
            status_code=409,
            detail=(
                "answer changed since this editor loaded; "
                "refresh before saving"
            ),
        )
    if body.after_text == current_text:
        raise HTTPException(
            status_code=422,
            detail="accepted answer is unchanged",
        )
    edit = Edit(
        draft_id=draft.id,
        before_text=current_text,
        after_text=body.after_text,
        edit_distance=edit_distance(current_text, body.after_text),
    )
    session.add(edit)
    session.flush()
    record_event(
        session,
        draft.job_id,
        "review.answer_edited",
        node="draft",
        data={
            "draft_id": str(draft.id),
            "edit_id": str(edit.id),
            "edit_distance": edit.edit_distance,
            "before_length": len(edit.before_text),
            "after_length": len(edit.after_text),
        },
    )
    session.commit()
    try:
        enqueue_raw(redis_client, work_payload("memory", str(edit.id)))
    except Exception:  # noqa: BLE001
        # Nothing will ever pop this item, so the edit records the dead end and offers a retry.
        edit.memory_status = "failed"
        edit.memory_error = "memory queue unavailable"
        session.commit()
    return edit_dict(session, edit)


@router.get("/edits/{edit_id}")
def get_edit(
    edit_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> dict:
    return edit_dict(session, _edit_or_404(session, edit_id))


@router.post("/edits/{edit_id}/retry-memory", status_code=202)
def retry_memory(
    edit_id: uuid.UUID,
    session: Session = Depends(get_session),
    redis_client=Depends(get_redis),
) -> dict:
    edit = _edit_or_404(session, edit_id)
    if edit.memory_status != "failed":
        raise HTTPException(
            status_code=409,
            detail="only failed memory extraction can be retried",
        )
    edit.memory_status = "pending"
    edit.memory_error = None
    session.commit()
    try:
        enqueue_raw(redis_client, work_payload("memory", str(edit.id)))
    except Exception as exc:
        edit.memory_status = "failed"
        edit.memory_error = "memory queue unavailable"
        session.commit()
        raise HTTPException(
            status_code=503,
            detail="memory queue unavailable",
        ) from exc
    return {"id": str(edit.id), "memory_status": "pending"}


@router.get("/memories")
def list_memories(
    active: bool = True,
    session: Session = Depends(get_session),
) -> list[dict]:
    rows = session.scalars(
        select(Memory)
        .where(Memory.active.is_(active))
        .order_by(Memory.created_at.desc(), Memory.id.desc())
    ).all()
    return [memory_dict(row) for row in rows]


@router.delete("/memories/{memory_id}", status_code=204)
def deactivate_memory(
    memory_id: uuid.UUID,
    session: Session = Depends(get_session),
) -> None:
    """Soft deactivation: the ledger keeps what was learned, generation stops seeing it."""
    memory = session.get(Memory, memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="memory not found")
    memory.active = False
    session.commit()


class SaveProfileFact(BaseModel):
    label: str
    value: str

    @field_validator("label", "value")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("profile facts must not be blank")
        return value.strip()


def _profile_dict(fact: ProfileFact) -> dict:
    return {
        "key": fact.key,
        "label": fact.label,
        "value": fact.value,
        "updated_at": (
            fact.updated_at.isoformat() if fact.updated_at else None
        ),
    }


@router.get("/profile-facts")
def list_profile_facts(session: Session = Depends(get_session)) -> list[dict]:
    rows = session.scalars(
        select(ProfileFact).order_by(ProfileFact.label, ProfileFact.key)
    ).all()
    return [_profile_dict(row) for row in rows]


@router.put("/profile-facts/{key}")
def save_profile_fact(
    key: str,
    body: SaveProfileFact,
    session: Session = Depends(get_session),
) -> dict:
    """Upsert by key so the caller never has to know whether the field exists yet."""
    statement = (
        insert(ProfileFact)
        .values(key=key, label=body.label, value=body.value)
        .on_conflict_do_update(
            index_elements=[ProfileFact.key],
            set_={
                "label": body.label,
                "value": body.value,
                "updated_at": func.now(),
            },
        )
        .returning(ProfileFact)
    )
    fact = session.scalars(statement).one()
    payload = _profile_dict(fact)
    session.commit()
    return payload


@router.delete("/profile-facts/{key}", status_code=204)
def delete_profile_fact(
    key: str,
    session: Session = Depends(get_session),
) -> None:
    fact = session.scalars(
        select(ProfileFact).where(ProfileFact.key == key)
    ).first()
    if fact is None:
        raise HTTPException(status_code=404, detail="profile fact not found")
    session.delete(fact)
    session.commit()
