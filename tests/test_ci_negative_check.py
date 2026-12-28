"""THROWAWAY - DO NOT MERGE. Fails on purpose, to show that a failing test turns the CI check red."""


def test_fails_on_purpose():
    assert 1 + 1 == 3, "deliberate failure: proves CI goes red when a test fails"
