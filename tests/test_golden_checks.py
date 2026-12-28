
GOLDEN_FILE = "evals/golden_v2.jsonl"

REQUIRED_KEYS = (
    "id",
    "question",
    "expected_answer",
    "expected_source",
    "category"
)

UNANSWERABLE = "unanswerable"

IDK = "I don't know"


def load_golden():
    """Load the golden dataset from the JSONL file."""
    import json

    rows = []

    with open(GOLDEN_FILE, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                rows.append(row)

    print(f"Loaded {len(rows)} rows from {GOLDEN_FILE}")
    return rows


def test_rows_have_required_keys():
    """Each row should have all required keys."""
    for row in load_golden():
        for key in REQUIRED_KEYS:
            assert key in row, f"{row.get('id')} is missing {key}"


def test_questions_not_empty():
    """Questions should not be empty."""
    for row in load_golden():
        assert row["question"], f"{row.get('id')} has an empty question"


def test_ids_are_unique():
    """All dataset IDs should be unique."""
    ids = [row["id"] for row in load_golden()]

    assert len(ids) == len(set(ids)), "IDs are not unique"


def test_unanswerable_rows():
    """Unanswerable rows should have the correct expected values."""
    for row in load_golden():
        if row["category"] == UNANSWERABLE:
            assert row["expected_answer"] == IDK, (
                f"{row['id']}: expected '{IDK}'"
            )

            assert row["expected_source"] == [], (
                f"{row['id']}: source list should be empty"
            )

def test_answerable_rows_have_sources():
    for row in load_golden():
        if row["category"] != UNANSWERABLE:
            assert row["expected_source"], (
                f"{row['id']}: expected at least one source file"
            )