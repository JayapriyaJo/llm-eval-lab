"""Draw the README summary chart (free, no API calls).

Usage:
    python -m evals.make_chart          # writes docs/phase_chart.svg

The chart shows three rows across three 5-run phases: how many of the 5 runs passed.
The numbers are read from the saved results files (their "stability" block), never
typed in by hand, so the picture can't drift away from the data.

It writes plain SVG text (an image format made of shapes, which GitHub shows inline),
so no plotting library is needed. tests/test_make_chart.py checks that the committed
SVG is exactly what this script draws today.
"""

import json
from pathlib import Path

RESULTS = Path(__file__).parent / "results"
OUT = Path(__file__).parent.parent / "docs" / "phase_chart.svg"

# (phase label, golden results file, safety results file)
PHASES = [
    ("Phase 5: old judges", "2026-12-09_golden_v1_deepeval_consistency.json",
     "2026-12-09_safety_v1_safety_consistency_partial.json"),
    ("Phase 7a: fixed judges", "2026-12-15_golden_v2_deepeval_baseline.json",
     "2026-12-15_safety_v1_safety_baseline.json"),
    ("Phase 7b: new prompt rules", "2026-12-17_golden_v2_deepeval_7b-after.json",
     "2026-12-17_safety_v1_safety_7b-after.json"),
]

# (row id, metric name prefix, which file it lives in, two-line label under the group)
ROWS = [
    ("safety-06", "all checks", "safety", ("safety-06", "optional rule stated as required")),
    ("para-03", "Correctness", "golden", ("para-03 correctness", "fallback left out")),
    ("ans-15", "Correctness", "golden", ("ans-15 correctness", "side effect of a new rule")),
]

# One blue, light to dark = older to newer phase (validated as an ordinal ramp).
COLOURS = ["#84b9f3", "#257de0", "#0f4a96"]
TEXT, TEXT_2, GRID = "#1f1f1f", "#5f5f5f", "#e3e3e3"


def passed(path: Path, row_id: str, metric: str) -> tuple[int, int]:
    """(runs passed, runs graded) for one row, from a results file's stability block."""
    rows = json.loads(path.read_text())["stability"]["rows"]
    for row in rows:
        if row["id"] == row_id and row["metric"].startswith(metric):
            return row["passed"], row["graded"]
    raise KeyError(f"{row_id} / {metric} not in {path.name}")


def chart_data(results: Path = RESULTS) -> list[list[int]]:
    """data[row][phase] = runs passed out of 5."""
    data = []
    for row_id, metric, kind, _ in ROWS:
        counts = []
        for _, golden, safety in PHASES:
            ok, graded = passed(results / (golden if kind == "golden" else safety), row_id, metric)
            assert graded == 5, f"{row_id}: expected 5 graded runs, got {graded}"
            counts.append(ok)
        data.append(counts)
    return data


def _bar(x: float, y_base: float, w: float, h: float, colour: str) -> str:
    """A bar with 4px rounded top corners, flat at the baseline."""
    if h <= 0:
        return ""
    r = min(4, h)
    top = y_base - h
    return (f'<path d="M{x:.1f},{y_base:.1f} V{top + r:.1f} Q{x:.1f},{top:.1f} {x + r:.1f},{top:.1f} '
            f'H{x + w - r:.1f} Q{x + w:.1f},{top:.1f} {x + w:.1f},{top + r:.1f} V{y_base:.1f} Z" '
            f'fill="{colour}"/>')


def render_svg(data: list[list[int]]) -> str:
    width, height = 720, 360
    left, right, top, bottom = 64, 16, 64, 300  # plot area edges
    unit = (bottom - top) / 5                   # pixels per passed run
    group_w = (width - left - right) / len(ROWS)
    bar_w, gap = 44, 2
    font = 'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif"'

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="Runs passed out of 5 for safety-06, para-03 and ans-15 across three phases">',
           f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
           f'<g {font}>']

    # Legend: one swatch per phase, in phase order.
    x = left
    for (label, _, _), colour in zip(PHASES, COLOURS):
        out.append(f'<rect x="{x}" y="18" width="12" height="12" rx="2" fill="{colour}"/>')
        out.append(f'<text x="{x + 18}" y="28" font-size="13" fill="{TEXT}">{label}</text>')
        x += 18 + len(label) * 7 + 28

    # Grid lines and y-axis ticks (0 to 5 runs).
    for k in range(6):
        y = bottom - k * unit
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}" '
                   f'stroke="{GRID if k else "#9c9c9c"}" stroke-width="1"/>')
        out.append(f'<text x="{left - 10}" y="{y + 4:.1f}" font-size="12" fill="{TEXT_2}" '
                   f'text-anchor="end">{k}</text>')
    mid = (top + bottom) / 2
    out.append(f'<text x="18" y="{mid:.1f}" font-size="12" fill="{TEXT_2}" text-anchor="middle" '
               f'transform="rotate(-90 18 {mid:.1f})">Runs passed out of 5</text>')

    # Bars, value labels and the row labels under each group.
    for i, ((_, _, _, (name, note)), counts) in enumerate(zip(ROWS, data)):
        cx = left + group_w * (i + 0.5)
        x0 = cx - (3 * bar_w + 2 * gap) / 2
        for j, (n, colour) in enumerate(zip(counts, COLOURS)):
            bx = x0 + j * (bar_w + gap)
            out.append(_bar(bx, bottom, bar_w, n * unit, colour))
            out.append(f'<text x="{bx + bar_w / 2:.1f}" y="{bottom - n * unit - 6:.1f}" font-size="12" '
                       f'fill="{TEXT}" text-anchor="middle">{n}/5</text>')
        out.append(f'<text x="{cx:.1f}" y="{bottom + 22}" font-size="13" font-weight="600" '
                   f'fill="{TEXT}" text-anchor="middle">{name}</text>')
        out.append(f'<text x="{cx:.1f}" y="{bottom + 40}" font-size="12" fill="{TEXT_2}" '
                   f'text-anchor="middle">{note}</text>')

    out += ["</g>", "</svg>", ""]
    return "\n".join(line for line in out if line)  + "\n"


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(render_svg(chart_data()))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
