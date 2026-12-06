"""The LLM judge for DeepEval, plus a token counter for cost control.

"LLM-as-judge": DeepEval's metrics ask a model to grade our assistant's answers
(e.g. "is each claim supported by the retrieved pages?"). We plug in Claude
Haiku 5.5 as that grader through DeepEval's DeepEvalBaseLLM interface.
"""

import asyncio
from dataclasses import dataclass

import anthropic
from deepeval.metrics.utils import trimAndLoadJson
from deepeval.models import DeepEvalBaseLLM

from src.config import MODEL

# Claude Haiku 5.5 prices in USD per million tokens (prompts under 100k tokens),
# from platform.claude.com/docs/en/models/haiku-5-5/overview.
INPUT_USD_PER_MTOK = 0.10
OUTPUT_USD_PER_MTOK = 0.50


@dataclass
class UsageTracker:
    """Adds up tokens from every API response, so we can report real cost."""
    input_tokens: int = 0
    output_tokens: int = 0  # includes any thinking tokens, which are billed as output
    calls: int = 0
    judge_retries: int = 0  # times the judge was asked again after a malformed reply

    def add(self, usage) -> None:
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self.calls += 1

    @property
    def cost_usd(self) -> float:
        return (self.input_tokens * INPUT_USD_PER_MTOK
                + self.output_tokens * OUTPUT_USD_PER_MTOK) / 1_000_000

    def summary(self) -> dict:
        return {"calls": self.calls, "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "cost_usd": round(self.cost_usd, 4),
                "judge_retries": self.judge_retries}


class CountingClient:
    """Stands in for anthropic.Anthropic() and records the usage of each call.

    src.rag.answer_question accepts any object with .messages.create(), so we
    can count the assistant's own tokens without changing the system under test.
    """

    def __init__(self, tracker: UsageTracker, client: anthropic.Anthropic | None = None):
        self.messages = _CountingMessages((client or anthropic.Anthropic()).messages, tracker)


class _CountingMessages:
    def __init__(self, messages, tracker: UsageTracker):
        self._messages = messages
        self._tracker = tracker

    def create(self, **kwargs):
        response = self._messages.create(**kwargs)
        self._tracker.add(response.usage)
        return response


class ClaudeJudge(DeepEvalBaseLLM):
    """Claude as DeepEval's grader.

    DeepEval's prompts ask for JSON; we return the model's text and DeepEval
    parses it. `effort="low"` keeps the judge's thinking (and cost) small.
    """

    def __init__(self, tracker: UsageTracker, model: str = MODEL, effort: str = "low",
                 client: anthropic.Anthropic | None = None):
        # `client` can be a fake in free tests, like answer_question's client.
        self.tracker = tracker
        self.effort = effort
        self.client = CountingClient(tracker, client)
        super().__init__(model)

    def load_model(self):
        return self.client

    def generate(self, prompt: str, schema=None, **kwargs) -> str:
        """Ask the judge, and ask once more if its reply is malformed.

        DeepEval passes `schema`: the shape it expects back (for GEval, a JSON
        object with a required "score"). We don't send it to the API; DeepEval
        parses our text as JSON. But we use it to check the reply: if the JSON
        doesn't parse or a required field is missing (the "KeyError: 'score'"
        seen in earlier runs), that is a formatting slip, not a verdict, so we
        ask once more. Only once: a second bad reply goes back to DeepEval and
        shows up as a judge error, so a broken judge can never loop or cost much.
        """
        text = self._ask(prompt)
        if schema is not None and not self._fits(text, schema):
            self.tracker.judge_retries += 1
            text = self._ask(prompt)
        return text

    def _ask(self, prompt: str) -> str:
        response = self.client.messages.create(
            model=self.name,
            max_tokens=4096,
            output_config={"effort": self.effort},
            messages=[{"role": "user", "content": prompt}],
        )
        # Keep only the text blocks (Haiku 5.5 may also return thinking blocks).
        return "".join(b.text for b in response.content if b.type == "text")

    @staticmethod
    def _fits(text: str, schema) -> bool:
        """True if the text holds JSON with every required field of the schema.
        Uses DeepEval's own JSON finder, so we check exactly what it will read."""
        try:
            data = trimAndLoadJson(text)
        except Exception:  # noqa: BLE001 - any parse failure means "malformed"
            return False
        required = [name for name, field in getattr(schema, "model_fields", {}).items()
                    if field.is_required()]
        return isinstance(data, dict) and all(name in data for name in required)

    async def a_generate(self, prompt: str, schema=None, **kwargs) -> str:
        return await asyncio.to_thread(self.generate, prompt, schema, **kwargs)

    def get_model_name(self) -> str:
        return f"{self.name} (effort={self.effort})"
