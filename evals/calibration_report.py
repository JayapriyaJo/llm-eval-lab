"""Compare the judge with the human labels (Phase 6). Free: reads saved files only.

Run:
    python -m evals.calibration_report evals/results/<date>_calibration_v1_judge-v1_main.json [more files]

For each judge results file it prints:
- agreement: how often the judge's pass/fail equals the human label, overall and per metric
- every disagreement: the human label and reason, the judge's score and reason, and
  whether the judge was too strict (judge fail, human pass) or too lenient (judge pass, human fail)
- whether every planted wrong answer was caught (judged fail)
Items are split into the main set and the hold-out set, reported separately.
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from evals.build_calibration import SHEET_DIR
from evals.calibrate import load_items

TOO_STRICT, TOO_LENIENT = "too strict", "too lenient"


def load_labels(path: Path = SHEET_DIR / "labels.csv") -> dict[str, dict]:
    """id -> {label: True (pass) / False (fail), reason}. Rows with no label are skipped.

    A reason with an unquoted comma splits into extra columns; we join them back.
    """
    labels = {}
    with path.open(newline="", encoding="utf-8") as f:
        rows = csv.reader(f)
        next(rows)  # header
        for row in rows:
            if len(row) < 3 or not row[2].strip():
                continue
            label = row[2].strip().lower()
            if label not in ("pass", "fail"):
                raise ValueError(f"{row[0]}: label must be pass or fail, got {row[2]!r}")
            labels[row[0]] = {"label": label == "pass", "reason": ",".join(row[3:]).strip()}
    return labels


def compare(judged: list[dict], labels: dict[str, dict]) -> dict:
    """Agreement between judge results and human labels.

    Judge errors (passed is None) are left out of agreement and counted separately,
    like in Phase 5: a judge that gave no score neither agreed nor disagreed.
    """
    per_metric = defaultdict(lambda: [0, 0])  # metric -> [agreed, total]
    disagreements, judge_errors = [], []
    for r in judged:
        human = labels.get(r["id"])
        if human is None:
            continue
        if r["passed"] is None:
            judge_errors.append(r["id"])
            continue
        agreed = r["passed"] == human["label"]
        per_metric[r["metric"]][0] += agreed
        per_metric[r["metric"]][1] += 1
        if not agreed:
            disagreements.append({**r, "human": human["label"], "human_reason": human["reason"],
                                  "direction": TOO_STRICT if human["label"] else TOO_LENIENT})
    agreed = sum(a for a, _ in per_metric.values())
    total = sum(t for _, t in per_metric.values())
    return {"agreed": agreed, "total": total, "per_metric": dict(per_metric),
            "disagreements": disagreements, "judge_errors": judge_errors}


def planted_caught(judged: list[dict], items: dict[str, dict]) -> list[tuple[str, str, bool | None]]:
    """(id, what was planted, judge failed it?) for every planted answer in `judged`."""
    out = []
    for r in judged:
        origin = items[r["id"]]["origin"]
        if origin.startswith("planted"):
            out.append((r["id"], origin, None if r["passed"] is None else not r["passed"]))
    return out


def _pct(a, t):
    return f"{a}/{t} ({100 * a / t:.0f}%)" if t else "0/0"


def report(path: Path, labels: dict, items: dict) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    out = [f"## {path.name} (judges {data['judges']}, cost ${data['usage']['cost_usd']})"]
    for part in ("main", "holdout"):
        judged = [r for r in data["results"]
                  if (items[r["id"]]["group"] == "holdout") == (part == "holdout")]
        if not judged:
            continue
        c = compare(judged, labels)
        out += ["", f"### {part}: agreement {_pct(c['agreed'], c['total'])}"]
        out += [f"- {m}: {_pct(a, t)}" for m, (a, t) in sorted(c["per_metric"].items())]
        if c["judge_errors"]:
            out.append(f"- judge errors (not counted): {', '.join(c['judge_errors'])}")
        for d in c["disagreements"]:
            item = items[d["id"]]
            out += ["", f"**{d['id']}** ({item['source_id']}, {d['metric']}): {d['direction']}",
                    f"- you: {'pass' if d['human'] else 'fail'}: {d['human_reason']}",
                    f"- judge: {d['score']:.2f}: {d['reason']}"]
        for cid, origin, caught in planted_caught(judged, items):
            mark = {True: "caught", False: "MISSED", None: "judge error"}[caught]
            out.append(f"- planted {cid} ({origin}): {mark}")
    return "\n".join(out)


def main(paths: list[str]) -> None:
    labels = load_labels()
    items = {i["id"]: i for i in load_items("all")}
    print("\n\n".join(report(Path(p), labels, items) for p in paths))


if __name__ == "__main__":
    main(sys.argv[1:])
