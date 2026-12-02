"""Central settings for the RAG assistant.

load_dotenv() reads key=value pairs from a local .env file into environment
variables. The Anthropic SDK then finds ANTHROPIC_API_KEY there by itself, so
the key never has to appear in our code, our output, or our logs.
"""

from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

DOCS_DIR = PROJECT_ROOT / "data" / "docs"

# Cheapest current Claude model. It does not accept a temperature setting,
# so answers can vary slightly between runs (something to measure in evals).
MODEL = "claude-haiku-5-5"
MAX_TOKENS = 1024

# How many help pages we send to the model with each question.
TOP_K = 3
