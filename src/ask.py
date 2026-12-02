"""Command-line entry point.

Usage:
    python -m src.ask "How do I reset my password?"
"""

import argparse
import os
import sys

import anthropic

from src.config import DOCS_DIR  # importing config also loads .env
from src.rag import answer_question
from src.retriever import Retriever, load_documents


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask the LedgerLeaf ERP help assistant.")
    parser.add_argument("question", help="Your question, in quotes")
    args = parser.parse_args()

    # Only check that a key exists; never print its value.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.",
              file=sys.stderr)
        return 1

    retriever = Retriever(load_documents(DOCS_DIR))

    try:
        result = answer_question(args.question, retriever)
    except anthropic.AuthenticationError:
        print("The API key was rejected. Check the value in .env.", file=sys.stderr)
        return 1
    except anthropic.RateLimitError:
        print("Rate limited by the API. Wait a moment and try again.", file=sys.stderr)
        return 1
    except anthropic.APIConnectionError:
        print("Could not reach the Anthropic API. Check your internet connection.",
              file=sys.stderr)
        return 1
    except anthropic.APIStatusError as e:
        print(f"API error (HTTP {e.status_code}).", file=sys.stderr)
        return 1

    print(result.answer)
    print("\nSources:")
    for source, score in zip(result.sources, result.scores):
        print(f"  - {source}  (score {score:.2f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
