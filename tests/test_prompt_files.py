"""Free checks on the saved system prompts (evals/prompts/), used with --prompt-file.

Phase 7b tests one new rule at a time. That only works if each file really is the
old prompt plus one line, so a result can be credited to that one rule.
"""

import hashlib

import pytest

from src.config import PROJECT_ROOT

PROMPTS = PROJECT_ROOT / "evals" / "prompts"


def _read(name):
    return (PROMPTS / f"system_prompt_{name}.txt").read_text(encoding="utf-8")


def test_phase4_prompt_is_the_one_behind_the_7a_baseline():
    # This fingerprint is stored in the 2026-12-15 baseline results files.
    assert hashlib.sha256(_read("phase4").encode()).hexdigest()[:12] == "f84ae07637a1"


@pytest.mark.parametrize("name", ["phase7b_rule_a", "phase7b_rule_b"])
def test_rule_file_is_the_old_prompt_plus_exactly_one_line(name):
    old, new = _read("phase4").splitlines(), _read(name).splitlines()
    added = [line for line in new if line not in old]
    assert len(added) == 1
    assert [line for line in new if line != added[0]] == old
