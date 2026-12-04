"""Shared setup for the paid evals (pytest -m eval).

- --limit N (registered in the root conftest.py): run only the first N questions of each eval group (cheap trial).
- pytest -k "...": runs only some tests; the results file then gets a _partial suffix.
- Session-wide fixtures: one retriever, one judge, one token counter.
- At the end: print token use and cost, and save results to evals/results/.
"""

import os

# Turn off DeepEval's usage telemetry before deepeval is imported anywhere.
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")

import pytest  # noqa: E402

from evals.dataset import load_golden, save_results, select  # noqa: E402
from src.config import DOCS_DIR, MODEL  # noqa: E402  (also loads .env)
from src.rag import answer_question  # noqa: E402
from src.retriever import Retriever, load_documents  # noqa: E402

THRESHOLD = 0.7
JUDGED = ("answerable", "paraphrase", "multi-page")  # questions with a real answer
REFUSAL = ("unanswerable",)                          # correct answer is "I don't know"


def pytest_generate_tests(metafunc):
    """Turn each golden row into its own test case, labelled by its id (e.g. ans-01)."""
    limit = metafunc.config.getoption("--limit")
    for fixture, categories in (("judged_row", JUDGED), ("refusal_row", REFUSAL)):
        if fixture in metafunc.fixturenames:
            rows = select(load_golden(), categories, limit)
            metafunc.parametrize(fixture, rows, ids=[r["id"] for r in rows])


@pytest.fixture(scope="session", autouse=True)
def _require_api_key():
    # Applies to every test in evals/: skip cleanly instead of failing on auth.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        pytest.skip("ANTHROPIC_API_KEY is not set: evals need the API. See README > Setup.")


@pytest.fixture(scope="session")
def tracker(request):
    from evals.judge import UsageTracker
    request.config._eval_tracker = UsageTracker()  # read again at the end of the run
    return request.config._eval_tracker


@pytest.fixture(scope="session")
def judge(tracker):
    from evals.judge import ClaudeJudge
    return ClaudeJudge(tracker)


@pytest.fixture(scope="session")
def retriever():
    return Retriever(load_documents(DOCS_DIR))


@pytest.fixture(scope="session")
def ask(retriever, tracker):
    """ask(row) -> RagAnswer. Cached, so each question costs one RAG call even
    when two metrics grade it."""
    from evals.judge import CountingClient
    client = CountingClient(tracker)
    cache = {}

    def _ask(row):
        if row["id"] not in cache:
            cache[row["id"]] = answer_question(row["question"], retriever, client=client)
        return cache[row["id"]]
    return _ask


@pytest.fixture(scope="session")
def page_text(retriever):
    """page_text["password-reset.md"] -> that page's full text."""
    return {doc.doc_id: doc.text for doc in retriever.documents}


@pytest.fixture(scope="session")
def record(request):
    """record({...}) stores one metric result for the results file."""
    request.config._eval_records = []
    return request.config._eval_records.append


def pytest_sessionfinish(session):
    records = getattr(session.config, "_eval_records", None)
    if not records:
        return
    tracker = getattr(session.config, "_eval_tracker", None)
    summary = {}
    for metric in sorted({r["metric"] for r in records}):
        rows = [r for r in records if r["metric"] == metric]
        scores = [r["score"] for r in rows if r["score"] is not None]
        summary[metric] = {
            "passed": sum(r["passed"] for r in rows), "total": len(rows),
            "mean_score": round(sum(scores) / len(scores), 3) if scores else None,
        }
    limit = session.config.getoption("--limit")
    keyword = session.config.getoption("keyword")  # the -k expression, "" when not used
    session.config._eval_results_path = save_results("deepeval", {
        "assistant_model": MODEL, "judge_model": f"{MODEL} (effort=low)",
        "threshold": THRESHOLD, "summary": summary,
        "usage": tracker.summary() if tracker else None, "results": records,
    }, limit=limit, keyword=keyword)
    session.config._eval_summary = summary


def pytest_terminal_summary(terminalreporter, config):
    summary = getattr(config, "_eval_summary", None)
    if not summary:
        return
    tr = terminalreporter
    tr.section("eval summary")
    for metric, s in summary.items():
        mean = f", mean score {s['mean_score']:.2f}" if s["mean_score"] is not None else ""
        tr.write_line(f"{metric:<18} {s['passed']}/{s['total']} passed{mean}")
    tracker = getattr(config, "_eval_tracker", None)
    if tracker:
        tr.write_line(f"API usage: {tracker.calls} calls, {tracker.input_tokens:,} input + "
                      f"{tracker.output_tokens:,} output tokens = ${tracker.cost_usd:.4f}")
    tr.write_line(f"Saved {config._eval_results_path.relative_to(config.rootpath)}")
