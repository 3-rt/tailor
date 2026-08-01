import uuid

import pytest
from mcp import Client
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.library.embedder import FakeEmbedder
from app.mcp.server import build_mcp_server
from app.models import Draft, Edit, Job, Memory
from tests.conftest import FakeRedis


@pytest.fixture()
def mcp_server(test_engine):
    """Tools open their own sessions, so they get a factory bound to the test database."""
    return build_mcp_server(
        sessions=sessionmaker(bind=test_engine),
        redis_factory=FakeRedis,
        embedder_factory=FakeEmbedder,
    )


def _structured(result):
    assert result.is_error is False, result.content[0].text
    return result.structured_content


@pytest.mark.anyio
async def test_the_four_spec_tools_are_exposed(mcp_server):
    async with Client(mcp_server) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
    assert {"ingest_job", "get_pipeline", "get_drafts", "add_memory"} <= names


@pytest.mark.anyio
async def test_ingest_job_saves_without_running_and_flags_a_duplicate(
    mcp_server, session
):
    async with Client(mcp_server) as client:
        first = _structured(
            await client.call_tool("ingest_job", {"source": "https://jobs.example/1"})
        )
        second = _structured(
            await client.call_tool("ingest_job", {"source": "https://jobs.example/1"})
        )

    assert first["status"] == "saved"
    assert first["source_kind"] == "url"
    assert first["queued"] is False
    assert first["duplicate_of"] is None
    assert second["duplicate_of"] == first["job_id"]

    session.expire_all()
    assert len(session.scalars(select(Job)).all()) == 2


@pytest.mark.anyio
async def test_ingest_job_queues_a_run_when_asked(mcp_server, session):
    async with Client(mcp_server) as client:
        saved = _structured(
            await client.call_tool(
                "ingest_job", {"source": "paste of a posting", "run": True}
            )
        )

    assert saved["queued"] is True
    assert saved["source_kind"] == "text"
    session.expire_all()
    job = session.get(Job, uuid.UUID(saved["job_id"]))
    assert job.run_status == "queued"


@pytest.mark.anyio
async def test_get_pipeline_groups_the_board(mcp_server, session):
    session.add_all(
        [
            Job(status="saved", source_kind="text", source_value="a"),
            Job(status="in_review", source_kind="text", source_value="b", company="Acme"),
        ]
    )
    session.commit()

    async with Client(mcp_server) as client:
        board = _structured(await client.call_tool("get_pipeline", {}))

    assert board["counts"]["saved"] == 1
    assert board["counts"]["in_review"] == 1
    assert board["counts"]["ready"] == 0
    assert {job["company"] for job in board["jobs"]} == {None, "Acme"}


@pytest.mark.anyio
async def test_get_drafts_returns_the_current_answer_and_its_citations(
    mcp_server, session
):
    job = Job(
        status="in_review",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
    )
    session.add(job)
    session.flush()
    session.add(
        Draft(
            job_id=job.id,
            question="Why us?",
            answer="Because I build agents.",
            citations=[
                {
                    "claim": "build agents",
                    "entry_id": "x",
                    "source_ref": "master.md#agents",
                }
            ],
            unsupported_claims=["invented thing"],
        )
    )
    session.commit()

    async with Client(mcp_server) as client:
        body = _structured(
            await client.call_tool("get_drafts", {"job_id": str(job.id)})
        )

    assert body["role"] == "Engineer"
    answer = body["answers"][0]
    assert answer["answer"] == "Because I build agents."
    assert answer["citations"] == ["build agents [master.md#agents]"]
    assert answer["unsupported_claims"] == ["invented thing"]


@pytest.mark.anyio
async def test_get_drafts_returns_the_newest_drafts_accepted_edit_text(
    mcp_server, session
):
    job = Job(
        status="in_review",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
    )
    session.add(job)
    session.flush()
    session.add_all(
        [
            Draft(
                job_id=job.id,
                question="Why us?",
                answer="First generated answer.",
                version=1,
            ),
            Draft(
                job_id=job.id,
                question="Why us?",
                answer="Newest generated answer.",
                version=2,
                citations=[
                    {
                        "claim": "build agents",
                        "entry_id": "x",
                        "source_ref": "master.md#agents",
                    }
                ],
                unsupported_claims=["invented thing"],
            ),
        ]
    )
    session.flush()
    newest = session.scalars(
        select(Draft)
        .where(Draft.job_id == job.id, Draft.version == 2)
    ).one()
    session.add(
        Edit(
            draft_id=newest.id,
            before_text="Newest generated answer.",
            after_text="Accepted current answer.",
            edit_distance=18,
        )
    )
    session.commit()

    async with Client(mcp_server) as client:
        body = _structured(
            await client.call_tool("get_drafts", {"job_id": str(job.id)})
        )

    assert len(body["answers"]) == 1
    answer = body["answers"][0]
    assert answer["answer"] == "Accepted current answer."
    assert answer["version"] == 2
    assert answer["citations"] == ["build agents [master.md#agents]"]
    assert answer["unsupported_claims"] == ["invented thing"]


@pytest.mark.anyio
async def test_get_drafts_reports_an_unknown_job_as_a_tool_error(mcp_server):
    async with Client(mcp_server) as client:
        result = await client.call_tool(
            "get_drafts", {"job_id": "4f1a0e1c-0000-4000-8000-000000000009"}
        )

    assert result.is_error is True
    assert "no job" in result.content[0].text


@pytest.mark.anyio
async def test_add_memory_embeds_and_stores_one_memory(mcp_server, session):
    async with Client(mcp_server) as client:
        stored = _structured(
            await client.call_tool(
                "add_memory",
                {"text": "Lead with the takeaway.", "type": "voice_rule"},
            )
        )

    assert stored["type"] == "voice_rule"
    assert stored["scope"] == "global"
    session.expire_all()
    memory = session.scalars(select(Memory)).one()
    assert memory.content == "Lead with the takeaway."
    assert len(memory.embedding) > 0
    assert memory.active is True
