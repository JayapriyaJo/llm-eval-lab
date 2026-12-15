"""Checks on the golden dataset itself. Free: no API calls.

If the answer key is wrong, every eval built on it is wrong, so test it too.
"""

from collections import Counter

from evals.dataset import CATEGORIES, REQUIRED_FIELDS, load_golden
from src.config import DOCS_DIR

ROWS = load_golden()


def test_has_30_rows_with_unique_ids():
    assert len(ROWS) == 30
    assert len({r["id"] for r in ROWS}) == len(ROWS)


def test_every_row_has_required_fields_and_valid_category():
    for row in ROWS:
        assert set(REQUIRED_FIELDS) <= row.keys(), row
        assert row["question"].strip() and row["expected_answer"].strip(), row["id"]
        assert row["category"] in CATEGORIES, row["id"]
        assert isinstance(row["expected_source"], list), row["id"]


def test_expected_sources_exist_and_match_category():
    for row in ROWS:
        for name in row["expected_source"]:
            assert (DOCS_DIR / name).is_file(), f"{row['id']}: no such page {name}"
        n = len(row["expected_source"])
        if row["category"] == "unanswerable":
            assert n == 0 and row["expected_answer"] == "I don't know", row["id"]
        elif row["category"] == "multi-page":
            assert n == 2, row["id"]
        else:
            assert n == 1, row["id"]


def test_category_mix():
    counts = Counter(r["category"] for r in ROWS)
    assert counts == {"answerable": 18, "unanswerable": 6, "paraphrase": 3, "multi-page": 3}


def test_golden_v2_changes_only_ans05():
    # golden_v1 is kept for history; v2 narrows ans-05 to what the question asks.
    from src.config import PROJECT_ROOT
    v1 = {r["id"]: r for r in load_golden(PROJECT_ROOT / "evals" / "golden_v1.jsonl")}
    v2 = {r["id"]: r for r in load_golden(PROJECT_ROOT / "evals" / "golden_v2.jsonl")}
    assert v1.keys() == v2.keys()
    changed = [i for i in v1 if v1[i] != v2[i]]
    assert changed == ["ans-05"]
    assert v2["ans-05"]["expected_answer"] == "After 72 hours."
