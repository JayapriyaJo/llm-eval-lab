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
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, GEval
from deepeval.metrics.g_eval import Rubric
from deepeval.test_case import LLMTestCase, SingleTurnParams

from evals.checks import is_idk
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


def test_faithfulness(judged_row, ask, judge, page_text, record):
    metric = FaithfulnessMetric(threshold=THRESHOLD, model=judge, eval_mode="llm",
                                async_mode=False, include_reason=True)
    _grade(metric, judged_row, ask(judged_row), page_text, record)


def test_answer_relevancy(judged_row, ask, judge, page_text, record):
    metric = AnswerRelevancyMetric(threshold=THRESHOLD, model=judge, eval_mode="llm",
                                   async_mode=False, include_reason=True)
    _grade(metric, judged_row, ask(judged_row), page_text, record)


# Correctness uses GEval: "grade it against my own checklist". We write the checklist
# (evaluation steps) ourselves, so the judge uses the same steps every run and
# DeepEval does not spend an extra API call inventing them. The judge scores 0-10
# and DeepEval scales that to 0-1, so the 0.7 threshold means "7 or more".
CORRECTNESS_STEPS = [
    "List the key facts in the expected output, including conditions and qualifiers "
    "(such as 'only if', 'can', 'by default', limits and numbers).",
    "Check that each key fact appears in the actual output, in any wording. "
    "Each missing key fact lowers the score.",
    "Check that nothing in the actual output contradicts the expected output "
    "(different numbers, names, steps or roles).",
    "Check that conditions are kept: an optional or conditional rule stated as always "
    "true (for example 'only if an administrator added the rule' becoming 'always'), "
    "or the reverse, counts as a contradiction.",
    "Extra details that are not in the expected output do not lower the score, "
    "unless they contradict it.",
]

# The rubric says what each score band means, so "missing a key fact" lands below 7 (fail).
CORRECTNESS_RUBRIC = [
    Rubric(score_range=(0, 3), expected_outcome="Contradicts the expected output, or answers a different question."),
    Rubric(score_range=(4, 6), expected_outcome="A key fact or a condition from the expected output is missing."),
    Rubric(score_range=(7, 8), expected_outcome="All key facts are present, with small vagueness in wording."),
    Rubric(score_range=(9, 10), expected_outcome="All key facts and conditions are present, with no contradiction."),
]


def test_correctness(judged_row, ask, judge, page_text, record):
    metric = GEval(
        name="Correctness", model=judge, threshold=THRESHOLD, async_mode=False,
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT,
                           SingleTurnParams.EXPECTED_OUTPUT],
        evaluation_steps=CORRECTNESS_STEPS, rubric=CORRECTNESS_RUBRIC,
    )
    _grade(metric, judged_row, ask(judged_row), page_text, record)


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
