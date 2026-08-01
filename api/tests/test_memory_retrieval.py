from app.library.embedder import FakeEmbedder
from app.memory.retrieve import (
    applicable_scopes,
    format_memories,
    retrieve_memories,
)
from app.models import Memory


def _memory(session, content, *, scope="global", type="voice_rule", active=True):
    embedder = FakeEmbedder()
    memory = Memory(
        type=type,
        scope=scope,
        content=content,
        embedding=embedder.embed([content])[0],
        active=active,
    )
    session.add(memory)
    session.flush()
    return memory


def test_applicable_scopes_lists_global_plus_this_postings_scopes():
    assert applicable_scopes(None, None) == ["global"]
    assert applicable_scopes("Acme", "Engineer") == [
        "global",
        "company:Acme",
        "role:Engineer",
    ]


def test_retrieval_excludes_another_companys_memory(session):
    _memory(session, "Lead with the takeaway.", scope="global")
    _memory(session, "Mention the Acme pilot.", scope="company:Acme")
    _memory(session, "Mention the Globex pilot.", scope="company:Globex")

    found = retrieve_memories(
        session,
        FakeEmbedder(),
        "takeaway pilot",
        company="Acme",
        role="Engineer",
    )

    contents = [m.content for m in found]
    assert "Mention the Globex pilot." not in contents
    assert "Mention the Acme pilot." in contents
    assert "Lead with the takeaway." in contents


def test_retrieval_excludes_deactivated_memories(session):
    _memory(session, "Lead with the takeaway.", active=False)

    assert (
        retrieve_memories(
            session,
            FakeEmbedder(),
            "takeaway",
            company=None,
            role=None,
        )
        == []
    )


def test_retrieval_excludes_fact_memories_from_generation(session):
    _memory(session, "Lead with the takeaway.", type="voice_rule")
    _memory(session, "Prefer infrastructure examples.", type="preference")
    _memory(session, "Basil led the unverified Atlas launch.", type="fact")

    found = retrieve_memories(
        session,
        FakeEmbedder(),
        "infrastructure launch takeaway",
        company=None,
        role=None,
    )

    assert {(memory.type, memory.content) for memory in found} == {
        ("voice_rule", "Lead with the takeaway."),
        ("preference", "Prefer infrastructure examples."),
    }


def test_retrieval_ranks_by_similarity_and_honours_k(session):
    _memory(session, "kubernetes helm cluster operator")
    _memory(session, "takeaway first sentence lesson")

    found = retrieve_memories(
        session,
        FakeEmbedder(),
        "takeaway first sentence lesson",
        company=None,
        role=None,
        k=1,
    )

    assert len(found) == 1
    assert found[0].content == "takeaway first sentence lesson"
    assert found[0].similarity > 0.5


def test_format_labels_each_memory_with_its_type(session):
    memory = _memory(session, "Lead with the takeaway.", type="preference")
    found = retrieve_memories(
        session,
        FakeEmbedder(),
        "takeaway",
        company=None,
        role=None,
    )

    assert format_memories(found) == "- [preference] Lead with the takeaway."
    assert found[0].memory_id == str(memory.id)
