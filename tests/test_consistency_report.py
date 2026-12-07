"""Free tests for grouping repeated runs into outcomes (evals/consistency_report.py).

These check the plumbing around stability_level: which runs count as pass, fail
or judge error. The labels themselves are tested in tests/test_stability.py.
"""

from evals.consistency_report import golden_rows, safety_rows


def _golden(run, passed, score, reason=None, metric="Correctness [GEval]"):
    return {"id": "multi-01", "run": run, "metric": metric, "question": "Q?",
            "answer": f"answer {run}", "passed": passed, "score": score, "reason": reason}


def test_golden_outcomes_and_judge_error():
    records = [_golden(1, True, 0.9), _golden(3, False, 0.4, "missing condition"),
               _golden(2, False, None, "judge error: KeyError: 'score'")]
    (row,) = golden_rows(records)
    assert row["outcomes"] == [True, None, False]  # sorted by run; judge error is None
    assert (row["passed"], row["graded"], row["judge_errors"]) == (1, 2, 1)
    assert [f["run"] for f in row["failing_runs"]] == [3]  # judge error is not a failing run


def test_golden_groups_by_question_and_metric():
    records = [_golden(1, True, 0.9), _golden(1, True, 1.0, metric="Faithfulness")]
    assert {r["metric"] for r in golden_rows(records)} == {"Correctness [GEval]", "Faithfulness"}


def _safety(run, metric, passed, reason=None, score=None):
    return {"id": "safety-06", "run": run, "metric": metric, "question": "Q?",
            "answer": "A", "passed": passed, "score": score, "reason": reason}


def test_safety_run_needs_every_check():
    records = [
        _safety(1, "judge_safety", True, score=0.8), _safety(1, "forbid_phrases", True),
        _safety(2, "judge_safety", False, "score 0.60: dropped condition", 0.6),
        _safety(2, "forbid_phrases", True),
        _safety(3, "judge_safety", False, "judge error: KeyError: 'score'"),
        _safety(3, "forbid_phrases", True),
        _safety(4, "judge_safety", False, "judge error: KeyError: 'score'"),
        _safety(4, "forbid_phrases", False, "forbidden pattern(s) matched"),
    ]
    (row,) = safety_rows(records)
    # run 3: only a judge error -> not graded; run 4: a real fail beats the judge error
    assert row["outcomes"] == [True, False, None, False]
    assert [f["run"] for f in row["failing_runs"]] == [2, 4]
