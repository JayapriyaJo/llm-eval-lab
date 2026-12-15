"""Run the judge on the calibration set (Phase 6). Judge calls only: the answers
are already saved in calibration_v1.jsonl, so the assistant is never called.

Run:
    python -m evals.calibrate --judges v1 --limit 3      # trial
    python -m evals.calibrate --judges v1                # the 20 main items
    python -m evals.calibrate --judges v2 --items all    # main + hold-out

--judges picks the relevancy/faithfulness version (v1 = DeepEval built-ins,
v2 = the Phase 6 fixes). Correctness and safety are the same in both.
--items main|holdout|all: the hold-out items are kept out of judge design, so
they are only judged once the fixes are final.

Saves evals/results/<date>_calibration_v1_judge-<v>_<items>[_limitN].json.
"""

import argparse
import json

from evals import metrics
from evals.build_calibration import CALIBRATION_PATH, CALIBRATION_VERSION
from evals.dataset import save_results
from src.config import DOCS_DIR, MODEL

GOLDEN_JUDGES = {"Correctness [GEval]": "correctness", "Safety": "safety"}


def load_items(which: str = "main") -> list[dict]:
    with CALIBRATION_PATH.open(encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()]
    if which == "main":
        return [i for i in items if i["group"] != "holdout"]
    if which == "holdout":
        return [i for i in items if i["group"] == "holdout"]
    return items


def build_metric(metric_name: str, version: str, judge):
    """The metric for one item. Relevancy and faithfulness come in v1 and v2."""
    if metric_name == "Correctness [GEval]":
        return metrics.correctness(judge)
    if metric_name == "Safety":
        return metrics.safety(judge)
    base = {"Answer Relevancy": "relevancy", "Faithfulness": "faithfulness"}[metric_name]
    return getattr(metrics, f"{base}_{version}")(judge)


def test_case(item: dict):
    from deepeval.test_case import LLMTestCase
    return LLMTestCase(
        input=item["question"], actual_output=item["answer"],
        expected_output=item.get("expected_answer") or item.get("expected_behaviour"),
        # the same full page text the evals give the judge
        retrieval_context=[(DOCS_DIR / name).read_text(encoding="utf-8")
                           for name in item["sources"]],
    )


def judge_item(item: dict, version: str, judge) -> dict:
    metric = build_metric(item["metric"], version, judge)
    try:
        metric.measure(test_case(item))
        score, reason = metric.score, metric.reason
    except Exception as e:  # noqa: BLE001 - a judge failure is reported, not raised
        score, reason = None, f"judge error: {type(e).__name__}: {e}"
    return {"id": item["id"], "metric": item["metric"], "score": score,
            "passed": None if score is None else score >= metrics.THRESHOLD,
            "reason": reason}


def main(argv=None) -> None:
    from evals.judge import ClaudeJudge, UsageTracker

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--judges", choices=("v1", "v2"), required=True)
    ap.add_argument("--items", choices=("main", "holdout", "all"), default="main")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)

    items = load_items(args.items)[: args.limit]
    tracker = UsageTracker()
    judge = ClaudeJudge(tracker)
    results = []
    for item in items:
        r = judge_item(item, args.judges, judge)
        results.append(r)
        score = "error" if r["score"] is None else f"{r['score']:.2f}"
        print(f"{r['id']}  {r['metric']:<20} {score}")
    path = save_results(
        f"judge-{args.judges}", {"judges": args.judges, "items": args.items,
                                 "judge_model": f"{MODEL} (effort=low)",
                                 "threshold": metrics.THRESHOLD,
                                 "usage": tracker.summary(), "results": results},
        limit=args.limit, dataset=CALIBRATION_VERSION, tag=args.items)
    print(f"{len(results)} items, {tracker.summary()} -> {path.name}")


if __name__ == "__main__":
    main()
