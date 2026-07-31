import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Job
from app.review import build_review, latest_resume

router = APIRouter(tags=["review"])


def _job_or_404(session: Session, job_id: uuid.UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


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
