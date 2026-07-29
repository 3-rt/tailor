import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Event, Job
from app.pipeline.state import JobState


@dataclass(frozen=True)
class Usage:
    """Token and server-tool counts for one Claude call.

    Dollar amounts are deliberately not stored: prices change, and the raw counts let a report recompute
    cost at any price. Web search bills per request rather than per token, so it is counted separately.
    """

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    web_searches: int

    @classmethod
    def zero(cls) -> "Usage":
        return cls(0, 0, 0, 0, 0)

    @classmethod
    def from_response(cls, resp) -> "Usage":
        u = resp.usage
        server_tool_use = getattr(u, "server_tool_use", None)
        return cls(
            input_tokens=getattr(u, "input_tokens", 0) or 0,
            output_tokens=getattr(u, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            web_searches=getattr(server_tool_use, "web_search_requests", 0) or 0,
        )

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
            web_searches=self.web_searches + other.web_searches,
        )


def record_event(
    session: Session,
    job_id: uuid.UUID,
    type: str,
    node: str | None = None,
    data: dict | None = None,
    usage: Usage | None = None,
    duration_ms: int | None = None,
) -> Event:
    event = Event(
        job_id=job_id,
        type=type,
        node=node,
        data=data or {},
        duration_ms=duration_ms,
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
        cache_read_tokens=usage.cache_read_tokens if usage else None,
        cache_write_tokens=usage.cache_write_tokens if usage else None,
        web_searches=usage.web_searches if usage else None,
    )
    session.add(event)
    session.flush()
    return event


def save_checkpoint(session: Session, state: JobState, status: str) -> None:
    """Write the whole state back to jobs.state so a crashed run resumes at the failed node."""
    job = session.get(Job, uuid.UUID(state.job_id))
    if job is None:
        raise ValueError(f"job {state.job_id} not found")
    job.state = state.model_dump(mode="json")
    job.status = status
    if state.parsed is not None:
        job.company = state.parsed.company
        job.role = state.parsed.role
    session.flush()
