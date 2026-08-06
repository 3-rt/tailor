import uuid

import pytest
from mcp import Client
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from starlette.testclient import TestClient

from app.config import settings
from app.library.embedder import FakeEmbedder
from app.main import create_app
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
async def test_all_five_tools_are_exposed(mcp_server):
    async with Client(mcp_server) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
    assert names == {
        "ingest_job",
        "get_pipeline",
        "get_drafts",
        "add_memory",
        "get_profile_facts",
    }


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
    assert answer["answer_source"] == "generated"
    assert answer["generated_answer"] == "Because I build agents."
    assert answer["accepted_answer"] is None
    assert answer["grounding_applies_to"] == "generated_answer"
    assert answer["citations"] == ["build agents [master.md#agents]"]
    assert answer["unsupported_claims"] == ["invented thing"]


@pytest.mark.anyio
async def test_get_drafts_separates_newest_accepted_edit_from_generated_grounding(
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
                word_limit=4,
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
            after_text="I led a fictional moon launch.",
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
    assert answer["answer"] == "I led a fictional moon launch."
    assert answer["answer_source"] == "accepted_edit"
    assert answer["generated_answer"] == "Newest generated answer."
    assert answer["accepted_answer"] == "I led a fictional moon launch."
    assert answer["grounding_applies_to"] == "generated_answer"
    assert answer["over_limit"] is True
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


@pytest.mark.anyio
async def test_get_profile_facts_returns_curated_answers(mcp_server, session):
    from app.models import ProfileFact

    session.add(
        ProfileFact(
            key="work_authorization",
            label="Work authorization",
            value="US citizen",
        )
    )
    session.commit()

    async with Client(mcp_server) as client:
        body = _structured(await client.call_tool("get_profile_facts", {}))

    assert body["facts"] == [
        {
            "key": "work_authorization",
            "label": "Work authorization",
            "value": "US citizen",
        }
    ]


@pytest.mark.anyio
async def test_get_profile_facts_breaks_duplicate_label_ties_by_key(mcp_server, session):
    from app.models import ProfileFact

    session.add_all(
        [
            ProfileFact(key="z_link", label="Link", value="https://z.example"),
            ProfileFact(key="a_link", label="Link", value="https://a.example"),
        ]
    )
    session.commit()

    async with Client(mcp_server) as client:
        body = _structured(await client.call_tool("get_profile_facts", {}))

    assert [fact["key"] for fact in body["facts"]] == ["a_link", "z_link"]


INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


def test_mcp_is_mounted_and_open_when_no_token_is_configured(client):
    response = client.post("/mcp/", json=INITIALIZE, headers=MCP_HEADERS)
    assert response.status_code == 200


def test_mcp_rejects_a_missing_or_wrong_token_when_one_is_configured(
    client, monkeypatch
):
    from app.mcp import auth

    monkeypatch.setattr(auth, "_configured_token", lambda: "s3cret")

    assert client.post("/mcp/", json=INITIALIZE, headers=MCP_HEADERS).status_code == 401
    assert (
        client.post(
            "/mcp/",
            json=INITIALIZE,
            headers={**MCP_HEADERS, "Authorization": "Bearer wrong"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/mcp/",
            json=INITIALIZE,
            headers={**MCP_HEADERS, "Authorization": "Bearer s3cret"},
        ).status_code
        == 200
    )


def test_the_rest_api_is_not_behind_the_mcp_gate(client, monkeypatch):
    from app.mcp import auth

    monkeypatch.setattr(auth, "_configured_token", lambda: "s3cret")
    assert client.get("/health").status_code == 200


def test_each_app_instance_owns_a_fresh_mcp_session_manager():
    for _ in range(2):
        with TestClient(create_app(), base_url="http://localhost:8000") as client:
            response = client.post("/mcp/", json=INITIALIZE, headers=MCP_HEADERS)

        assert response.status_code == 200


def _app_with_allowlists(monkeypatch, hosts: str, origins: str):
    """Allowlists are read when the app is built, so they must be set before create_app()."""
    monkeypatch.setattr(settings, "mcp_allowed_hosts", hosts)
    monkeypatch.setattr(settings, "mcp_allowed_origins", origins)
    return create_app()


def test_an_unlisted_host_is_rejected_before_any_tool_runs(client):
    """DNS-rebinding protection. Without this, any hostname resolving to the task reaches the tools."""
    response = client.post(
        "/mcp/", json=INITIALIZE, headers={**MCP_HEADERS, "Host": "attacker.example"}
    )
    assert response.status_code == 421


def test_the_local_default_hosts_are_allowed(client):
    for host in ("localhost:8000", "127.0.0.1:8000"):
        response = client.post(
            "/mcp/", json=INITIALIZE, headers={**MCP_HEADERS, "Host": host}
        )
        assert response.status_code == 200, host


def test_the_cloud_map_host_is_allowed_once_configured(monkeypatch):
    """The web task reaches the API by its Cloud Map name, so the deployed allowlist includes it."""
    app_ = _app_with_allowlists(
        monkeypatch, "api.tailor.local:8000", "http://127.0.0.1:*"
    )
    with TestClient(app_, base_url="http://api.tailor.local:8000") as c:
        assert c.post("/mcp/", json=INITIALIZE, headers=MCP_HEADERS).status_code == 200


def test_an_unlisted_origin_is_rejected(client):
    response = client.post(
        "/mcp/",
        json=INITIALIZE,
        headers={**MCP_HEADERS, "Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_the_public_origin_is_allowed_once_configured(monkeypatch):
    app_ = _app_with_allowlists(
        monkeypatch, "localhost:*", "https://tailor.basilliu.dev"
    )
    with TestClient(app_, base_url="http://localhost:8000") as c:
        response = c.post(
            "/mcp/",
            json=INITIALIZE,
            headers={**MCP_HEADERS, "Origin": "https://tailor.basilliu.dev"},
        )
        assert response.status_code == 200


def test_both_gates_apply_so_a_valid_token_cannot_reach_an_unlisted_host(
    client, monkeypatch
):
    """Defence in depth. The bearer wrapper is the outer app, so it answers first; transport
    security still rejects a bad Host afterwards even for a correctly authenticated caller."""
    from app.mcp import auth

    monkeypatch.setattr(auth, "_configured_token", lambda: "s3cret")

    # No token: the bearer gate answers first, so this is 401 rather than 421.
    assert (
        client.post(
            "/mcp/", json=INITIALIZE, headers={**MCP_HEADERS, "Host": "attacker.example"}
        ).status_code
        == 401
    )
    # Correct token, still an unlisted Host: transport security rejects it.
    assert (
        client.post(
            "/mcp/",
            json=INITIALIZE,
            headers={
                **MCP_HEADERS,
                "Host": "attacker.example",
                "Authorization": "Bearer s3cret",
            },
        ).status_code
        == 421
    )
