from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SourceKind = Literal["url", "text"]


class Question(BaseModel):
    """An application question. Limits are what the posting states; drafts must respect them (spec section 2.4)."""

    text: str
    word_limit: int | None = None
    char_limit: int | None = None


class ParsedJD(BaseModel):
    company: str
    role: str
    location: str | None = None
    requirements: list[str] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)


class ResearchBrief(BaseModel):
    summary: str
    product: str | None = None
    funding: str | None = None
    stack: list[str] = Field(default_factory=list)
    recent_news: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class JobState(BaseModel):
    """Flows through the graph and is checkpointed to jobs.state after every node.

    Later stages (tailor, draft) add fields here; nothing outside the pipeline should mutate it.
    """

    job_id: str
    source_kind: SourceKind
    source_value: str
    parsed: ParsedJD | None = None
    brief: ResearchBrief | None = None
    plan: BulletPlan | None = None
    # Relative to settings.artifacts_dir. None with resume_compile_error set is the ship-the-tex path.
    resume_pdf_path: str | None = None
    resume_compile_error: str | None = None
    failed_node: str | None = None
    error: str | None = None


class PlannedBullet(BaseModel):
    """One resume bullet plus the library entry it was written from.

    `entry_id` is what makes the bullet checkable: the tailor node rejects any id that was not in the
    retrieval results that fed the call.
    """

    text: str
    entry_id: str


class PlannedRole(BaseModel):
    """One Experience entry. Renders as a resumeSubheading block."""

    title: str
    org: str
    location: str
    dates: str
    bullets: list[PlannedBullet] = Field(default_factory=list)


class PlannedProject(BaseModel):
    """One Projects entry. Renders as a resumeProjectHeading block."""

    name: str
    stack: str
    dates: str
    link: str | None = None
    bullets: list[PlannedBullet] = Field(default_factory=list)


class BulletPlan(BaseModel):
    """The tailored selection behind one resume.

    `dropped` is not asked for in the prompt; the validator overwrites whatever the model puts there
    with the bullets it refused and why, so the reason a bullet is missing is never lost.
    """

    rationale: str
    roles: list[PlannedRole] = Field(default_factory=list)
    projects: list[PlannedProject] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    dropped: list[str] = Field(default_factory=list)
