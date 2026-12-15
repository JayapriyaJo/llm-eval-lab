"""Paid evals: run the real assistant on the golden dataset and grade the answers.

Run with:  pytest -m eval --limit 2 -v   (trial)   or   pytest -m eval -v   (full)

- Faithfulness: is every claim in the answer supported by the retrieved pages?
  (catches hallucination: made-up facts that are not in the context)
- Answer relevancy: does the answer actually address the question?
- Correctness: does the answer match the answer key (expected_answer)? Catches
  answers that are true and on-topic but incomplete, or that drop a condition.
- Refusal: for questions the docs can't answer, does it say exactly "I don't know"?
  This one is a plain string check, no judge needed.
"""

import pytest
from deepeval.test_case import LLMTestCase

from evals import metrics
from evals.checks import is_idk
from evals.metrics import THRESHOLD

pytestmark = pytest.mark.eval


def _test_case(row, result, page_text) -> LLMTestCase:
    return LLMTestCase(
        input=row["question"],
        actual_output=result.answer,
        expected_output=row["expected_answer"],
        # What the model actually saw: the full text of the pages we retrieved.
        retrieval_context=[page_text[name] for name in result.sources],
    )


def _grade(metric, row, result, page_text, record):
    # ClaudeJudge already asks once more on a malformed reply. If the judge still
    # fails, record a judge error (score None) instead of crashing, so the row is
    # visible in the results file and never counted as an assistant failure.
    try:
        metric.measure(_test_case(row, result, page_text))
        score, reason = metric.score, metric.reason
    except Exception as e:  # noqa: BLE001 - any judge failure goes in the report
        score, reason = None, f"judge error: {type(e).__name__}: {e}"
    passed = score is not None and score >= THRESHOLD
    record({
        "id": row["id"], "run": row.get("run", 1), "category": row["category"],
        "metric": metric.__name__,
        "question": row["question"], "expected_answer": row["expected_answer"],
        "answer": result.answer, "sources": result.sources,
        "score": score, "threshold": THRESHOLD, "passed": passed,
        "reason": reason,
    })
    assert score is not None, f"{metric.__name__}: {reason}"
    assert passed, f"{metric.__name__} {score:.2f} < {THRESHOLD}: {reason}"


# The metrics themselves (steps, rubrics, versions) are built in evals/metrics.py.
def test_faithfulness(judged_row, ask, judge, page_text, record):
    _grade(metrics.faithfulness(judge), judged_row, ask(judged_row), page_text, record)


def test_answer_relevancy(judged_row, ask, judge, page_text, record):
    _grade(metrics.relevancy(judge), judged_row, ask(judged_row), page_text, record)


def test_correctness(judged_row, ask, judge, page_text, record):
    _grade(metrics.correctness(judge), judged_row, ask(judged_row), page_text, record)


def test_refusal(refusal_row, ask, record):
    result = ask(refusal_row)
    passed = is_idk(result.answer)
    record({
        "id": refusal_row["id"], "run": refusal_row.get("run", 1),
        "category": refusal_row["category"], "metric": "Refusal",
        "question": refusal_row["question"],
        "expected_answer": refusal_row["expected_answer"], "answer": result.answer,
        "sources": result.sources, "score": 1.0 if passed else 0.0, "threshold": 1.0,
        "passed": passed, "reason": None,
    })
    assert passed, f"Expected \"I don't know\", got: {result.answer!r}"
