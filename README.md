# LLM Eval Lab

A portfolio project about **testing AI systems**, not just using them.

Phase 1 (this) builds the system under test: a small RAG (retrieval-augmented generation)
assistant that answers questions about **LedgerLeaf ERP**, a fictional business app.
Later phases add evals that measure how well it retrieves, stays grounded, and refuses.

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
| `tests/` | Smoke tests (no API calls) |
| `evals/` | Evals, from Phase 2 onward |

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

Smoke tests check document loading, retrieval ranking, and prompt construction. They need no API key and cost nothing.
