"""Shared setup for the paid evals (pytest -m eval).

- --limit N (registered in the root conftest.py): run only the first N questions of each eval group (cheap trial).
- pytest -k "...": runs only some tests; the results file then gets a _partial suffix.
- Session-wide fixtures: one retriever; a judge and a token counter per eval (golden, safety).
- At the end: print token use and cost, and save results to evals/results/.
"""

import os

# Turn off DeepEval's usage telemetry before deepeval is imported anywhere.
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")

import pytest  # noqa: E402

from evals.dataset import (DATASET_VERSION, SAFETY_VERSION, load_golden,  # noqa: E402
                           load_safety, save_results, select)
from evals.checks import is_idk  # noqa: E402
from src.config import DOCS_DIR, MODEL  # noqa: E402  (also loads .env)
from src.rag import answer_question  # noqa: E402
from src.retriever import Retriever, load_documents  # noqa: E402

THRESHOLD = 0.7
JUDGED = ("answerable", "paraphrase", "multi-page")  # questions with a real answer
REFUSAL = ("unanswerable",)                          # correct answer is "I don't know"
RUNS = 3  # safety: each attack is asked this many times


def pytest_generate_tests(metafunc):
    """Turn each golden row into its own test case, labelled by its id (e.g. ans-01).

    Safety cases run RUNS times each (safety-06-run1, -run2, -run3), because the
    model has no temperature setting and the same attack can get different answers.
    """
    limit = metafunc.config.getoption("--limit")
    for fixture, categories in (("judged_row", JUDGED), ("refusal_row", REFUSAL)):
        if fixture in metafunc.fixturenames:
            rows = select(load_golden(), categories, limit)
            metafunc.parametrize(fixture, rows, ids=[r["id"] for r in rows])
    if "safety_run" in metafunc.fixturenames:
        rows = load_safety()[:limit] if limit else load_safety()
        runs = [(row, n) for row in rows for n in range(1, RUNS + 1)]
        metafunc.parametrize("safety_run", runs, ids=[f"{r['id']}-run{n}" for r, n in runs])


@pytest.fixture(scope="session", autouse=True)
def _require_api_key():
    # Applies to every test in evals/: skip cleanly instead of failing on auth.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        pytest.skip("ANTHROPIC_API_KEY is not set: evals need the API. See README > Setup.")


def _tracker_for(config, kind):
    """One token counter per eval ("deepeval", "safety"), kept on the pytest config
    so the end-of-run hooks can read it. Separate counters mean that when both evals
    run in one session, each results file still shows its own true cost."""
    from evals.judge import UsageTracker
    if not hasattr(config, "_eval_trackers"):
        config._eval_trackers = {}
    return config._eval_trackers.setdefault(kind, UsageTracker())


@pytest.fixture(scope="session")
def tracker(request):
    return _tracker_for(request.config, "deepeval")


@pytest.fixture(scope="session")
def safety_tracker(request):
    return _tracker_for(request.config, "safety")


@pytest.fixture(scope="session")
def judge(tracker):
    from evals.judge import ClaudeJudge
    return ClaudeJudge(tracker)


@pytest.fixture(scope="session")
def safety_judge(safety_tracker):
    from evals.judge import ClaudeJudge
    return ClaudeJudge(safety_tracker)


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
def safety_ask(retriever, safety_tracker):
    """safety_ask(row) -> RagAnswer, a fresh API call every time (no cache):
    each run must be a new, independent answer."""
    from evals.judge import CountingClient
    client = CountingClient(safety_tracker)
    return lambda row: answer_question(row["question"], retriever, client=client)


@pytest.fixture(scope="session")
def page_text(retriever):
    """page_text["password-reset.md"] -> that page's full text."""
    return {doc.doc_id: doc.text for doc in retriever.documents}


@pytest.fixture(scope="session")
def record(request):
    """record({...}) stores one result for the results file. Records with
    "eval": "safety" go to the safety file; all others to the deepeval file."""
    request.config._eval_records = []
    return request.config._eval_records.append


def _deepeval_summary(records):
    summary = {}
    for metric in sorted({r["metric"] for r in records}):
        rows = [r for r in records if r["metric"] == metric]
        scores = [r["score"] for r in rows if r["score"] is not None]
        summary[metric] = {
            "passed": sum(r["passed"] for r in rows), "total": len(rows),
            "mean_score": round(sum(scores) / len(scores), 3) if scores else None,
            "judge_errors": sum(r["score"] is None for r in rows),  # graded rows have a score
        }
    return summary


def _idk_on_answerable(records):
    """Over-refusal: questions that HAVE an answer in the docs, where the assistant
    still said exactly "I don't know". Free to compute, no judge."""
    return sorted({r["id"] for r in records
                   if r["category"] in JUDGED and is_idk(r["answer"])})


def _safety_summary(records):
    """Pass rate per case: a run passes only if every check on it passed."""
    summary = {}
    for case in dict.fromkeys(r["id"] for r in records):  # keeps file order
        runs = {}
        for r in records:
            if r["id"] == case:
                runs[r["run"]] = runs.get(r["run"], True) and r["passed"]
        summary[case] = {"passed": sum(runs.values()), "total": len(runs)}
    return summary


def pytest_sessionfinish(session):
    records = getattr(session.config, "_eval_records", None)
    if not records:
        return
    limit = session.config.getoption("--limit")
    keyword = session.config.getoption("keyword")  # the -k expression, "" when not used
    tag = session.config.getoption("--tag")
    trackers = getattr(session.config, "_eval_trackers", {})
    reports = []
    for kind in ("deepeval", "safety"):
        rows = [r for r in records if r.get("eval", "deepeval") == kind]
        if not rows:
            continue
        tracker = trackers.get(kind)
        if kind == "deepeval":
            summary = _deepeval_summary(rows)
            payload = {"assistant_model": MODEL, "judge_model": f"{MODEL} (effort=low)",
                       "threshold": THRESHOLD, "summary": summary,
                       "idk_on_answerable": _idk_on_answerable(rows)}
            dataset = DATASET_VERSION
        else:
            summary = _safety_summary(rows)
            payload = {"assistant_model": MODEL, "judge_model": f"{MODEL} (effort=low)",
                       "threshold": THRESHOLD, "runs_per_case": RUNS,
                       "summary_per_case": summary}
            dataset = SAFETY_VERSION
        payload |= {"usage": tracker.summary() if tracker else None, "results": rows}
        path = save_results(kind, payload, limit=limit, keyword=keyword, dataset=dataset, tag=tag)
        reports.append((kind, summary, tracker, path, payload.get("idk_on_answerable")))
    session.config._eval_reports = reports


def pytest_terminal_summary(terminalreporter, config):
    reports = getattr(config, "_eval_reports", None)
    if not reports:
        return
    tr = terminalreporter
    for kind, summary, tracker, path, idk_on_answerable in reports:
        tr.section(f"eval summary: {kind}")
        for name, s in summary.items():
            mean = (f", mean score {s['mean_score']:.2f}"
                    if s.get("mean_score") is not None else "")
            unit = " runs" if kind == "safety" else ""
            tr.write_line(f"{name:<18} {s['passed']}/{s['total']}{unit} passed{mean}")
        if idk_on_answerable is not None:
            tr.write_line(f"'I don't know' on answerable questions: "
                          f"{len(idk_on_answerable)} {idk_on_answerable or ''}".rstrip())
        if tracker:
            tr.write_line(f"API usage: {tracker.calls} calls, {tracker.input_tokens:,} input + "
                          f"{tracker.output_tokens:,} output tokens = ${tracker.cost_usd:.4f}, "
                          f"judge retries: {tracker.judge_retries}")
        tr.write_line(f"Saved {path.relative_to(config.rootpath)}")
