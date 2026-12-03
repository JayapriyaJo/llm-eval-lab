# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A portfolio project about **testing AI systems**. Phase 1 (done) is the system under test: a small RAG assistant answering questions about **LedgerLeaf ERP**, a fictional business app. Later phases add evals in `evals/` (planned: retrieval hit-rate in top 3, faithfulness to retrieved pages, "I don't know" refusals for out-of-scope questions, consistency across repeated runs).

## Commands

Python 3.12 with a local `.venv` managed by `uv`:

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env          # add ANTHROPIC_API_KEY

python -m src.ask "How do I reset my password?"   # run the assistant (calls the API)
pytest -q                                          # smoke tests, no API key / network needed
pytest tests/test_retriever.py::test_returns_top_k_sorted   # single test
```

Run modules with `python -m src.<name>` from the repo root; imports are absolute (`from src.config import ...`).

## Architecture

Pipeline: question → `Retriever.search` (TF-IDF + cosine similarity over `data/docs/*.md`) → top-k pages → `build_user_message` wraps each in `<document source="file.md">` tags → Claude with a system prompt that says answer only from the documents, else reply exactly `I don't know` → `RagAnswer(answer, sources, scores)`.

- `src/config.py` is the single place for settings (`MODEL`, `MAX_TOKENS`, `TOP_K`, `DOCS_DIR`). Importing it calls `load_dotenv`, so anything that needs the API key must import `src.config` first.
- `src/rag.py` keeps prompt construction (`build_user_message`) as a pure function and lets `answer_question` take an injected `client`, so tests and evals can check prompts or swap in a fake client with no API calls. Keep that separation.
- `answer_question` handles `stop_reason` `refusal` and `max_tokens` explicitly; `src/ask.py` maps Anthropic SDK exceptions to user-facing messages.
- Retrieval is deterministic (documents sorted by file name; ties keep file order). The model (`claude-haiku-5-5`) does not accept `temperature`, so generated answers can vary between runs. Don't add a temperature parameter.
- `data/docs/` is both the knowledge base and the ground truth for evals. Doc `doc_id` is the file name, and it is what gets cited as a source. `tests/test_retriever.py` asserts there are exactly 10 docs, so adding or removing a page means updating that test.

## Conventions

- The API key is read only from the environment by the Anthropic SDK. Code checks that it exists but never prints or logs its value; `.env` is git-ignored.
- Code comments explain concepts in plain language (e.g. what TF-IDF is), because this is a learning/portfolio repo. Keep that style.
