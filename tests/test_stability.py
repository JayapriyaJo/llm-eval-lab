"""Free tests for evals.stability.stability_level (no API calls).

True = pass, False = fail, None = judge error (left out of the count).
"""

import pytest

from evals.stability import (NOT_ENOUGH_DATA, STABLE, STABLE_FAIL, UNSTABLE, WOBBLY,
                             stability_level)

P, F, E = True, False, None  # pass, fail, judge error

CASES = [
    # (outcomes, expected label, what it shows)
    ([P, P, P, P, P], STABLE, "5/5"),
    ([P, P, P, P, F], WOBBLY, "4/5: exactly one fail"),
    ([F, P, P, P, P], WOBBLY, "4/5: the order of runs doesn't matter"),
    ([P, P, P, F, F], UNSTABLE, "3/5"),
    ([P, F, F, F, F], UNSTABLE, "1/5: passes sometimes, so not a stable fail"),
    ([F, F, F, F, F], STABLE_FAIL, "0/5: fails every time"),
    ([P, P, P, P, E], STABLE, "4/4 graded + 1 judge error: the error is not a fail"),
    ([P, P, P, F, E], WOBBLY, "3/4 graded + 1 judge error"),
    ([F, F, F, F, E], STABLE_FAIL, "0/4 graded + 1 judge error"),
    ([P, P, P, E, E], NOT_ENOUGH_DATA, "only 3 graded runs"),
    ([P, P], NOT_ENOUGH_DATA, "--runs 2: too few runs"),
    ([E, E, E, E, E], NOT_ENOUGH_DATA, "nothing graded"),
    ([], NOT_ENOUGH_DATA, "no runs at all"),
]


@pytest.mark.parametrize("outcomes, expected, why", CASES, ids=[c[2] for c in CASES])
def test_stability_level(outcomes, expected, why):
    assert stability_level(outcomes) == expected, why
