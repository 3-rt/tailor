from typing import Literal

from app.models import Job
from app.pipeline.state import JobState

Stage = Literal["ingest", "research", "tailor", "draft"]

INVALIDATED_FIELDS: dict[Stage, tuple[str, ...]] = {
    "ingest": (
        "parsed",
        "brief",
        "plan",
        "resume_pdf_path",
        "resume_compile_error",
        "answers",
    ),
    "research": (
        "brief",
        "plan",
        "resume_pdf_path",
        "resume_compile_error",
        "answers",
    ),
    "tailor": (
        "plan",
        "resume_pdf_path",
        "resume_compile_error",
        "answers",
    ),
    "draft": ("answers",),
}

BOARD_BEFORE: dict[Stage, str] = {
    "ingest": "saved",
    "research": "saved",
    "tailor": "researched",
    "draft": "researched",
}

# The stage asked for plus every stage that consumes its output. Reported back so the UI can say
# exactly what a re-run will rebuild before it starts.
INVALIDATED_STAGES: dict[Stage, list[str]] = {
    "ingest": ["ingest", "research", "tailor", "draft"],
    "research": ["research", "tailor", "draft"],
    "tailor": ["tailor", "draft"],
    "draft": ["draft"],
}

PREREQUISITE: dict[Stage, str | None] = {
    "ingest": None,
    "research": "parsed",
    "tailor": "brief",
    "draft": "plan",
}


def invalidate_from(job: Job, stage: Stage) -> JobState:
    """Clear one stage and every dependent checkpoint without deleting history."""
    state = JobState.model_validate(
        {
            **job.state,
            "job_id": str(job.id),
            "source_kind": job.source_kind,
            "source_value": job.source_value,
            "failed_node": None,
            "error": None,
        }
    )
    prerequisite = PREREQUISITE[stage]
    if prerequisite is not None and getattr(state, prerequisite) is None:
        raise ValueError(
            f"{stage} cannot run before {prerequisite} is available"
        )
    state = state.model_copy(
        update={field: None for field in INVALIDATED_FIELDS[stage]}
    )
    job.state = state.model_dump(mode="json")
    job.status = BOARD_BEFORE[stage]
    job.run_status = "idle"
    job.current_stage = None
    return state
