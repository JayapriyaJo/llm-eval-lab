"""Load the golden dataset and save eval results.

The golden dataset is the answer key: questions with a known correct answer and
the help page(s) that answer comes from. Every eval reads it through here, so
all evals agree on what "the dataset" and "version" mean.
"""

import json
from datetime import date
from pathlib import Path

from src.config import PROJECT_ROOT

DATASET_VERSION = "golden_v1"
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
                 keyword: str | None = None, dataset: str = DATASET_VERSION) -> Path:
    """Write results to evals/results/<date>_<dataset>_<kind>[_limitN][_partial].json.

    Trial runs get a _limitN suffix, and runs that picked only some tests with
    pytest -k get _partial, so neither is ever mistaken for a full run.
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    suffix = (f"_limit{limit}" if limit else "") + ("_partial" if keyword else "")
    path = RESULTS_DIR / f"{date.today().isoformat()}_{dataset}_{kind}{suffix}.json"
    header = {"date": date.today().isoformat(), "dataset": dataset, "limit": limit,
              "keyword": keyword or None}
    path.write_text(json.dumps(header | payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path
