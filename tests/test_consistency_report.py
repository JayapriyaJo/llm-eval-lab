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


# --- --compare (Phase 7a) ---

from evals.consistency_report import base_metric, compare_rows  # noqa: E402


def test_base_metric_matches_v1_and_v2_names():
    assert base_metric("Answer Relevancy [GEval]") == base_metric("Answer Relevancy")
    assert base_metric("Correctness [GEval]") == "Correctness"


def _row(qid, metric, passed, label):
    return {"id": qid, "metric": metric, "passed": passed, "graded": 5, "label": label}


def test_compare_rows_call_outs_first_and_later_old_file_wins():
    old = [_row("ans-01", "Faithfulness", 5, "stable"),
           _row("ans-07", "Answer Relevancy", 2, "unstable"),
           _row("safety-06", "all checks", 2, "unstable"),   # older file (e.g. 3 runs)
           _row("safety-06", "all checks", 0, "stable fail")]  # newer file wins
    new = [_row("ans-01", "Faithfulness", 5, "stable"),
           _row("ans-07", "Answer Relevancy [GEval]", 5, "stable"),
           _row("safety-06", "all checks", 0, "stable fail")]
    rows = compare_rows(old, new)
    assert [r["id"] for r in rows] == ["ans-07", "safety-06", "ans-01"]
    ans07, s06, ans01 = rows
    assert (ans07["old"], ans07["new"], ans07["changed"]) == ("2/5 unstable", "5/5 stable", True)
    assert (s06["old"], s06["changed"]) == ("0/5 stable fail", False)
    assert ans01 == {**ans01, "call_out": False, "changed": False}


# --- --compare extras (Phase 7b) ---

from evals.consistency_report import (CHANGED_BANNER, PROMPT_BANNER, SAME_BANNER,  # noqa: E402
                                      answer_lengths, banner, dropped_rows)


def test_banner_says_what_really_changed():
    base = {"dataset": "golden_v2", "judges": {"relevancy": "relevancy_v2"},
            "judge_model": "m", "threshold": 0.7, "system_prompt_sha": "old"}
    assert banner(base, [base]) == SAME_BANNER
    assert banner({**base, "system_prompt_sha": "new"}, [base]) == PROMPT_BANNER
    assert banner({**base, "dataset": "golden_v3"}, [base]) == CHANGED_BANNER
    without_judges = {k: v for k, v in base.items() if k != "judges"}  # before Phase 7a
    assert banner(base, [without_judges]) == CHANGED_BANNER


def test_dropped_rows_only_lists_stable_rows_that_got_worse():
    old = [_row("a", "M", 5, "stable"), _row("b", "M", 5, "stable"),
           _row("c", "M", 4, "wobbly"), _row("d", "M", 5, "stable")]
    new = [_row("a", "M", 4, "wobbly"), _row("b", "M", 5, "stable"),
           _row("c", "M", 1, "unstable"), _row("d", "M", 0, "stable fail")]
    assert [r["id"] for r in dropped_rows(compare_rows(old, new))] == ["a", "d"]


def test_answer_lengths_count_each_answer_once_and_skip_refusals():
    records = [
        {"id": "a", "run": 1, "category": "answerable", "answer": "one two"},
        {"id": "a", "run": 1, "category": "answerable", "answer": "one two"},  # 2nd metric
        {"id": "a", "run": 2, "category": "answerable", "answer": "one two three four"},
        {"id": "u", "run": 1, "category": "unanswerable", "answer": "I don't know"},
    ]
    assert answer_lengths(records) == {"a": 3}
