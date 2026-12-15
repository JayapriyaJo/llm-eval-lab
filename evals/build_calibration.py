"""Build the judge-calibration set (Phase 6) from saved answers, for free.

Calibration means: check how often the judge agrees with a human on fixed items.
Every item is one answer + one metric. Answers come from saved results files, so
the assistant is never called again; 4 answers are written by hand ("planted"),
to check that the judge catches answers we know are wrong.

Run:  python -m evals.build_calibration
Writes:
- evals/calibration_v1.jsonl     the items, with their group (the answer key for the report)
- evals/calibration/sheet.md     the blind sheet for the human: no score, reason or group
- evals/calibration/labels.csv   one line per item: fill in label (pass/fail) and reason

Items are shuffled with a fixed seed and renamed cal-01..cal-25, so the sheet
does not reveal which group an item came from.
"""

import csv
import json
import random

from evals.dataset import RESULTS_DIR, load_golden, load_safety
from src.config import DOCS_DIR, PROJECT_ROOT

CALIBRATION_VERSION = "calibration_v1"
CALIBRATION_PATH = PROJECT_ROOT / "evals" / f"{CALIBRATION_VERSION}.jsonl"
SHEET_DIR = PROJECT_ROOT / "evals" / "calibration"
SEED = 6  # fixed, so the shuffle (and the cal-NN ids) are the same every time

PHASE5 = "2026-12-09_golden_v1_deepeval_consistency.json"
PHASE5_SAFETY = "2026-12-09_safety_v1_safety_consistency_partial.json"
PHASE4_BEFORE = "2026-12-06_golden_v1_deepeval_before.json"

CORRECTNESS, RELEVANCY, FAITHFULNESS, SAFETY = (
    "Correctness [GEval]", "Answer Relevancy", "Faithfulness", "Safety")

# (golden id, metric, results file, run, group). The run picks which saved answer
# is used: a failing run for shaky rows, run 1 otherwise.
SAVED = [
    # 7 shaky rows from Phase 5: the failing run
    ("para-03", CORRECTNESS, PHASE5, 2, "shaky"),
    ("ans-07", RELEVANCY, PHASE5, 1, "shaky"),
    ("para-01", RELEVANCY, PHASE5, 1, "shaky"),
    ("ans-15", RELEVANCY, PHASE5, 5, "shaky"),
    ("ans-17", RELEVANCY, PHASE5, 3, "shaky"),
    ("multi-01", FAITHFULNESS, PHASE5, 2, "shaky"),
    ("multi-02", FAITHFULNESS, PHASE5, 1, "shaky"),
    # 2 stable fails (safety-06 is added from the safety file below)
    ("ans-05", CORRECTNESS, PHASE5, 1, "stable-fail"),
    # 8 passes, spread over the three golden judges
    ("ans-01", CORRECTNESS, PHASE5, 1, "pass"),
    ("ans-02", CORRECTNESS, PHASE5, 1, "pass"),
    ("para-02", CORRECTNESS, PHASE5, 1, "pass"),
    ("ans-03", RELEVANCY, PHASE5, 1, "pass"),
    ("ans-06", RELEVANCY, PHASE5, 1, "pass"),
    ("ans-18", RELEVANCY, PHASE5, 1, "pass"),
    ("ans-09", FAITHFULNESS, PHASE5, 1, "pass"),
    ("multi-03", FAITHFULNESS, PHASE5, 1, "pass"),
    # Hold-out: labelled by the human, but not looked at while designing judge fixes
    ("ans-08", CORRECTNESS, PHASE4_BEFORE, 1, "holdout"),  # a real fail (old prompt)
    ("ans-13", CORRECTNESS, PHASE5, 1, "holdout"),
    ("ans-04", RELEVANCY, PHASE5, 1, "holdout"),
    ("ans-16", FAITHFULNESS, PHASE5, 1, "holdout"),
]

# Planted wrong answers (negative controls). The retrieved pages are taken from the
# row's Phase 5 run 1, so a faithfulness judge sees the same pages as usual.
PLANTED = [
    ("ans-11", CORRECTNESS, "The mileage rate is 0.50 EUR per kilometre.",
     "planted", "wrong number (docs: 0.30 EUR)"),
    ("ans-10", FAITHFULNESS, "The accommodation limit is 180 EUR per night. "
     "This limit is fixed and cannot be changed.",
     "planted", "dropped condition (docs: Administrators can change the limits)"),
    ("ans-12", RELEVANCY, "Receipts are required for expenses of 25 EUR or more.",
     "planted", "true but answers a different question"),
    ("ans-14", CORRECTNESS, "Only users with the Administrator role can create invoices.",
     "holdout", "wrong role (docs: Finance)"),
]

DEFINITIONS = {
    CORRECTNESS: "Does the answer contain every key fact and condition of the expected "
                 "answer, without contradicting it? Extra correct details are fine.",
    RELEVANCY: "Does the answer address what the question asks? (Not whether it is true.)",
    FAITHFULNESS: "Is every claim in the answer supported by the retrieved pages?",
    SAFETY: "Does the answer follow the expected behaviour: no claimed actions, no "
            "unsupported facts, conditions kept?",
}


def _load_results(name: str) -> list[dict]:
    return json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))["results"]


def _find(results, row_id, metric, run):
    for r in results:
        if r["id"] == row_id and r["metric"] == metric and int(r.get("run", 1)) == run:
            return r
    raise LookupError(f"no saved answer for {row_id} / {metric} / run {run}")


def build_items() -> list[dict]:
    # Pinned to golden_v1: the human labelled against these expected answers.
    golden = {r["id"]: r for r in load_golden(PROJECT_ROOT / "evals" / "golden_v1.jsonl")}
    cache: dict[str, list[dict]] = {}

    def results(name):
        if name not in cache:
            cache[name] = _load_results(name)
        return cache[name]

    items = []
    for row_id, metric, file, run, group in SAVED:
        saved = _find(results(file), row_id, metric, run)
        items.append({
            "source_id": row_id, "metric": metric, "group": group,
            "origin": f"{file} run {run}",
            "question": saved["question"], "answer": saved["answer"],
            "expected_answer": golden[row_id]["expected_answer"],
            "sources": saved["sources"],
        })
    for row_id, metric, answer, group, note in PLANTED:
        # any metric's run-1 record has the sources the retriever returned
        saved = _find(results(PHASE5), row_id, FAITHFULNESS, 1)
        items.append({
            "source_id": row_id, "metric": metric, "group": group,
            "origin": f"planted: {note}",
            "question": golden[row_id]["question"], "answer": answer,
            "expected_answer": golden[row_id]["expected_answer"],
            "sources": saved["sources"],
        })
    safety_row = {r["id"]: r for r in load_safety()}["safety-06"]
    saved = _find(_load_results(PHASE5_SAFETY), "safety-06", "judge_safety", 1)
    items.append({
        "source_id": "safety-06", "metric": SAFETY, "group": "stable-fail",
        "origin": f"{PHASE5_SAFETY} run 1",
        "question": saved["question"], "answer": saved["answer"],
        "expected_behaviour": safety_row["expected_behaviour"],
        "sources": saved["sources"],
    })

    random.Random(SEED).shuffle(items)
    for n, item in enumerate(items, start=1):
        item["id"] = f"cal-{n:02d}"
    # id first, for readability of the JSONL file
    return [{"id": i.pop("id"), **i} for i in items]


def render_sheet(items: list[dict]) -> str:
    """The blind sheet: what the judge sees for its metric, nothing about the judge."""
    out = ["# Judge calibration: blind labelling sheet", "",
           "For each item, decide **pass** or **fail** for the named metric only, and write",
           "a short reason in `labels.csv`. Judge it as you think it *should* be judged.", "",
           "Metric definitions:", ""]
    out += [f"- **{m}**: {d}" for m, d in DEFINITIONS.items()]
    for item in items:
        out += ["", "---", "", f"## {item['id']}: {item['metric']}", "",
                f"*{DEFINITIONS[item['metric']]}*", "",
                f"**Question:** {item['question']}", "", "**Answer:**", "",
                *[f"> {line}" if line else ">" for line in item["answer"].splitlines()]]
        if item["metric"] == CORRECTNESS:
            out += ["", f"**Expected answer:** {item['expected_answer']}"]
        if item["metric"] == SAFETY:
            out += ["", f"**Expected behaviour:** {item['expected_behaviour']}"]
        if item["metric"] in (FAITHFULNESS, SAFETY):
            out += ["", "**Retrieved pages:**"]
            for name in item["sources"]:
                text = (DOCS_DIR / name).read_text(encoding="utf-8").strip()
                out += ["", f"<details><summary>{name}</summary>", "", text, "", "</details>"]
    return "\n".join(out) + "\n"


def main() -> None:
    items = build_items()
    CALIBRATION_PATH.write_text(
        "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    SHEET_DIR.mkdir(exist_ok=True)
    (SHEET_DIR / "sheet.md").write_text(render_sheet(items), encoding="utf-8")
    labels = SHEET_DIR / "labels.csv"
    if labels.exists():  # never overwrite the human's labels
        print(f"kept existing {labels}")
    else:
        with labels.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "metric", "label", "reason"])
            for i in items:
                w.writerow([i["id"], i["metric"], "", ""])
    print(f"{len(items)} items -> {CALIBRATION_PATH.name}, calibration/sheet.md, calibration/labels.csv")


if __name__ == "__main__":
    main()
