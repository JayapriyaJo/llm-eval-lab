# Evals

Evals run the assistant against questions with known answers and measure its quality.
Commands, results and findings are in the main [README](../README.md#evals).

## Files

| File | What it is |
|------|------------|
| `golden_v1.jsonl` | The answer key: 30 questions, one JSON object per line |
| `dataset.py` | Loads the dataset, selects rows by category, saves results |
| `retrieval_eval.py` | Free retrieval eval (hit@3 and hit@1) |
| `test_deepeval.py` | Paid evals: faithfulness, answer relevancy, correctness (GEval), refusal |
| `judge.py` | Claude Haiku 5.5 as DeepEval's judge, plus a token/cost counter |
| `conftest.py` | Pytest fixtures, one test per question, cost summary, saves results |
| `results/` | One JSON per run: `<date>_<dataset>_<eval>[_limitN][_partial].json` |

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

## Ideas for next phases

- Judge retry: retry once when the judge's JSON has no score (one `KeyError: 'score'` in the 2026-12-04 run).
- `golden_v2`: narrow ans-05's expected answer to what the question asks.
- Consistency: how much answers vary across repeated runs (the model has no `temperature`).
