from app.evals.gate import check


def _report(**overrides):
    report = {
        "model": "generator",
        "judge_model": "judge",
        "case_count": 30,
        "failed_cases": 0,
        "voice_corpus_size": 5,
        "axes": {
            "grounding": {"mean": 4.5, "min": 4, "max": 5, "n": 30},
            "voice": {"mean": 4.0, "min": 3, "max": 5, "n": 30},
            "coverage": {"mean": 4.2, "min": 3, "max": 5, "n": 30},
        },
        "skipped_axes": [],
        "deterministic": {
            "answers_with_unsupported_claims": 2,
            "answers_over_limit": 0,
        },
        "retrieval": {
            "case_count": 12,
            "k": 5,
            "modes": {"hybrid": {"recall_at_5": 0.8}},
        },
    }
    report.update(overrides)
    return report


def test_an_unchanged_report_passes():
    assert check(_report(), _report()) == []


def test_a_different_judge_model_requires_a_new_baseline():
    failures = check(_report(judge_model="more-lenient-judge"), _report())
    assert any("judge_model" in failure for failure in failures)


def test_an_axis_drop_beyond_tolerance_fails():
    degraded = _report()
    degraded["axes"]["grounding"]["mean"] = 3.9
    failures = check(
        degraded,
        _report(),
        tolerance={"grounding": 0.3},
    )
    assert len(failures) == 1
    assert "grounding" in failures[0]
    assert "3.9" in failures[0] and "4.5" in failures[0]


def test_an_axis_drop_inside_tolerance_passes():
    """A small sampled-score wobble must not fail CI."""
    degraded = _report()
    degraded["axes"]["grounding"]["mean"] = 4.3
    assert check(
        degraded,
        _report(),
        tolerance={"grounding": 0.3},
    ) == []


def test_an_improvement_never_fails():
    improved = _report()
    improved["axes"]["grounding"]["mean"] = 5.0
    assert check(improved, _report()) == []


def test_a_hallucination_fails_regardless_of_the_mean():
    """A grounding score of one must never be averaged away by the other cases."""
    degraded = _report()
    degraded["axes"]["grounding"]["min"] = 1
    failures = check(degraded, _report())
    assert any("grounding" in failure and "1" in failure for failure in failures)


def test_a_recall_drop_fails():
    degraded = _report()
    degraded["retrieval"]["modes"]["hybrid"]["recall_at_5"] = 0.7
    failures = check(degraded, _report())
    assert any("recall" in failure for failure in failures)


def test_a_small_recall_wobble_passes():
    degraded = _report()
    degraded["retrieval"]["modes"]["hybrid"]["recall_at_5"] = 0.78
    assert not any(
        "recall" in failure for failure in check(degraded, _report())
    )


def test_a_missing_retrieval_report_fails_when_the_baseline_has_one():
    degraded = _report(retrieval=None)
    failures = check(degraded, _report())
    assert any("retrieval" in failure and "missing" in failure for failure in failures)


def test_retrieval_k_must_match_the_baseline():
    degraded = _report()
    degraded["retrieval"]["k"] = 10
    failures = check(degraded, _report())
    assert any("retrieval k" in failure for failure in failures)


def test_a_shrinking_retrieval_corpus_fails():
    degraded = _report()
    degraded["retrieval"]["case_count"] = 11
    failures = check(degraded, _report())
    assert any("retrieval corpus shrank" in failure for failure in failures)


def test_missing_hybrid_recall_fails_when_the_baseline_has_it():
    degraded = _report()
    del degraded["retrieval"]["modes"]["hybrid"]["recall_at_5"]
    failures = check(degraded, _report())
    assert any(
        "hybrid recall" in failure and "missing" in failure
        for failure in failures
    )


def test_too_many_failed_cases_fails():
    degraded = _report(failed_cases=5)
    assert any("failed" in failure for failure in check(degraded, _report()))


def test_a_couple_of_transient_failures_pass():
    assert not any(
        "failed" in failure
        for failure in check(_report(failed_cases=2), _report())
    )


def test_an_axis_the_baseline_gated_but_the_report_skipped_fails():
    """Silently dropping a previously gated axis must not read as a pass."""
    degraded = _report()
    del degraded["axes"]["voice"]
    degraded["skipped_axes"] = ["voice"]
    failures = check(degraded, _report())
    assert any("voice" in failure for failure in failures)


def test_an_axis_neither_side_gated_is_not_missed():
    baseline = _report()
    del baseline["axes"]["voice"]
    baseline["skipped_axes"] = ["voice"]
    report = _report()
    del report["axes"]["voice"]
    report["skipped_axes"] = ["voice"]
    assert check(report, baseline) == []


def test_a_shrinking_corpus_fails():
    """Deleting low-scoring cases must never make the gate easier to pass."""
    failures = check(_report(case_count=20), _report())
    assert any(
        "case_count" in failure or "corpus" in failure for failure in failures
    )
