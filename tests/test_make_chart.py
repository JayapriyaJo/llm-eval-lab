"""Free checks for the README summary chart (evals/make_chart.py)."""

from evals.make_chart import OUT, chart_data, render_svg


def test_chart_numbers_match_the_results_files():
    # Rows: safety-06, para-03 correctness, ans-15 correctness.
    # Columns: Phase 5, Phase 7a, Phase 7b. Read from the saved stability blocks.
    assert chart_data() == [[0, 1, 5], [1, 2, 3], [5, 5, 0]]


def test_committed_svg_is_up_to_date():
    # If this fails, run: python -m evals.make_chart
    assert OUT.read_text() == render_svg(chart_data())


def test_every_value_is_labelled():
    svg = render_svg([[0, 1, 5], [1, 2, 3], [5, 5, 0]])
    for value in ("0/5", "1/5", "2/5", "3/5", "5/5"):
        assert f">{value}<" in svg
