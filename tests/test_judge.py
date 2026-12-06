"""Free tests for the judge's single retry (no API key: a fake client replies).

The judge must ask again once when its JSON reply is malformed, and never more.
"""

import os
from types import SimpleNamespace

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")  # before deepeval is imported

from deepeval.metrics.g_eval.schema import ReasonScore  # noqa: E402

from evals.judge import ClaudeJudge, UsageTracker  # noqa: E402

GOOD = '{"reason": "All key facts present.", "score": 9}'
NO_SCORE = '{"reason": "All key facts present."}'


class FakeClient:
    """Stands in for anthropic.Anthropic(): returns the given replies in order."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        text = self.replies.pop(0)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        )


def _judge(replies):
    fake, tracker = FakeClient(replies), UsageTracker()
    return ClaudeJudge(tracker, client=fake), fake, tracker


def test_good_reply_is_used_once():
    judge, fake, tracker = _judge([GOOD])
    assert judge.generate("grade this", schema=ReasonScore) == GOOD
    assert fake.calls == 1 and tracker.judge_retries == 0


def test_missing_score_is_asked_again_once():
    judge, fake, tracker = _judge([NO_SCORE, GOOD])
    assert judge.generate("grade this", schema=ReasonScore) == GOOD
    assert fake.calls == 2 and tracker.judge_retries == 1
    assert tracker.calls == 2  # both calls are counted for cost


def test_invalid_json_is_asked_again_once():
    judge, fake, _ = _judge(["Score: nine out of ten", GOOD])
    assert judge.generate("grade this", schema=ReasonScore) == GOOD
    assert fake.calls == 2


def test_two_bad_replies_stop_after_one_retry():
    judge, fake, tracker = _judge([NO_SCORE, NO_SCORE])
    assert judge.generate("grade this", schema=ReasonScore) == NO_SCORE
    assert fake.calls == 2 and tracker.judge_retries == 1


def test_no_schema_means_no_check():
    judge, fake, _ = _judge(["plain text"])
    assert judge.generate("free text please") == "plain text"
    assert fake.calls == 1
