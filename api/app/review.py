import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Draft, Edit, Job, LibraryEntry, Memory, ResumeVersion


def latest_resume(
    session: Session,
    job_id: uuid.UUID,
) -> ResumeVersion | None:
    return session.scalars(
        select(ResumeVersion)
        .where(ResumeVersion.job_id == job_id)
        .order_by(
            ResumeVersion.version.desc(),
            ResumeVersion.created_at.desc(),
            ResumeVersion.id.desc(),
        )
    ).first()


def latest_drafts(session: Session, job: Job) -> list[Draft]:
    """One row per question, newest version first, ordered the way the posting asks them."""
    rows = session.scalars(
        select(Draft)
        .where(Draft.job_id == job.id)
        .order_by(
            Draft.question,
            Draft.version.desc(),
            Draft.created_at.desc(),
            Draft.id.desc(),
        )
    ).all()
    newest: dict[str, Draft] = {}
    for row in rows:
        newest.setdefault(row.question, row)

    parsed = job.state.get("parsed") or {}
    question_order = [
        question.get("text")
        for question in parsed.get("questions", [])
        if question.get("text")
    ]
    ordered = [newest.pop(question) for question in question_order if question in newest]
    ordered.extend(sorted(newest.values(), key=lambda row: row.question))
    return ordered


def latest_edit(
    session: Session,
    draft_id: uuid.UUID,
) -> Edit | None:
    return session.scalars(
        select(Edit)
        .where(Edit.draft_id == draft_id)
        .order_by(Edit.seq.desc())
    ).first()


def memory_dict(memory: Memory | None) -> dict | None:
    if memory is None:
        return None
    return {
        "id": str(memory.id),
        "type": memory.type,
        "scope": memory.scope,
        "content": memory.content,
        "active": memory.active,
        "created_at": (
            memory.created_at.isoformat()
            if memory.created_at
            else None
        ),
    }


def applied_memories(session: Session, raw_ids: list | None) -> list[dict]:
    """Resolve the memories an artifact was generated under, deactivated ones included.

    Attribution is history rather than current policy: a rule that shaped this answer stays on the
    record after Basil turns it off, so the artifact and the ledger never disagree about what
    produced the text. Unparseable ids are skipped rather than raising, because a bad id in a jsonb
    column must not take down the whole review page.
    """
    ids: list[uuid.UUID] = []
    for raw in raw_ids or []:
        try:
            ids.append(uuid.UUID(str(raw)))
        except (TypeError, ValueError):
            continue
    if not ids:
        return []
    rows = session.scalars(select(Memory).where(Memory.id.in_(ids))).all()
    by_id = {row.id: row for row in rows}
    # Retrieval order is the order they were ranked in, which is worth preserving in the UI.
    return [memory_dict(by_id[i]) for i in ids if i in by_id]


def edit_dict(
    session: Session,
    edit: Edit | None,
) -> dict | None:
    if edit is None:
        return None
    memory = (
        session.get(Memory, edit.memory_id)
        if edit.memory_id is not None
        else None
    )
    return {
        "id": str(edit.id),
        "before_text": edit.before_text,
        "after_text": edit.after_text,
        "edit_distance": edit.edit_distance,
        "memory_status": edit.memory_status,
        "memory_error": edit.memory_error,
        "memory": memory_dict(memory),
        "created_at": (
            edit.created_at.isoformat()
            if edit.created_at
            else None
        ),
    }


def _entry_ids(plan: dict) -> set[uuid.UUID]:
    found: set[uuid.UUID] = set()
    for group in ("roles", "projects"):
        for item in plan.get(group, []):
            for bullet in item.get("bullets", []):
                try:
                    found.add(uuid.UUID(bullet["entry_id"]))
                except (KeyError, TypeError, ValueError):
                    continue
    return found


def _source_map(
    session: Session,
    plan: dict,
) -> dict[str, dict]:
    """Resolve each cited entry so the reviewer sees the real source behind every bullet."""
    ids = _entry_ids(plan)
    if not ids:
        return {}
    rows = session.scalars(
        select(LibraryEntry).where(LibraryEntry.id.in_(ids))
    ).all()
    return {
        str(row.id): {
            "source_ref": row.source_ref,
            "title": row.title,
            "verified": row.verified,
        }
        for row in rows
    }


def build_review(session: Session, job: Job) -> dict:
    resume = latest_resume(session, job.id)
    drafts = latest_drafts(session, job)
    return {
        "job": {
            "id": str(job.id),
            "status": job.status,
            "run_status": job.run_status,
            "current_stage": job.current_stage,
            "source_kind": job.source_kind,
            "source_value": job.source_value,
            "company": job.company,
            "role": job.role,
            "question_count": len(
                (job.state.get("parsed") or {}).get("questions", [])
            ),
            "created_at": (
                job.created_at.isoformat() if job.created_at else None
            ),
            "updated_at": (
                job.updated_at.isoformat() if job.updated_at else None
            ),
        },
        "parsed": job.state.get("parsed"),
        "brief": job.state.get("brief"),
        "resume": (
            None
            if resume is None
            else {
                "id": str(resume.id),
                "version": resume.version,
                "plan": resume.plan,
                "pdf_available": resume.pdf_path is not None,
                "tex_available": bool(resume.tex),
                "compile_error": resume.compile_error,
                "sources": _source_map(session, resume.plan),
                "applied_memories": applied_memories(
                    session, resume.applied_memory_ids
                ),
            }
        ),
        "drafts": [
            {
                "id": str(draft.id),
                "version": draft.version,
                "question": draft.question,
                "word_limit": draft.word_limit,
                "char_limit": draft.char_limit,
                "original_answer": draft.answer,
                "current_answer": (
                    current.after_text if current is not None else draft.answer
                ),
                "citations": draft.citations,
                "unsupported_claims": draft.unsupported_claims,
                "over_limit": draft.over_limit,
                "latest_edit": edit_dict(session, current),
                "applied_memories": applied_memories(
                    session, draft.applied_memory_ids
                ),
            }
            for draft in drafts
            for current in [latest_edit(session, draft.id)]
        ],
    }
