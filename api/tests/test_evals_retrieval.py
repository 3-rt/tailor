import pathlib

import pytest

from app.evals.corpus import RetrievalCase, install_snapshot, load_snapshot
from app.evals.retrieval import recall_at_k, run_retrieval_eval
from app.library.embedder import FakeEmbedder

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "library_snapshot.jsonl"


def test_recall_at_k_is_the_fraction_of_labelled_entries_found():
    assert recall_at_k(["a", "b", "c"], ["a", "c"], k=3) == 1.0
    assert recall_at_k(["a", "b", "c"], ["a", "z"], k=3) == 0.5
    assert recall_at_k(["a", "b", "c"], ["z"], k=3) == 0.0


def test_recall_at_k_only_looks_at_the_first_k():
    """An entry ranked tenth is absent from a prompt that takes only five results."""
    assert recall_at_k(["x", "x", "x", "x", "x", "a"], ["a"], k=5) == 0.0
    assert recall_at_k(["x", "x", "x", "x", "a"], ["a"], k=5) == 1.0


def test_recall_at_k_ignores_duplicate_retrievals():
    assert recall_at_k(["a", "a", "a"], ["a", "b"], k=3) == 0.5


def test_recall_at_k_rejects_an_unlabelled_case():
    with pytest.raises(ValueError, match="no relevant entries"):
        recall_at_k(["a"], [], k=5)


def test_the_retrieval_eval_reports_both_modes_over_the_synthetic_snapshot(
    session,
):
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    cases = [
        RetrievalCase(
            case_id="langgraph",
            query="experience building agentic workflows with LangGraph",
            relevant_refs=["master.md#backlog-notes-langgraph-langchain"],
        ),
        RetrievalCase(
            case_id="chemistry",
            query="machine learning applied to chemistry",
            relevant_refs=["master.md#projects-solpredict"],
        ),
    ]
    report = run_retrieval_eval(session, FakeEmbedder(), cases, k=5)

    assert report.case_count == 2
    assert report.k == 5
    assert set(report.modes) == {"hybrid", "vector"}
    for result in report.modes.values():
        assert 0.0 <= result.recall_at_5 <= 1.0
        assert set(result.per_case) == {"langgraph", "chemistry"}
    assert report.delta == pytest.approx(
        report.modes["hybrid"].recall_at_5
        - report.modes["vector"].recall_at_5
    )


def test_the_retrieval_eval_only_ever_sees_verified_entries(session):
    """The eval must measure the same verified corpus that drafts may cite."""
    install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    cases = [
        RetrievalCase(
            case_id="skills",
            query="programming languages",
            relevant_refs=["master.md#skills"],
        )
    ]
    report = run_retrieval_eval(session, FakeEmbedder(), cases, k=5)
    assert report.modes["hybrid"].per_case["skills"] in (0.0, 1.0)


def test_an_empty_case_list_reports_zero_rather_than_dividing_by_zero(session):
    report = run_retrieval_eval(session, FakeEmbedder(), [], k=5)
    assert report.case_count == 0
    assert report.modes["hybrid"].recall_at_5 == 0.0
    assert report.delta == 0.0
