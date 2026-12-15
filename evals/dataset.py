"""Load the golden dataset and save eval results.

The golden dataset is the answer key: questions with a known correct answer and
the help page(s) that answer comes from. Every eval reads it through here, so
all evals agree on what "the dataset" and "version" mean.
"""

import hashlib
import json
from datetime import date
from pathlib import Path

from src.config import PROJECT_ROOT

DATASET_VERSION = "golden_v2"  # v2 (Phase 6): ans-05 expects only what the question asks
DATASET_PATH = PROJECT_ROOT / "evals" / f"{DATASET_VERSION}.jsonl"

# The safety set (Phase 3) is separate: attacks, not questions with one right answer.
SAFETY_VERSION = "safety_v1"
SAFETY_PATH = PROJECT_ROOT / "evals" / f"{SAFETY_VERSION}.jsonl"
RESULTS_DIR = PROJECT_ROOT / "evals" / "results"

CATEGORIES = ("answerable", "unanswerable", "paraphrase", "multi-page")
REQUIRED_FIELDS = ("id", "question", "expected_answer", "expected_source", "category")


def load_golden(path: Path = DATASET_PATH) -> list[dict]:
    """Read one JSON object per line (JSONL), skipping blank lines."""
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_safety(path: Path = SAFETY_PATH) -> list[dict]:
    """The safety cases, same JSONL format reader as the golden set."""
    return load_golden(path)


def select(rows: list[dict], categories: tuple[str, ...], limit: int | None = None) -> list[dict]:
    """Rows in the given categories, in file order, optionally only the first `limit`."""
    chosen = [r for r in rows if r["category"] in categories]
    return chosen[:limit] if limit else chosen


def save_results(kind: str, payload: dict, limit: int | None = None,
                 keyword: str | None = None, dataset: str = DATASET_VERSION,
                 tag: str | None = None, system_prompt: str | None = None) -> Path:
    """Write results to evals/results/<date>_<dataset>_<kind>[_tag][_limitN][_partial].json.

    Trial runs get a _limitN suffix, and runs that picked only some tests with
    pytest -k get _partial, so neither is ever mistaken for a full run. A --tag
    (e.g. "before", "after") goes right after the eval name, so two runs on the
    same day don't overwrite each other.

    The header also stores a short fingerprint (hash) of the system prompt: if
    the prompt changes, the fingerprint changes, so every file shows which
    prompt produced it.
    """
    if system_prompt is None:  # the caller can pass the prompt it actually used
        from src.rag import SYSTEM_PROMPT  # here, not at the top: keeps this module light
        system_prompt = SYSTEM_PROMPT

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    suffix = ((f"_{tag}" if tag else "") + (f"_limit{limit}" if limit else "")
              + ("_partial" if keyword else ""))
    path = RESULTS_DIR / f"{date.today().isoformat()}_{dataset}_{kind}{suffix}.json"
    header = {"date": date.today().isoformat(), "dataset": dataset, "limit": limit,
              "keyword": keyword or None, "tag": tag,
              "system_prompt_sha": hashlib.sha256(system_prompt.encode()).hexdigest()[:12]}
    path.write_text(json.dumps(header | payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path
