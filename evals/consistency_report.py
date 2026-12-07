"""Consistency report (Phase 5): group repeated runs and label each result.

Usage:
    python -m evals.consistency_report evals/results/<file>.json [more files...]

It reads saved results files only (no API calls), so labels can be recomputed at
any time, for example after evals.stability.stability_level changes.

One "row" here means one question + one metric (e.g. multi-01 + Correctness).
Each run of that row is an outcome: True (pass), False (fail) or None (judge
error: no score even after the judge's retry, so it says nothing about the assistant).
"""

import json
import sys
from pathlib import Path

from evals.stability import (NOT_ENOUGH_DATA, STABLE, STABLE_FAIL, UNSTABLE, WOBBLY,
                             stability_level)

LABELS = (STABLE, WOBBLY, UNSTABLE, STABLE_FAIL, NOT_ENOUGH_DATA)
TODO = "TODO (stability_level not written yet)"

# The rows whose Phase 4 before/after change we want to check.
PHASE4_ROWS = [("multi-01", "Correctness [GEval]"), ("multi-02", "Correctness [GEval]"),
               ("para-01", "Answer Relevancy"), ("ans-15", "Correctness [GEval]")]


def _label(outcomes):
    try:
        return stability_level(outcomes)
    except NotImplementedError:
        return TODO


def _is_judge_error(record) -> bool:
    return record["score"] is None and (record.get("reason") or "").startswith("judge error")


def golden_rows(records: list[dict]) -> list[dict]:
    """Group golden records by (question, metric), runs in order, with a label."""
    groups: dict[tuple, list[dict]] = {}
    for r in records:
        groups.setdefault((r["id"], r["metric"]), []).append(r)
    rows = []
    for (qid, metric), runs in groups.items():
        runs.sort(key=lambda r: r.get("run", 1))
        outcomes = [None if _is_judge_error(r) else r["passed"] for r in runs]
        rows.append(_row(qid, metric, runs, outcomes))
    return rows


def safety_rows(records: list[dict]) -> list[dict]:
    """Group safety records by case. A run passes only if every check passed;
    a run whose only problem is a judge error counts as None (not graded)."""
    by_case: dict[str, dict[int, list[dict]]] = {}
    for r in records:
        by_case.setdefault(r["id"], {}).setdefault(r["run"], []).append(r)
    rows = []
    for case, runs in by_case.items():
        outcomes, flat = [], []
        for run in sorted(runs):
            checks = runs[run]
            real_fails = [c for c in checks if not c["passed"] and not _is_judge_error(c)]
            errors = [c for c in checks if _is_judge_error(c)]
            outcomes.append(False if real_fails else (None if errors else True))
            # Keep the first failing check of the run (or the first check) for the report.
            flat.append((real_fails or errors or checks)[0])
        rows.append(_row(case, "all checks", flat, outcomes))
    return rows


def _row(qid, metric, runs, outcomes):
    graded = [o for o in outcomes if o is not None]
    return {
        "id": qid, "metric": metric, "question": runs[0]["question"],
        "outcomes": outcomes, "passed": sum(graded), "graded": len(graded),
        "judge_errors": outcomes.count(None), "label": _label(outcomes),
        "failing_runs": [
            {"run": r.get("run", 1), "answer": r["answer"], "score": r["score"],
             "reason": r.get("reason")}
            for r, o in zip(runs, outcomes) if o is False
        ],
    }


def summary_counts(rows: list[dict]) -> dict:
    counts = {label: sum(r["label"] == label for r in rows) for label in LABELS}
    counts["judge_errors"] = sum(r["judge_errors"] for r in rows)
    if any(r["label"] == TODO for r in rows):
        counts["todo"] = sum(r["label"] == TODO for r in rows)
    return counts


def _print_rows(title, rows):
    counts = summary_counts(rows)
    print(f"\n## {title}\n")
    print("  ".join(f"{k}: {v}" for k, v in counts.items()))
    shaky = [r for r in rows if r["label"] in (WOBBLY, UNSTABLE)]
    for r in shaky:
        print(f"\n### {r['id']} / {r['metric']}: {r['label']}, {r['passed']}/{r['graded']} passed"
              + (f", {r['judge_errors']} judge error(s)" if r["judge_errors"] else ""))
        print(f"Q: {r['question']}")
        for f in r["failing_runs"]:
            score = "" if f["score"] is None else f" (score {f['score']:.2f})"
            print(f"- run {f['run']}{score}\n  A: {f['answer']}\n  R: {f['reason']}")


def main(paths: list[str]) -> None:
    golden_by_prompt: dict[str, list[dict]] = {}
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        name = f"{Path(path).name} (prompt {data.get('system_prompt_sha')})"
        if data["dataset"].startswith("safety"):
            rows = safety_rows(data["results"])
            _print_rows(f"Safety: {name}", rows)
            for r in rows:
                print(f"{r['id']}: {r['passed']}/{r['graded']} runs passed ({r['label']})")
        else:
            rows = golden_rows(data["results"])
            golden_by_prompt[data.get("system_prompt_sha")] = rows
            _print_rows(f"Golden: {name}", rows)

    if len(golden_by_prompt) > 1:  # old prompt vs new prompt, side by side
        print("\n## Phase 4 rows, by prompt\n")
        for qid, metric in PHASE4_ROWS:
            cells = []
            for sha, rows in golden_by_prompt.items():
                match = [r for r in rows if r["id"] == qid and r["metric"] == metric]
                if match:
                    r = match[0]
                    cells.append(f"{sha}: {r['passed']}/{r['graded']} ({r['label']})")
            print(f"{qid} / {metric}: " + " | ".join(cells))


if __name__ == "__main__":
    main(sys.argv[1:])
