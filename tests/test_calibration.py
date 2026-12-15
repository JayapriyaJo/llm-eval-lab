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


def test_labels_file_lists_every_item():
    lines = (SHEET_DIR / "labels.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "id,metric,label,reason"
    assert [line.split(",")[0] for line in lines[1:]] == [i["id"] for i in _saved_items()]
