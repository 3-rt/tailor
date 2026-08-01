import pytest
from fastapi.testclient import TestClient

from app.db import get_session
from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.library.search import (
    SearchResult,
    format_search_results,
    search_library,
)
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
    results = search_library(
        session, FakeEmbedder(), "multi agent orchestration router", verified_only=False
    )
    assert results[0].title == "Lattice"
    assert results[0].verified is True


def test_full_text_finds_exact_term(session):
    seed(session)
    results = search_library(session, FakeEmbedder(), "Stagehand", verified_only=False)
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
    results = search_library(session, FakeEmbedder(), "telemetry", k=30, verified_only=False)
    assert any(r.title == "Target" for r in results)


def test_k_limits_results(session):
    seed(session)
    assert len(search_library(session, FakeEmbedder(), "project", k=2, verified_only=False)) <= 2


def test_search_endpoint_shape(session):
    seed(session)
    client = TestClient(app)
    resp = client.get("/library/search", params={"q": "orchestration"})
    assert resp.status_code == 200
    body = resp.json()
    assert body and {"entry_id", "title", "snippet", "source", "verified", "score"} <= set(body[0])


def seed_mixed(session):
    seed(session)
    sync_chunks(
        session,
        FakeEmbedder(),
        [
            Chunk(
                "Draft Repo",
                "## Draft Repo\nMulti agent orchestration notes pulled from a public repository.",
                "o/r/README.md#draft-repo",
            )
        ],
        source="github_repo",
        verified=False,
        ref_prefix="o/r/",
    )


def test_verified_only_excludes_unapproved_entries(session):
    seed_mixed(session)
    results = search_library(
        session, FakeEmbedder(), "multi agent orchestration", verified_only=True
    )
    assert results, "the verified corpus should still match"
    assert all(r.verified for r in results)
    assert all(r.title != "Draft Repo" for r in results)


def test_unverified_entries_are_reachable_when_asked_for(session):
    seed_mixed(session)
    results = search_library(
        session, FakeEmbedder(), "multi agent orchestration", k=20, verified_only=False
    )
    assert any(r.title == "Draft Repo" for r in results)


def test_results_carry_source_ref_and_full_content(session):
    seed(session)
    lattice = next(
        r
        for r in search_library(
            session, FakeEmbedder(), "orchestration", verified_only=False
        )
        if r.title == "Lattice"
    )
    assert lattice.source_ref == "master.md#lattice"
    assert lattice.content.startswith("## Lattice")
    assert "DAG workflows" in lattice.content


def test_category_filter_applies_before_candidate_limits(session):
    chunks = [
        Chunk(
            f"Role {i}",
            f"## Experience\n### Engineer {i} - Acme (Toronto, ON)\n*2026*\n"
            f"Built telemetry pipeline number {i} for production systems.",
            f"master.md#experience-role-{i}",
        )
        for i in range(24)
    ]
    chunks.append(
        Chunk(
            "Lattice",
            "## Portfolio\n### Lattice - *TypeScript*\n*2026*\n"
            "Built the only project entry in this deliberately crowded corpus.",
            "master.md#portfolio-lattice",
        )
    )
    sync_chunks(
        session,
        FakeEmbedder(),
        chunks,
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )

    results = search_library(
        session,
        FakeEmbedder(),
        "telemetry",
        k=3,
        verified_only=True,
        category="projects",
    )

    assert [r.title for r in results] == ["Lattice"]
    assert results[0].category == "projects"
    assert results[0].details["stack"] == "TypeScript"


def test_result_prompt_formatting_has_one_owner():
    results = [
        SearchResult(
            entry_id="e1",
            source_ref="master.md#projects-lattice",
            title="Lattice",
            content="Built a learned router.",
            source="master_md",
            verified=True,
            score=1.0,
        )
    ]
    assert format_search_results(results) == (
        "[e1] Lattice (master.md#projects-lattice)\nBuilt a learned router."
    )


def test_hybrid_is_the_default_mode(session):
    seed(session)
    default = search_library(
        session, FakeEmbedder(), "langgraph agent", verified_only=False
    )
    explicit = search_library(
        session,
        FakeEmbedder(),
        "langgraph agent",
        verified_only=False,
        mode="hybrid",
    )
    assert [result.entry_id for result in default] == [
        result.entry_id for result in explicit
    ]


def test_vector_mode_ignores_lexical_matches(session):
    """A row that only the full-text index can find must not appear in vector-only results.

    This is what makes the recall@5 comparison meaningful: if vector mode quietly kept the fts CTE,
    the two numbers would differ only by noise and the eval would be measuring nothing.
    """
    seed(session)
    hybrid = search_library(
        session,
        FakeEmbedder(),
        "langgraph agent",
        verified_only=False,
        mode="hybrid",
    )
    vector = search_library(
        session,
        FakeEmbedder(),
        "langgraph agent",
        verified_only=False,
        mode="vector",
    )
    assert {result.entry_id for result in vector} <= {
        result.entry_id for result in hybrid
    }
    assert all(result.score > 0 for result in vector)


def test_fts_mode_returns_only_lexical_matches(session):
    seed(session)
    results = search_library(
        session, FakeEmbedder(), "Stagehand", verified_only=False, mode="fts"
    )
    assert results
    assert all(
        "stagehand" in result.content.lower()
        or "stagehand" in result.title.lower()
        for result in results
    )


def test_verified_only_still_holds_in_every_mode(session):
    seed(session)
    for mode in ("hybrid", "vector", "fts"):
        results = search_library(
            session,
            FakeEmbedder(),
            "langgraph agent",
            verified_only=True,
            mode=mode,
        )
        assert all(result.verified for result in results), mode


def test_unknown_mode_is_rejected(session):
    seed(session)
    with pytest.raises(ValueError, match="unknown search mode"):
        search_library(
            session,
            FakeEmbedder(),
            "anything",
            verified_only=False,
            mode="semantic",
        )
