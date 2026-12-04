# LLM Eval Lab

A portfolio project about **testing AI systems**, not just using them.

Phase 1 built the system under test: a small RAG (retrieval-augmented generation)
assistant that answers questions about **LedgerLeaf ERP**, a fictional business app.
Phase 2 adds a golden dataset and the first evals: how well it retrieves, stays
grounded in the docs, answers the question, and refuses when the docs have no answer.

## How it works

```
question ──► TF-IDF retriever ──► top 3 help pages ──► Claude (Haiku 5.5) ──► answer + sources
             (scikit-learn)       from data/docs/      "answer only from context,
                                                         else say I don't know"
```

| Path | Purpose |
|------|---------|
| `data/docs/` | 10 fictional help pages (the knowledge base and ground truth for evals) |
| `src/retriever.py` | Loads pages; ranks them against the question with TF-IDF and cosine similarity |
| `src/rag.py` | Builds the prompt from retrieved pages and calls the Claude API |
| `src/ask.py` | Command-line entry point |
| `src/config.py` | Model name, top-k, paths; loads `.env` |
| `tests/` | Smoke tests and golden-dataset checks (no API calls) |
| `evals/golden_v1.jsonl` | 30 questions with expected answers and source pages (the answer key) |
| `evals/retrieval_eval.py` | Free retrieval eval: is the right page in the top 3? |
| `evals/test_deepeval.py` | Paid evals: faithfulness, answer relevancy (Claude as judge), refusals |
| `evals/results/` | Saved results, one JSON file per run (date + dataset version) |

Model: `claude-haiku-5-5`. It does not accept a `temperature` setting, so answers may vary
slightly between runs; measuring that is one of the planned evals.

## Setup

Requires [uv](https://docs.astral.sh/uv/) (or any Python 3.12).

```bash
uv python install 3.12
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt

cp .env.example .env    # then put your Anthropic API key in .env
```

`.env` is git-ignored. The key is read from the environment by the Anthropic SDK and is never printed or logged.

## Run

```bash
python -m src.ask "How do I reset my password?"
```

Prints the answer, followed by the source pages and their retrieval scores.

## Test

```bash
pytest -q
```

Smoke tests check document loading, retrieval ranking, prompt construction, and the golden
dataset itself. They need no API key and cost nothing: the paid evals are marked `eval`
and skipped by default.

## Evals

```bash
python -m evals.retrieval_eval        # free: retrieval hit rate, no API calls
pytest -m eval --limit 2 -v           # paid trial: first 2 questions of each group (~$0.003)
pytest -m eval -v                     # paid full run: all 30 questions (~$0.04)
pytest -m eval -v -k "correctness and ans-07"   # one metric on one question
```

Each paid run prints its real token use and cost, and saves a JSON file to `evals/results/`
(trial runs get a `_limitN` suffix, and runs narrowed with `-k` get `_partial`, so neither is
mistaken for a full run). The judge is the same cheap model, `claude-haiku-5-5`,
at low effort, and the pass threshold is 0.7.

| Eval | What it checks | Questions |
|------|----------------|-----------|
| Retrieval hit@3 / hit@1 | Expected page is in the top 3 / ranked first | answerable, paraphrase (+ multi-page: both pages in top 3) |
| Faithfulness | Every claim in the answer is supported by the retrieved pages (no hallucination) | answerable, paraphrase, multi-page |
| Answer relevancy | The answer addresses the question | answerable, paraphrase, multi-page |
| Correctness | The answer matches the answer key: every key fact present, nothing contradicted, conditions kept | answerable, paraphrase, multi-page |
| Refusal | Answer is exactly "I don't know" | unanswerable |

## Results

Golden dataset `golden_v1`. Retrieval from 2026-12-03 (`evals/results/2026-12-03_golden_v1_retrieval.json`;
retrieval is deterministic, so it does not change between runs). Paid evals from the full run on
2026-12-04 (`evals/results/2026-12-04_golden_v1_deepeval.json`).

| Eval | Result |
|------|--------|
| Retrieval hit@3 (answerable + paraphrase) | 21/21 (100%) |
| Retrieval hit@1 | answerable 15/18 (83%), paraphrase 2/3 (67%) |
| Retrieval, multi-page (both pages in top 3) | 3/3 (100%) |
| Faithfulness | 24/24 passed, mean score 1.00 |
| Answer relevancy | 23/24 passed, mean score 0.97 |
| Correctness | 20/23 graded passed, mean score 0.88, + 1 judge error (multi-02; re-run scored 0.40, fail) |
| Refusal ("I don't know") | 6/6 passed |
| Cost of the full paid run | 222 API calls, 174k input + 46k output tokens = **$0.041** |

### How correctness is graded

Faithfulness compares the answer with the retrieved pages, and relevancy compares it with the
question. Neither compares it with the expected answer, so an answer could be true and on-topic
but incomplete and still pass. Correctness closes that gap. It uses DeepEval's `GEval` ("grade it
against my own checklist"): the judge sees the question, the answer and the expected answer, and
follows fixed steps. It lists the key facts and conditions in the expected answer, checks that each
is present, checks for contradictions, and counts a dropped condition ("only if an administrator
added the rule" becoming "always") as a contradiction. Extra correct details are not punished. A
rubric maps the result to 0-10: a missing key fact lands at 4-6, below the 0.7 pass line.

Before the full run, the metric was tested by editing the answer key on purpose: with ans-01's key
changed to "60 minutes" and ans-02's to "Net 80: due 50 days", the judge failed both correct answers
(0.30, 0.10) and named the exact number that disagreed. The edits were then reverted.

### What the numbers show

- **Correctness catches what the other metrics miss.** Every correctness failure below passed
  faithfulness and relevancy. Failures, sorted by cause:
  - **Assistant, para-03 (0.40):** "My manager is on holiday. Who signs off my requests?" The answer
    covered the delegate, then said "the documents don't say who would sign off". The retrieved
    `approval-workflows.md` says that after 5 business days the request is escalated to the next
    approver. The model had the fact but did not connect "on holiday" with "does nothing for 5 days".
  - **Assistant, multi-02 (0.40, re-run):** for an 8,000 EUR purchase order it said an Administrator
    "must also approve it because it is over 5,000 EUR", dropping "if your administrator has added
    the common rule". This is the dropped-condition case the metric was built for.
  - **Assistant (mild), ans-08 (0.50):** "within 60 days" is right, but it left out that older
    expenses need an Administrator override, the exception to the rule being asked about.
  - **Answer key, ans-05 (0.50):** "When do invitation links expire?" "After 72 hours" is a complete
    answer. The key also includes "an administrator can resend it", a helpful extra that the question
    does not ask for, so the judge treats it as a missing key fact.
- **Condition questions are unstable, and two metrics pull against each other there.** multi-01
  (Finance approval only if an administrator added the rule) changed between runs: in one trial the
  assistant stated the rule as always true; in the full run it hedged ("may also be required...
  a common rule that Administrators can set up"). That passed correctness at exactly 0.70, but the
  relevancy judge called the condition sentences off-topic (0.60, the run's only relevancy failure,
  a judge problem). Keeping a condition helps one metric and hurts the other.
- **The judge is occasionally malformed.** In 1 of 24 correctness calls (multi-02) the judge returned
  JSON without a `score`, so DeepEval raised `KeyError: 'score'` and there is no grade. Re-running that
  one test (`evals/results/2026-12-04_golden_v1_deepeval_partial.json`) graded it normally.
- **Retrieval is good enough here, but brittle.** The right page always made the top 3, but with
  only 10 pages the top 3 is 30% of everything. Ranked first, it missed 4 times, always because of
  a shared word: "mileage reimbursement *rate*" ranked the invoice page (tax *rate*) first, and
  "which browsers *does* LedgerLeaf support?" ranked the approval page first because it says an
  approver "*does* nothing for 5 business days" ("does" is not in scikit-learn's stop-word list).
  A bigger doc set would expose this more.

### Next steps

- **Retry malformed judge replies:** have `ClaudeJudge` retry once when its JSON has no score, so a
  formatting slip does not leave a row ungraded.
- **`golden_v2`:** narrow ans-05's expected answer to what the question asks ("After 72 hours"),
  as a new dataset version so `golden_v1` results stay comparable.
- **Consistency:** run the same questions several times and measure how much answers and scores
  vary (the model has no `temperature`; multi-01 already shows the effect).
