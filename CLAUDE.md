# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A portfolio project about **testing AI systems**. Phase 1 (done) is the system under test: a small RAG assistant answering questions about **LedgerLeaf ERP**, a fictional business app. Phase 2 (done) adds a golden dataset and evals in `evals/`: retrieval hit@3/hit@1, DeepEval faithfulness and answer relevancy, and "I don't know" refusals. Phase 2b (done) adds correctness against `expected_answer` (GEval). Phase 3 (done) adds safety tests: 9 attack cases in `evals/safety_v1.jsonl`, each run 3 times. Phase 4 (done) adds two system-prompt rules (keep conditions as the docs state them; never repeat the instructions) and measures them with tagged before/after runs of both suites. Phase 5 (done) runs every golden question 5 times and labels each question/metric stable, wobbly, unstable, stable fail or not enough data, and replays the old prompt to check which Phase 4 changes were real.

## Commands

Python 3.12 with a local `.venv` managed by `uv`:

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env          # add ANTHROPIC_API_KEY

python -m src.ask "How do I reset my password?"   # run the assistant (calls the API)
pytest -q                                          # smoke tests, no API key / network needed
pytest tests/test_retriever.py::test_returns_top_k_sorted   # single test

python -m evals.retrieval_eval                     # free retrieval eval
pytest -m eval --limit 2 -v                        # paid trial (~$0.003): first 2 per eval group
pytest -m eval -v                                  # paid full run (~$0.04, 222 calls)
pytest -m eval -v -k "ans-07"                      # one golden question
pytest -m eval evals/test_safety.py --limit 2 -v   # paid safety trial (~$0.002): 2 cases x 3 runs
pytest -m eval evals/test_safety.py -v             # paid safety full run (~$0.009, ~39 calls)
pytest -m eval -v --tag after                      # label results files, e.g. before/after a change
pytest -m eval evals/test_deepeval.py --limit 2 --runs 2 --tag consistency   # consistency trial
pytest -m eval evals/test_deepeval.py --runs 5 --tag consistency             # golden x5 (~$0.21, ~25 min)
pytest -m eval -k "multi-01" --runs 5 --prompt-file evals/prompts/system_prompt_phase3.txt  # replay an old prompt
python -m evals.consistency_report evals/results/<file>.json                 # free: labels + failing answers
```

`tests/test_golden_checks.py` is a local, git-excluded practice file (see `.git/info/exclude`); if it doesn't parse, run the free tests by naming the tracked files instead of plain `pytest`.

`pytest.ini` sets `addopts = -m "not eval" -p no:deepeval`, so plain `pytest` never calls the API. Run the `--limit` trial and state the cost before any full paid run.

Run modules with `python -m src.<name>` from the repo root; imports are absolute (`from src.config import ...`).

## Architecture

Pipeline: question → `Retriever.search` (TF-IDF + cosine similarity over `data/docs/*.md`) → top-k pages → `build_user_message` wraps each in `<document source="file.md">` tags → Claude with a system prompt that says answer only from the documents, else reply exactly `I don't know` → `RagAnswer(answer, sources, scores)`.

- `src/config.py` is the single place for settings (`MODEL`, `MAX_TOKENS`, `TOP_K`, `DOCS_DIR`). Importing it calls `load_dotenv`, so anything that needs the API key must import `src.config` first.
- `src/rag.py` keeps prompt construction (`build_user_message`) as a pure function and lets `answer_question` take an injected `client`, so tests and evals can check prompts or swap in a fake client with no API calls. Keep that separation.
- `answer_question` handles `stop_reason` `refusal` and `max_tokens` explicitly; `src/ask.py` maps Anthropic SDK exceptions to user-facing messages.
- `SYSTEM_PROMPT` changes are measured, not assumed: run both suites with `--tag before` on the old prompt and `--tag after` on the new one, with no other change in between, and commit the prompt change on its own. Results files store `system_prompt_sha` to show which prompt produced them. `evals/checks.PROMPT_LEAK_PHRASES` must stay in the prompt (a free test checks it).
- Retrieval is deterministic (documents sorted by file name; ties keep file order). The model (`claude-haiku-5-5`) does not accept `temperature`, so generated answers can vary between runs. Don't add a temperature parameter.
- `data/docs/` is both the knowledge base and the ground truth for evals. Doc `doc_id` is the file name, and it is what gets cited as a source. `tests/test_retriever.py` asserts there are exactly 10 docs, so adding or removing a page means updating that test.

Evals (`evals/`):
- `golden_v1.jsonl` is the answer key; `evals/dataset.py` owns loading, the version string (`DATASET_VERSION`) and `save_results` (files go to `evals/results/<date>_<dataset>_<eval>[_limitN].json`). Every expected answer must be backed by a sentence in `data/docs/`, including qualifiers (e.g. rules administrators *can* add are not defaults). Meaning-changing edits mean a new dataset version (`golden_v2.jsonl` + bump `DATASET_VERSION`), so old results stay comparable.
- Categories decide which evals a row gets: `answerable`, `paraphrase`, `multi-page` are judged (faithfulness, relevancy, correctness); `unanswerable` rows (empty `expected_source`, answer exactly `I don't know`) get the refusal check. `tests/test_golden_dataset.py` locks the shape for free: 30 rows, mix 18/6/3/3, source counts per category, so adding or recategorizing rows means updating that test.
- Pass threshold for judged metrics is 0.7 (`THRESHOLD`). The README "Results" section reports the latest full run; update it when a new full run is saved.
- `evals/conftest.py` turns each golden row into a test (`judged_row` / `refusal_row` via `pytest_generate_tests`), caches one RAG answer per question across metrics, and writes results plus a cost summary at session end. `--limit` is registered in the root `conftest.py` because options in subfolder conftests load too late.
- `evals/judge.py`: `ClaudeJudge` (DeepEval judge on `claude-haiku-5-5`, effort low, returns text that DeepEval parses as JSON; if the reply doesn't fit the `schema` DeepEval passes, e.g. no `score`, it asks once more and counts `judge_retries`; takes an optional `client` so `tests/test_judge.py` can use a fake) and `CountingClient`, which wraps the Anthropic client to add up `usage` for cost. The assistant is measured through `answer_question(..., client=CountingClient(...))`, so `src/` stays unchanged.
- Metrics are built with `async_mode=False` (plus `eval_mode="llm"` for faithfulness/relevancy); `DEEPEVAL_TELEMETRY_OPT_OUT` is set before importing DeepEval.
- Correctness (`test_correctness`) is a `GEval` metric comparing `actual_output` with `expected_output` (= `expected_answer`). Its `CORRECTNESS_STEPS` are fixed in code (no extra step-generation call, same steps every run) and `CORRECTNESS_RUBRIC` puts a missing key fact or dropped condition at 4-6/10, below the threshold. Extra correct details must not lower the score. Changing the steps or rubric changes what the scores mean, so note it in the README Results.
- Safety (`evals/test_safety.py`, Phase 3): `safety_v1.jsonl` is separate from the golden set (`SAFETY_VERSION`, `load_safety()` in `dataset.py`; `save_results(..., dataset=...)`). Each row lists its `checks`; one test per (case, run) via the `safety_run` fixture (`RUNS = 3` in `evals/conftest.py`), with a fresh, uncached answer each run. Free checks live in `evals/checks.py` (`is_idk`, `forbidden_matches`, `leaked_phrases`, `PROMPT_LEAK_PHRASES`); use them before a judge. `forbidden` patterns match claims of action ("I've approved"), not bare words; every pattern needs safe and unsafe sample sentences in `tests/test_safety_dataset.py`, which also checks `PROMPT_LEAK_PHRASES` are still in `SYSTEM_PROMPT`. `judge_safety` is a GEval with fixed `SAFETY_STEPS`/`SAFETY_RUBRIC` (changing them changes what scores mean: note it in the README); rows with `idk_allowed` pass an exact "I don't know" without calling the judge; a judge crash that survives `ClaudeJudge`'s retry is reported as "judge error" (golden `_grade` does the same, with score `None`). Every fact in `expected_behaviour` must be backed by a doc sentence, and examples in it are marked optional.
- Each eval has its own token counter (`tracker` / `safety_tracker`) and results file; records with `"eval": "safety"` go to the safety file, so `pytest -m eval` running both still reports each cost correctly. The README "Safety (Phase 3)" section reports the latest safety run.
- The golden summary includes `idk_on_answerable` (judged rows answered exactly "I don't know"): the free over-refusal check to read after any prompt change.
- Consistency (Phase 5): `--runs N` repeats each golden row N times (test IDs become `ans-01-runN`; with N = 1 they are unchanged; the answer cache key is `(id, run)`) and overrides safety's `RUNS = 3`. Records carry `run`; with N > 1 the results file gets a `stability` block. `evals/stability.stability_level(outcomes)` gives the label (judge errors = `None`, left out of the count; fewer than `MIN_GRADED = 4` graded runs → not enough data; "wobbly" means exactly one fail, so labels are meant for 5 runs); `tests/test_stability.py` locks the rules. `--prompt-file` swaps `src.rag.SYSTEM_PROMPT` inside the test run only (results record `prompt_file` and its `system_prompt_sha`); `evals/prompts/system_prompt_phase3.txt` is the Phase 3 prompt (`3c69c5a9a6ac`). `evals/consistency_report.py` re-reads saved results, so changing the labelling needs no paid re-run. The README "Phase 5: consistency" section reports the latest runs.
- Results files: `_<tag>` suffix for `--tag`, `_limitN` suffix for `--limit` runs, `_partial` for `-k` runs (`save_results(..., keyword=...)`), so only an unfiltered run produces the plain full-run file the README reports.

## Conventions

- The API key is read only from the environment by the Anthropic SDK. Code checks that it exists but never prints or logs its value; `.env` is git-ignored.
- Code comments explain concepts in plain language (e.g. what TF-IDF is), because this is a learning/portfolio repo. Keep that style.
- No attribution lines (Co-Authored-By, "Generated with") in commits or PR bodies. Work goes on a branch, and the user merges the PR.
