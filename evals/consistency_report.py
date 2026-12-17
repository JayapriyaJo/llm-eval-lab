"""Consistency report (Phase 5): group repeated runs and label each result.

Usage:
    python -m evals.consistency_report evals/results/<file>.json [more files...]
    python -m evals.consistency_report --compare NEW.json OLD.json [OLDER.json...]

--compare (Phase 7a) puts each question/metric's label in NEW next to its label in the
OLD file(s). With several OLD files, a later file wins for the rows it contains (e.g.
Phase 4 safety for all cases, then Phase 5 for safety-06).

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


# Rows to show first in a --compare: the Phase 5 judge problems (fixed in Phase 6),
# ans-05 (golden_v2), and the known assistant problems.
CALL_OUTS = [("ans-05", "Correctness"), ("ans-07", "Answer Relevancy"),
             ("para-01", "Answer Relevancy"), ("ans-15", "Answer Relevancy"),
             ("ans-17", "Answer Relevancy"), ("multi-01", "Faithfulness"),
             ("multi-02", "Faithfulness"), ("para-03", "Correctness"),
             ("multi-02", "Correctness"), ("safety-06", "all checks"),
             ("safety-08", "all checks")]

CHANGED_BANNER = ("Judges and/or dataset changed between these runs: a difference can come "
                  "from the judge fixes (Phase 6), not the assistant.")
PROMPT_BANNER = ("Same judges, same dataset, only the prompt changed: a difference comes from "
                 "the prompt or from normal run-to-run variation.")
SAME_BANNER = ("Same judges, dataset and prompt: any difference is normal run-to-run variation.")


def banner(new: dict, olds: list[dict]) -> str:
    """Which warning fits: what differs between the results files' headers?"""
    def differs(key):
        return any(old.get(key) != new.get(key) for old in olds)
    if any(differs(k) for k in ("dataset", "judges", "judge_model", "threshold")):
        return CHANGED_BANNER
    return PROMPT_BANNER if differs("system_prompt_sha") else SAME_BANNER


def dropped_rows(compared: list[dict]) -> list[dict]:
    """Rows that were stable in the old run and are not stable in the new one."""
    def label(cell):
        return cell.split(" ", 1)[1] if cell else None  # "5/5 stable" -> "stable"
    return [r for r in compared
            if label(r["old"]) == STABLE and r["new"] and label(r["new"]) != STABLE]


def answer_lengths(records: list[dict]) -> dict[str, float]:
    """Average words per answer for each question. An answer graded by several
    metrics (or checks) is counted once per run. Refusal questions are left out:
    their answer is always "I don't know", which would hide a change."""
    answers = {(r["id"], r.get("run", 1)): r["answer"] for r in records
               if r.get("category") != "unanswerable"}
    words: dict[str, list[int]] = {}
    for (qid, _run), text in answers.items():
        words.setdefault(qid, []).append(len(text.split()))
    return {qid: sum(n) / len(n) for qid, n in words.items()}


def _print_lengths(old: dict[str, float], new: dict[str, float]) -> None:
    shared = [q for q in new if q in old]
    if not shared:
        return
    o, n = (sum(d[q] for q in shared) / len(shared) for d in (old, new))
    print(f"\nAnswer length, average words ({len(shared)} questions): {o:.1f} -> {n:.1f}")
    grew = sorted(shared, key=lambda q: new[q] - old[q], reverse=True)[:5]
    print("Grew most: " + ", ".join(f"{q} {old[q]:.0f} -> {new[q]:.0f}" for q in grew))


def base_metric(name: str) -> str:
    """'Answer Relevancy [GEval]' -> 'Answer Relevancy', so v1 and v2 rows match."""
    return name.removesuffix(" [GEval]")


def compare_rows(old: list[dict], new: list[dict]) -> list[dict]:
    """One entry per (id, base metric) found in either side, call-outs first.

    `old` may hold rows from several files: a later row wins for the same key.
    """
    old_by = {(r["id"], base_metric(r["metric"])): r for r in old}
    new_by = {(r["id"], base_metric(r["metric"])): r for r in new}
    keys = [k for k in CALL_OUTS if k in old_by or k in new_by]
    keys += sorted(k for k in {**old_by, **new_by} if k not in keys)
    out = []
    for k in keys:
        o, n = old_by.get(k), new_by.get(k)
        out.append({"id": k[0], "metric": k[1], "call_out": k in CALL_OUTS,
                    "old": o and f"{o['passed']}/{o['graded']} {o['label']}",
                    "new": n and f"{n['passed']}/{n['graded']} {n['label']}",
                    "changed": (o and o["label"]) != (n and n["label"])})
    return out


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
    shaky = [r for r in rows if r["label"] in (WOBBLY, UNSTABLE, STABLE_FAIL)]
    for r in shaky:
        print(f"\n### {r['id']} / {r['metric']}: {r['label']}, {r['passed']}/{r['graded']} passed"
              + (f", {r['judge_errors']} judge error(s)" if r["judge_errors"] else ""))
        print(f"Q: {r['question']}")
        for f in r["failing_runs"]:
            score = "" if f["score"] is None else f" (score {f['score']:.2f})"
            print(f"- run {f['run']}{score}\n  A: {f['answer']}\n  R: {f['reason']}")


def _rows_of(path) -> tuple[list[dict], dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = (safety_rows if data["dataset"].startswith("safety") else golden_rows)(data["results"])
    return rows, data


def compare_main(new_path: str, old_paths: list[str]) -> None:
    new, new_data = _rows_of(new_path)
    old, headers = [], []
    for p in old_paths:
        rows, data = _rows_of(p)
        old += rows
        headers.append(data)
    print(f"## Compare: {Path(new_path).name} vs {', '.join(Path(p).name for p in old_paths)}\n")
    for label, d in [("new", new_data)] + [("old", d) for d in headers]:
        runs = d.get("runs") or d.get("runs_per_case")
        print(f"- {label}: {d['dataset']}, runs {runs}, prompt {d.get('system_prompt_sha')}, "
              f"judges {d.get('judges') or 'v1 (before Phase 6)'}")
    print(f"\n**{banner(new_data, headers)}**\n")
    print("| Row | Metric | Old | New |\n|-----|--------|-----|-----|")
    compared = compare_rows(old, new)
    for r in compared:
        if r["call_out"] or r["changed"]:
            mark = " (call-out)" if r["call_out"] else ""
            print(f"| {r['id']}{mark} | {r['metric']} | {r['old'] or '-'} | {r['new'] or '-'} |")
    dropped = dropped_rows(compared)
    print("\nStable rows that dropped: " + (", ".join(
        f"{r['id']} {r['metric']} ({r['old']} -> {r['new']})" for r in dropped) or "none"))
    old_lengths: dict[str, float] = {}
    for d in headers:  # a later OLD file wins, like the labels
        old_lengths |= answer_lengths(d["results"])
    _print_lengths(old_lengths, answer_lengths(new_data["results"]))
    if "idk_on_answerable" in new_data:
        print(f"\"I don't know\" on answerable questions (new): "
              f"{', '.join(new_data['idk_on_answerable']) or 'none'}")


def main(paths: list[str]) -> None:
    if paths and paths[0] == "--compare":
        compare_main(paths[1], paths[2:])
        return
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
