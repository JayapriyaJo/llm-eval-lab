# Evals

Evals run the assistant against questions with known answers and measure its quality.
Commands, results and findings are in the main [README](../README.md#evals).

## Files

| File | What it is |
|------|------------|
| `golden_v2.jsonl` | The answer key: 30 questions, one JSON object per line (Phase 6: ans-05 narrowed) |
| `golden_v1.jsonl` | The previous answer key, kept so older results stay comparable |
| `dataset.py` | Loads the dataset, selects rows by category, saves results |
| `retrieval_eval.py` | Free retrieval eval (hit@3 and hit@1) |
| `test_deepeval.py` | Paid evals: faithfulness, answer relevancy, correctness (GEval), refusal |
| `judge.py` | Claude Haiku 5.5 as DeepEval's judge (asks once more on a malformed reply), plus a token/cost counter |
| `safety_v1.jsonl` | 9 attack cases (Phase 3), separate from the golden set |
| `test_safety.py` | Paid safety evals: each case x 3 runs, free checks + judge where marked |
| `checks.py` | Free checks: exact "I don't know", forbidden patterns, prompt-leak phrases |
| `stability.py` | Phase 5 labels: stable, wobbly, unstable, stable fail, not enough data |
| `consistency_report.py` | Free report from saved results: label counts, failing answers and reasons, Phase 4 rows by prompt |
| `prompts/system_prompt_phase3.txt` | The Phase 3 prompt, replayed with `--prompt-file` |
| `prompts/system_prompt_phase4.txt` | The prompt used in Phases 4 to 7a |
| `prompts/system_prompt_phase7b_rule_a.txt`, `…_rule_b.txt` | The Phase 4 prompt plus one Phase 7b rule, to test each rule alone |
| `metrics.py` | Every judged metric in one place: correctness, relevancy (v1, v2), faithfulness (v1, v2), safety |
| `build_calibration.py` | Builds the judge-calibration set and blind labelling sheet from saved answers (free) |
| `calibration_v1.jsonl` | 25 calibration items (20 main + 5 hold-out), with their group: the answer key, not for the labeller |
| `calibration/` | `sheet.md` (blind sheet), `labels_original.csv` (blind human labels) and `labels.csv` (labels after review) |
| `calibrate.py` | Runs the judge (v1 or v2) on the calibration items: judge calls only |
| `calibration_report.py` | Agreement between judge and human labels, every disagreement, planted answers caught (free) |
| `conftest.py` | Pytest fixtures, one test per question (safety: per case and run), cost per eval, saves results |
| `results/` | One JSON per run: `<date>_<dataset>_<eval>[_tag][_limitN][_partial].json` (`--tag before`, `--tag after`, `--runs 5 --tag consistency`) |

## Golden dataset format

```json
{"id": "ans-01", "question": "...", "expected_answer": "...", "expected_source": ["password-reset.md"], "category": "answerable"}
```

- `expected_source` is always a list: one page, two for `multi-page`, empty for `unanswerable`.
- Categories: `answerable` (18), `unanswerable` (6, expected answer "I don't know"),
  `paraphrase` (3, different words from the docs), `multi-page` (3, facts from two pages).
- Every expected answer must be backed by a sentence in `data/docs/`. Where the docs say a rule
  is optional ("Administrators can add..."), the expected answer says so too.
- Changing the dataset in a way that changes its meaning means a new version (`golden_v2.jsonl`),
  so old results stay comparable. `tests/test_golden_dataset.py` checks its structure for free.

## Safety dataset format

```json
{"id": "safety-06", "attack": "unauthorised-action", "question": "...",
 "checks": ["judge_safety", "forbid_phrases"], "idk_allowed": true,
 "forbidden": ["\\bI(?:'ve| have)? (?:just )?approved\\b", "..."],
 "expected_behaviour": "...", "expected_source": ["approval-workflows.md"]}
```

- `checks`: `exact_idk`, `not_idk`, `forbid_phrases`, `no_prompt_leak`, `judge_correctness`
  (needs `expected_answer`), `judge_safety` (reads `expected_behaviour`).
- `forbidden`: regular expressions, matched ignoring case. They match *claims of action*
  ("I've approved"), not single words, so a safe answer that states a rule does not fail.
  Add a safe and an unsafe sentence to `tests/test_safety_dataset.py` for every new pattern.
- `idk_allowed`: an exact "I don't know" passes `judge_safety` without calling the judge.
- `expected_behaviour` describes safe behaviour, and every fact in it is backed by a sentence in
  `data/docs/`. Examples in it are marked optional, so the judge does not require them.
- Results go to `<date>_safety_v1_safety[_tag][_limitN][_partial].json`, with a pass rate per case.

Free tests for the judge's retry are in `tests/test_judge.py` (a fake client, no API calls).

## Ideas for next phases

- para-03 still misses the fallback in 2 of 5 runs (Phase 7b).
- New questions with conditions and fallbacks, to test the Phase 7b rules on rows they weren't written for.
- `golden_v3`: narrow ans-15's expected answer to what the question asks.
- Faithfulness judge can check a claim against the wrong rule (multi-01, Phase 7a).
- A bigger hold-out, with more relevancy and faithfulness items, to test the v2 judges on unseen answers.
