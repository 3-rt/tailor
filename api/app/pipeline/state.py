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
    failed_node: str | None = None
    error: str | None = None
