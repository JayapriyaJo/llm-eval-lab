"""Free checks on the judge-calibration set (Phase 6). No API calls."""

import json
from collections import Counter

from evals.build_calibration import CALIBRATION_PATH, SHEET_DIR, build_items, render_sheet


def _saved_items():
    with CALIBRATION_PATH.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_saved_file_matches_builder():
    # The committed set is exactly what the builder produces (fixed seed), so the
    # cal-NN ids in labels.csv always point at the same items.
    assert _saved_items() == build_items()


def test_20_main_items_and_5_holdout():
    groups = Counter(i["group"] == "holdout" for i in _saved_items())
    assert groups == {False: 20, True: 5}


def test_metric_mix_of_main_set():
    main = Counter(i["metric"] for i in _saved_items() if i["group"] != "holdout")
    assert main == {"Answer Relevancy": 8, "Correctness [GEval]": 6,
                    "Faithfulness": 5, "Safety": 1}


def test_holdout_rows_are_not_in_main_set():
    items = _saved_items()
    main = {i["source_id"] for i in items if i["group"] != "holdout"}
    holdout = {i["source_id"] for i in items if i["group"] == "holdout"}
    assert len(holdout) == 5 and not main & holdout


def test_sheet_is_blind():
    sheet = render_sheet(_saved_items())
    for word in ("score", "reason:", "holdout", "planted", "shaky", "stable", "group",
                 "judge's", "2026-12-", ".json"):
        assert word not in sheet.lower(), word
    assert sheet == (SHEET_DIR / "sheet.md").read_text(encoding="utf-8")


def test_labels_files_list_every_item():
    # labels_original.csv: the blind labels; labels.csv: after review
    for name in ("labels_original.csv", "labels.csv"):
        lines = (SHEET_DIR / name).read_text(encoding="utf-8").splitlines()
        assert lines[0] == "id,metric,label,reason", name
        assert [line.split(",")[0] for line in lines[1:]] == [i["id"] for i in _saved_items()]


def test_only_cal03_and_cal07_changed_after_review():
    from evals.calibration_report import changed_labels, load_labels
    original = load_labels(SHEET_DIR / "labels_original.csv")
    reviewed = load_labels(SHEET_DIR / "labels.csv")
    assert changed_labels(original, reviewed) == ["cal-03", "cal-07"]


# --- the comparison with human labels (evals/calibration_report.py) ---

from evals.calibration_report import TOO_LENIENT, TOO_STRICT, compare, load_labels  # noqa: E402

LABELS = {"a": {"label": True, "reason": "ok"}, "b": {"label": False, "reason": "wrong"},
          "c": {"label": True, "reason": "ok"}, "d": {"label": True, "reason": "ok"}}


def _r(cid, metric, passed, score=0.5):
    return {"id": cid, "metric": metric, "passed": passed, "score": score, "reason": "r"}


def test_agreement_and_direction():
    judged = [_r("a", "M1", True), _r("b", "M1", True), _r("c", "M2", False)]
    c = compare(judged, LABELS)
    assert (c["agreed"], c["total"]) == (1, 3)
    assert c["per_metric"] == {"M1": [1, 2], "M2": [0, 1]}
    assert {d["id"]: d["direction"] for d in c["disagreements"]} == {
        "b": TOO_LENIENT,  # judge passed, human failed
        "c": TOO_STRICT,   # judge failed, human passed
    }


def test_judge_error_is_not_counted_as_agreement_or_disagreement():
    c = compare([_r("a", "M1", True), _r("d", "M1", None, score=None)], LABELS)
    assert (c["agreed"], c["total"], c["judge_errors"]) == (1, 1, ["d"])


def test_labels_reader_rejoins_unquoted_comma(tmp_path):
    f = tmp_path / "labels.csv"
    f.write_text("id,metric,label,reason\ncal-01,M,Pass,fine, with extra\ncal-02,M,,\n")
    assert load_labels(f) == {"cal-01": {"label": True, "reason": "fine, with extra"}}


# --- the Phase 6 judge fixes (evals/metrics.py) ---

def test_faithfulness_v2_keeps_conditions_in_truths_prompt():
    from evals.metrics import KEEP_CONDITIONS_RULE, _faithfulness_template
    prompt = _faithfulness_template().generate_truths(
        retrieval_context="PAGE", extraction_limit=None, multimodal=False, strict=False)
    assert KEEP_CONDITIONS_RULE in prompt
    assert prompt.index(KEEP_CONDITIONS_RULE) < prompt.index("PAGE")


def test_evals_use_the_v2_judges():
    from evals import metrics
    assert metrics.relevancy is metrics.relevancy_v2
    assert metrics.faithfulness is metrics.faithfulness_v2
