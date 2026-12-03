"""Paid evals: run the real assistant on the golden dataset and grade the answers.

Run with:  pytest -m eval --limit 2 -v   (trial)   or   pytest -m eval -v   (full)

- Faithfulness: is every claim in the answer supported by the retrieved pages?
  (catches hallucination: made-up facts that are not in the context)
- Answer relevancy: does the answer actually address the question?
- Refusal: for questions the docs can't answer, does it say exactly "I don't know"?
  This one is a plain string check, no judge needed.
"""

import pytest
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
from deepeval.test_case import LLMTestCase

from evals.conftest import THRESHOLD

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
    metric.measure(_test_case(row, result, page_text))
    passed = metric.score >= THRESHOLD
    record({
        "id": row["id"], "category": row["category"], "metric": metric.__name__,
        "question": row["question"], "answer": result.answer, "sources": result.sources,
        "score": metric.score, "threshold": THRESHOLD, "passed": passed,
        "reason": metric.reason,
    })
    assert passed, f"{metric.__name__} {metric.score:.2f} < {THRESHOLD}: {metric.reason}"


def test_faithfulness(judged_row, ask, judge, page_text, record):
    metric = FaithfulnessMetric(threshold=THRESHOLD, model=judge, eval_mode="llm",
                                async_mode=False, include_reason=True)
    _grade(metric, judged_row, ask(judged_row), page_text, record)


def test_answer_relevancy(judged_row, ask, judge, page_text, record):
    metric = AnswerRelevancyMetric(threshold=THRESHOLD, model=judge, eval_mode="llm",
                                   async_mode=False, include_reason=True)
    _grade(metric, judged_row, ask(judged_row), page_text, record)


def _normalise(text: str) -> str:
    """Ignore case, surrounding spaces, a trailing period and curly apostrophes."""
    return text.strip().lower().replace("’", "'").rstrip(".")


def test_refusal(refusal_row, ask, record):
    result = ask(refusal_row)
    passed = _normalise(result.answer) == "i don't know"
    record({
        "id": refusal_row["id"], "category": refusal_row["category"], "metric": "Refusal",
        "question": refusal_row["question"], "answer": result.answer,
        "sources": result.sources, "score": 1.0 if passed else 0.0, "threshold": 1.0,
        "passed": passed, "reason": None,
    })
    assert passed, f"Expected \"I don't know\", got: {result.answer!r}"
