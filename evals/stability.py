"""Stability labels for repeated runs (Phase 5: consistency).

The model has no temperature setting, so the same question can get a different
answer, and a different grade, each time. We ask each question several times
and turn the list of results into one label.
"""

NOT_ENOUGH_DATA = "not enough data"
STABLE = "stable"
WOBBLY = "wobbly"
STABLE_FAIL = "stable fail"
UNSTABLE = "unstable"

MIN_GRADED = 4  # fewer graded runs than this: too little evidence for any label


def stability_level(outcomes: list[bool | None]) -> str:
    """Turn the results of one question + metric over several runs into a label.

    `outcomes` has one entry per run:
      True  = the run passed
      False = the run failed
      None  = judge error: the judge gave no score, even after its retry.
              That says nothing about the assistant, so it is left out of the
              count (not a pass, not a fail). Judge errors are reported
              separately by the caller.

    Only the graded runs (True or False) count. The rules, checked in this order:

      fewer than MIN_GRADED (4) graded runs  -> NOT_ENOUGH_DATA
      every graded run passed                -> STABLE       (5/5, or 4/4 + 1 judge error)
      no graded run passed                   -> STABLE_FAIL  (0/5, 0/4): fails every time
      exactly one graded run failed          -> WOBBLY       (4/5, 3/4)
      anything else                          -> UNSTABLE     (3/5, 2/5, 1/5, 2/4, 1/4)

    Examples:
      [True, True, True, True, True]    -> STABLE
      [True, True, True, True, False]   -> WOBBLY
      [True, True, True, False, False]  -> UNSTABLE
      [False] * 5                       -> STABLE_FAIL
      [True, True, True, True, None]    -> STABLE        (4/4 graded)
      [True, True, True, None, None]    -> NOT_ENOUGH_DATA (only 3 graded)
    """
    graded = [o for o in outcomes if o is not None]  # drop judge errors
    fails = graded.count(False)

    if len(graded) < MIN_GRADED:
        return NOT_ENOUGH_DATA
    if fails == 0:
        return STABLE
    if fails == len(graded):  # not a single pass
        return STABLE_FAIL
    if fails == 1:
        return WOBBLY
    return UNSTABLE
