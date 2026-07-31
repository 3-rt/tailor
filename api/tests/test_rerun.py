from app.models import Job
from app.pipeline.rerun import invalidate_from

COMPLETE = {
    "job_id": "00000000-0000-0000-0000-000000000000",
    "source_kind": "text",
    "source_value": "jd",
    "parsed": {
        "company": "Acme",
        "role": "Engineer",
        "requirements": [],
        "questions": [],
    },
    "brief": {"summary": "Acme builds robots."},
    "plan": {
        "rationale": "fit",
        "roles": [],
        "projects": [],
        "skills": [],
        "dropped": [],
    },
    "resume_pdf_path": "job/resume-v1.pdf",
    "resume_compile_error": None,
    "answers": [],
    "failed_node": None,
    "error": None,
}


def _job(session) -> Job:
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        state=COMPLETE,
    )
    session.add(job)
    session.flush()
    return job


def test_rerun_research_clears_every_dependent_checkpoint(session):
    job = _job(session)

    state = invalidate_from(job, "research")

    assert state.parsed is not None
    assert state.brief is None
    assert state.plan is None
    assert state.answers is None
    assert state.resume_pdf_path is None
    assert job.status == "saved"
    assert job.run_status == "idle"


def test_rerun_tailor_preserves_research_but_clears_resume_and_answers(session):
    job = _job(session)

    state = invalidate_from(job, "tailor")

    assert state.brief is not None
    assert state.plan is None
    assert state.answers is None
    assert job.status == "researched"


def test_rerun_draft_keeps_the_current_resume(session):
    job = _job(session)

    state = invalidate_from(job, "draft")

    assert state.plan is not None
    assert state.resume_pdf_path == "job/resume-v1.pdf"
    assert state.answers is None
    assert job.status == "researched"
