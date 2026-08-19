import json
import pathlib
import subprocess

import pytest
from sqlalchemy import select

from app.evals.corpus import (
    EvalCase,
    case_to_brief,
    case_to_parsed,
    corpus_dir,
    install_snapshot,
    load_cases,
    load_retrieval_cases,
    load_snapshot,
    load_voice_samples,
)
from app.library.embedder import FakeEmbedder
from app.models import LibraryEntry

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "library_snapshot.jsonl"
REAL = corpus_dir() / "library_snapshot.jsonl"
needs_real = pytest.mark.skipif(
    not REAL.exists(),
    reason="the real library snapshot is gitignored; generate it with `export-library`",
)
CASES = corpus_dir() / "jd_cases.jsonl"
needs_cases = pytest.mark.skipif(
    not CASES.exists(),
    reason="the job-description corpus is gitignored; it arrives through TAILOR_EVAL_CORPUS",
)


def test_the_synthetic_fixture_loads_and_is_all_verified():
    """The committed fixture is what CI exercises. It describes a fictional person on purpose."""
    entries = load_snapshot(path=FIXTURE)
    assert len(entries) >= 8
    assert all(entry.verified for entry in entries), "the snapshot is the citable corpus"
    assert len({entry.source_ref for entry in entries}) == len(entries)


def test_no_real_library_content_is_committed():
    """The real snapshot holds private contact details and must remain outside repository history."""
    tracked = subprocess.run(
        ["git", "ls-files", "api/evals/corpus/"],
        capture_output=True,
        text=True,
        cwd=pathlib.Path(__file__).parents[2],
        check=True,
    ).stdout.split()
    assert not [
        filename
        for filename in tracked
        if filename.endswith(("library_snapshot.jsonl", "voice_samples.jsonl"))
    ]


@needs_real
def test_the_real_snapshot_excludes_per_company_tailoring_notes():
    """Past tailoring notes are application metadata, not evidence about candidate experience."""
    refs = {entry.source_ref for entry in load_snapshot()}
    assert not [ref for ref in refs if "variant" in ref]
    assert "master.md#backlog-notes-company-d" not in refs


def test_installing_the_snapshot_embeds_every_entry(session):
    installed = install_snapshot(session, FakeEmbedder(), load_snapshot(path=FIXTURE))
    rows = session.scalars(select(LibraryEntry)).all()
    assert installed == len(rows)
    assert all(row.embedding is not None for row in rows)
    assert all(row.verified for row in rows)


def test_installing_the_snapshot_twice_does_not_duplicate(session):
    entries = load_snapshot(path=FIXTURE)
    install_snapshot(session, FakeEmbedder(), entries)
    install_snapshot(session, FakeEmbedder(), entries)
    rows = session.scalars(select(LibraryEntry)).all()
    assert len(rows) == len(entries)


@needs_cases
def test_the_case_corpus_loads():
    cases = load_cases()
    assert len(cases) >= 20, f"only {len(cases)} cases; the spec asks for roughly 30"
    assert len({case.case_id for case in cases}) == len(cases)
    assert all(case.question.strip() for case in cases)


def test_retrieval_labels_must_name_entries_that_exist():
    """Stable section anchors let CI reject mistyped labels without using private library text."""
    refs = {entry.source_ref for entry in load_snapshot(path=FIXTURE)}
    cases = load_retrieval_cases(known_refs=refs)
    assert len(cases) >= 10
    assert all(case.relevant_refs for case in cases)


def test_a_retrieval_label_naming_an_unknown_entry_fails_loudly(tmp_path):
    """A typo must fail here instead of masquerading as a permanent retrieval miss."""
    label_path = tmp_path / "retrieval_cases.jsonl"
    label_path.write_text(
        json.dumps(
            {
                "case_id": "typo",
                "query": "anything",
                "relevant_refs": ["master.md#no-such-entry"],
            }
        )
        + "\n"
    )
    with pytest.raises(ValueError, match="master.md#no-such-entry"):
        load_retrieval_cases(
            path=label_path,
            known_refs={"master.md#skills"},
        )


def test_a_case_becomes_a_parsed_jd_and_a_brief():
    case = EvalCase(
        case_id="x",
        company="Cortex Labs",
        role="Agent Infrastructure Engineer",
        requirements=["Strong Python and TypeScript"],
        brief="Cortex Labs builds agent infrastructure.",
        question="Tell us about an agentic system you have built.",
        word_limit=200,
    )
    parsed = case_to_parsed(case)
    assert parsed.company == "Cortex Labs"
    assert len(parsed.questions) == 1
    assert parsed.questions[0].word_limit == 200
    assert case_to_brief(case).summary.startswith("Cortex Labs builds")


def test_voice_samples_load():
    samples = load_voice_samples()
    assert isinstance(samples, list)
    assert all(sample.answer.strip() for sample in samples)


def test_corpus_dir_points_at_the_committed_data():
    """retrieval_cases.jsonl stays committed: it holds section anchors, not company or personal text."""
    assert corpus_dir().name == "corpus"
    assert (corpus_dir() / "retrieval_cases.jsonl").exists()


def test_a_missing_snapshot_raises_instead_of_evaluating_an_empty_library(tmp_path):
    """A missing private snapshot must never be reported as measured zero-quality retrieval."""
    with pytest.raises(FileNotFoundError, match="TAILOR_EVAL_CORPUS"):
        load_snapshot(path=tmp_path / "absent.jsonl")
