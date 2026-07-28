import pytest
from fastapi.testclient import TestClient

from app.db import get_session
from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.library.search import search_library
from app.main import app


@pytest.fixture(autouse=True)
def _override_session(test_engine, session):
    def use_test_session():
        yield session

    app.dependency_overrides[get_session] = use_test_session
    yield
    app.dependency_overrides.clear()


def seed(session):
    chunks = [
        Chunk("Lattice", "## Lattice\nMulti agent orchestration with a Thompson Sampling router and DAG workflows.", "master.md#lattice"),
        Chunk("SolPredict", "## SolPredict\nSolubility prediction for chemistry with classical machine learning models.", "master.md#solpredict"),
        Chunk("Hermes", "## Hermes\nBrowser automation project using Stagehand for form filling tasks.", "master.md#hermes"),
    ]
    sync_chunks(session, FakeEmbedder(), chunks, source="master_md", verified=True, ref_prefix="master.md#")


def test_vector_overlap_ranks_first(session):
    seed(session)
    results = search_library(session, FakeEmbedder(), "multi agent orchestration router")
    assert results[0].title == "Lattice"
    assert results[0].verified is True


def test_full_text_finds_exact_term(session):
    seed(session)
    results = search_library(session, FakeEmbedder(), "Stagehand")
    assert results[0].title == "Hermes"


def test_fts_top_match_survives_many_candidates(session):
    fillers = [
        Chunk(f"Filler {i}", f"## Filler {i}\ntelemetry pipeline entry number {i}", f"master.md#filler-{i}")
        for i in range(24)
    ]
    target = Chunk(
        "Target",
        "## Target\ntelemetry telemetry " + " ".join(f"word{j}" for j in range(80)),
        "master.md#target",
    )
    sync_chunks(session, FakeEmbedder(), fillers + [target], source="master_md", verified=True, ref_prefix="master.md#")
    results = search_library(session, FakeEmbedder(), "telemetry", k=30)
    assert any(r.title == "Target" for r in results)


def test_k_limits_results(session):
    seed(session)
    assert len(search_library(session, FakeEmbedder(), "project", k=2)) <= 2


def test_search_endpoint_shape(session):
    seed(session)
    client = TestClient(app)
    resp = client.get("/library/search", params={"q": "orchestration"})
    assert resp.status_code == 200
    body = resp.json()
    assert body and {"entry_id", "title", "snippet", "source", "verified", "score"} <= set(body[0])
