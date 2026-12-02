"""Smoke tests: fast checks that need no API key and make no network calls."""

import pytest

from src.config import DOCS_DIR
from src.rag import SYSTEM_PROMPT, build_user_message
from src.retriever import Retriever, load_documents


@pytest.fixture(scope="module")
def retriever():
    # Built once and shared by every test in this file.
    return Retriever(load_documents(DOCS_DIR))


def test_loads_all_ten_docs():
    docs = load_documents(DOCS_DIR)
    assert len(docs) == 10
    assert all(doc.title for doc in docs)


def test_password_question_retrieves_password_page(retriever):
    hits = retriever.search("How do I reset my password?", k=3)
    top_doc, top_score = hits[0]
    assert top_doc.doc_id == "password-reset.md"
    assert top_score > 0


def test_returns_top_k_sorted(retriever):
    hits = retriever.search("When is an invoice overdue?", k=3)
    scores = [score for _, score in hits]
    assert len(hits) == 3
    assert scores == sorted(scores, reverse=True)


def test_prompt_contains_context_and_question(retriever):
    question = "How do I reset my password?"
    hits = retriever.search(question, k=3)
    message = build_user_message(question, hits)

    for doc, _ in hits:
        assert f'source="{doc.doc_id}"' in message
    assert message.endswith(f"Question: {question}")
    assert "I don't know" in SYSTEM_PROMPT
