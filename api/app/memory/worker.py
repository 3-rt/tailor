import time
import uuid

from sqlalchemy.orm import Session

from app.library.embedder import Embedder
from app.memory.extract import extract_memory
from app.models import Draft, Edit, Job, Memory
from app.pipeline.events import Usage, record_event
from app.pipeline.llm import usage_of


def process_memory(
    session: Session,
    edit_id: str,
    llm,
    embedder: Embedder,
) -> bool:
    """Process one edit once. Failure is visible and retryable, not destructive.

    The edit itself is authoritative user input and is never rewritten here. Extraction is advisory,
    so every outcome leaves the saved answer intact and records what happened on the edit row.
    """
    try:
        pk = uuid.UUID(edit_id)
    except ValueError:
        return False
    edit = session.get(Edit, pk, with_for_update=True)
    if edit is None or edit.memory_status in {
        "complete",
        "skipped",
        "failed",
    }:
        return False
    draft = session.get(Draft, edit.draft_id)
    if draft is None:
        return False
    job = session.get(Job, draft.job_id)
    if job is None:
        return False

    edit.memory_status = "processing"
    edit.memory_error = None
    session.commit()
    started = time.monotonic()
    usage = Usage.zero()
    try:
        decision, usage = extract_memory(
            llm,
            before=edit.before_text,
            after=edit.after_text,
            question=draft.question,
            company=job.company or "unknown company",
            role=job.role or "unknown role",
        )
        if not decision.store:
            edit.memory_status = "skipped"
            record_event(
                session,
                job.id,
                "memory.skipped",
                node="memory",
                usage=usage,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            session.commit()
            return True

        assert decision.type is not None
        assert decision.scope is not None
        assert decision.content is not None
        vector = embedder.embed([decision.content])[0]
        memory = Memory(
            type=decision.type,
            scope=decision.scope,
            content=decision.content,
            embedding=vector,
        )
        session.add(memory)
        session.flush()
        edit.memory_id = memory.id
        edit.memory_status = "complete"
        record_event(
            session,
            job.id,
            "memory.extracted",
            node="memory",
            usage=usage,
            duration_ms=int((time.monotonic() - started) * 1000),
            data={
                "edit_id": str(edit.id),
                "memory_id": str(memory.id),
                "memory_type": memory.type,
            },
        )
        session.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        # Deliberately blind, matching the pipeline nodes: a transport error from the SDK is not an
        # LLMError, and the edit must survive whatever the model boundary throws.
        session.rollback()
        edit = session.get(Edit, pk)
        if edit is None:
            return False
        edit.memory_status = "failed"
        edit.memory_error = str(exc)
        record_event(
            session,
            job.id,
            "memory.failed",
            node="memory",
            usage=usage + usage_of(exc),
            duration_ms=int((time.monotonic() - started) * 1000),
            data={"edit_id": str(edit.id), "error": str(exc)},
        )
        session.commit()
        return True
