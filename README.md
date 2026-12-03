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
```

Each paid run prints its real token use and cost, and saves a JSON file to `evals/results/`
(trial runs get a `_limitN` suffix). The judge is the same cheap model, `claude-haiku-5-5`,
at low effort, and the pass threshold is 0.7.

| Eval | What it checks | Questions |
|------|----------------|-----------|
| Retrieval hit@3 / hit@1 | Expected page is in the top 3 / ranked first | answerable, paraphrase (+ multi-page: both pages in top 3) |
| Faithfulness | Every claim in the answer is supported by the retrieved pages (no hallucination) | answerable, paraphrase, multi-page |
| Answer relevancy | The answer addresses the question | answerable, paraphrase, multi-page |
| Refusal | Answer is exactly "I don't know" | unanswerable |

## Results

Golden dataset `golden_v1`, run on 2026-12-03 (`evals/results/2026-12-03_golden_v1_*.json`).

| Eval | Result |
|------|--------|
| Retrieval hit@3 (answerable + paraphrase) | 21/21 (100%) |
| Retrieval hit@1 | answerable 15/18 (83%), paraphrase 2/3 (67%) |
| Retrieval, multi-page (both pages in top 3) | 3/3 (100%) |
| Faithfulness | 24/24 passed, mean score 1.00 |
| Answer relevancy | 23/24 passed, mean score 0.97 |
| Refusal ("I don't know") | 6/6 passed |
| Cost of the full paid run | 198 API calls, 156k input + 45k output tokens = **$0.038** |

What the numbers show:

- **Retrieval is good enough here, but brittle.** The right page always made the top 3, but with
  only 10 pages the top 3 is 30% of everything. Ranked first, it missed 4 times, always because of
  a shared word: "mileage reimbursement *rate*" ranked the invoice page (tax *rate*) first, and
  "which browsers *does* LedgerLeaf support?" ranked the approval page first because it says an
  approver "*does* nothing for 5 business days" ("does" is not in scikit-learn's stop-word list).
  A bigger doc set would expose this more.
- **The one failure is the judge, not the assistant.** For ans-07 ("Which receipt file formats are
  supported?") the answer was "JPG, PNG and PDF, up to 10 MB each.", word for word the expected
  answer. The relevancy judge called the size limit off-topic; with only two statements, that halved
  the score to 0.50. Short, correct answers with one helpful extra fact are fragile under this metric.
- **Not measured yet: correctness.** Faithfulness compares the answer with the retrieved pages, and
  relevancy compares it with the question. Neither compares it with the expected answer, so an
  answer could be grounded and on-topic but still incomplete. That is a candidate for the next phase.
