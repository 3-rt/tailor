from types import SimpleNamespace

from sqlalchemy import select

from app.library.embedder import FakeEmbedder
from app.memory.distance import edit_distance
from app.memory.extract import MemoryDecision, extract_memory
from app.memory.worker import process_memory
from app.models import Draft, Edit, Event, Job, Memory


def test_character_edit_distance_handles_insert_delete_and_replace():
    assert edit_distance("", "") == 0
    assert edit_distance("agent", "agents") == 1
    assert edit_distance("direct", "concise") == 7
    assert edit_distance("abc", "ac") == 1


class FakeMessages:
    def __init__(self, decision):
        self.decision = decision
        self.prompts = []

    def parse(self, **kwargs):
        self.prompts.append(kwargs["messages"][0]["content"])
        return SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=self.decision,
            usage=SimpleNamespace(input_tokens=20, output_tokens=8),
        )


def _pending_edit(session):
    job = Job(
        status="in_review",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
    )
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        answer="I enjoy building systems.",
    )
    session.add(draft)
    session.flush()
    edit = Edit(
        draft_id=draft.id,
        before_text="I enjoy building systems.",
        after_text="I build systems end to end.",
        edit_distance=20,
    )
    session.add(edit)
    session.commit()
    return job, edit


def test_memory_prompt_is_grounded_only_in_the_edit():
    messages = FakeMessages(
        MemoryDecision(
            store=True,
            type="voice_rule",
            scope="global",
            content="Prefer direct openings.",
        )
    )

    decision, usage = extract_memory(
        SimpleNamespace(messages=messages),
        before="I enjoy building systems.",
        after="I build systems end to end.",
        question="Why us?",
        company="Acme",
        role="Engineer",
    )

    assert decision.content == "Prefer direct openings."
    assert usage.input_tokens == 20
    prompt = messages.prompts[0]
    assert "I enjoy building systems." in prompt
    assert "I build systems end to end." in prompt
    assert "master.md" not in prompt
    assert "library" not in prompt.lower()


def test_worker_embeds_and_links_one_memory_idempotently(session):
    job, edit = _pending_edit(session)
    llm = SimpleNamespace(
        messages=FakeMessages(
            MemoryDecision(
                store=True,
                type="preference",
                scope="global",
                content="Emphasize end-to-end ownership.",
            )
        )
    )

    assert process_memory(
        session,
        str(edit.id),
        llm,
        FakeEmbedder(),
    ) is True
    assert process_memory(
        session,
        str(edit.id),
        llm,
        FakeEmbedder(),
    ) is False

    session.expire_all()
    saved = session.get(Edit, edit.id)
    memory = session.get(Memory, saved.memory_id)
    assert saved.memory_status == "complete"
    assert memory.type == "preference"
    assert memory.content == "Emphasize end-to-end ownership."
    assert len(memory.embedding) > 0
    events = session.scalars(
        select(Event).where(Event.job_id == job.id).order_by(Event.id)
    ).all()
    assert [(event.type, event.node) for event in events] == [
        ("memory.extracted", "memory")
    ]
    assert events[0].input_tokens == 20


def test_worker_marks_a_non_reusable_edit_skipped(session):
    _, edit = _pending_edit(session)
    llm = SimpleNamespace(
        messages=FakeMessages(
            MemoryDecision(
                store=False,
                type=None,
                scope=None,
                content=None,
            )
        )
    )

    process_memory(session, str(edit.id), llm, FakeEmbedder())

    session.refresh(edit)
    assert edit.memory_status == "skipped"
    assert edit.memory_id is None


def test_worker_keeps_the_edit_when_extraction_fails(session):
    _, edit = _pending_edit(session)

    class BrokenMessages:
        def parse(self, **kwargs):
            raise RuntimeError("model unavailable")

    process_memory(
        session,
        str(edit.id),
        SimpleNamespace(messages=BrokenMessages()),
        FakeEmbedder(),
    )

    session.refresh(edit)
    assert edit.memory_status == "failed"
    assert edit.memory_error == "model unavailable"
    assert edit.after_text == "I build systems end to end."
