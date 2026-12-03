"""Retrieval eval: did the retriever put the right page in the top 3? Free, no API.

If the right page is not retrieved, the model never sees the answer, so this is
the first thing to check. The main metric is "hit@3": a hit when every expected
page is among the top-3 retrieved pages (the pages the model actually sees).
With only 10 pages, the top 3 is 30% of everything, so we also report the
stricter "hit@1" (the expected page ranked first) for single-page questions.

Usage:
    python -m evals.retrieval_eval            # all questions
    python -m evals.retrieval_eval --limit 5  # first 5 of each category
"""

import argparse

from evals.dataset import load_golden, save_results, select
from src.config import DOCS_DIR, TOP_K
from src.retriever import Retriever, load_documents

# Headline categories (one expected page each), plus multi-page reported on its own.
SINGLE_PAGE = ("answerable", "paraphrase")
MULTI_PAGE = ("multi-page",)


def evaluate(rows: list[dict], retriever: Retriever, k: int = TOP_K) -> list[dict]:
    results = []
    n_docs = len(retriever.documents)
    for row in rows:
        # Rank every page so we know exactly where the expected page(s) landed.
        ranking = [doc.doc_id for doc, _ in retriever.search(row["question"], k=n_docs)]
        retrieved = ranking[:k]
        results.append({
            "id": row["id"],
            "category": row["category"],
            "question": row["question"],
            "expected": row["expected_source"],
            "retrieved": retrieved,
            # 1 = ranked first; for multi-page, the rank of the lower-ranked page.
            "rank": max(ranking.index(name) + 1 for name in row["expected_source"]),
            "hit": all(name in retrieved for name in row["expected_source"]),
        })
    return results


def hit_rate(results: list[dict]) -> dict:
    hits = sum(r["hit"] for r in results)
    top1 = sum(r["rank"] == 1 for r in results)
    n = len(results)
    return {"hits": hits, "total": n, "rate": round(hits / n, 3) if n else None,
            "hit_at_1": round(top1 / n, 3) if n else None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, help="only the first N questions of each category")
    args = parser.parse_args()

    rows = load_golden()
    retriever = Retriever(load_documents(DOCS_DIR))
    results = []
    for category in SINGLE_PAGE + MULTI_PAGE:
        results += evaluate(select(rows, (category,), args.limit), retriever)

    by_category = {c: hit_rate([r for r in results if r["category"] == c])
                   for c in SINGLE_PAGE + MULTI_PAGE}
    overall = hit_rate([r for r in results if r["category"] in SINGLE_PAGE])

    print(f"Retrieval (k={TOP_K})")
    print(f"  {'category':<32}{'hit@3':>12}{'hit@1':>8}")
    for name, s in [("overall (answerable+paraphrase)", overall)] + list(by_category.items()):
        at1 = "-" if name == "multi-page" else f"{s['hit_at_1']:.0%}"
        print(f"  {name:<32}{s['hits']:>3} / {s['total']:<3}{s['rate']:>5.0%}{at1:>8}")

    misses = [r for r in results if not r["hit"]]
    not_first = [r for r in results if r["hit"] and r["rank"] > 1 and r["category"] in SINGLE_PAGE]
    if not_first:
        print("\nIn top 3 but not first:")
        for r in not_first:
            print(f"  {r['id']} (rank {r['rank']}): {r['question']} -> top was {r['retrieved'][0]}")
    if misses:
        print("\nMisses (expected page not in top 3):")
        for r in misses:
            print(f"  {r['id']}: {r['question']}\n"
                  f"      expected {r['expected']}, got {r['retrieved']}")

    path = save_results("retrieval", {
        "k": TOP_K, "overall": overall, "by_category": by_category, "results": results,
    }, limit=args.limit)
    print(f"\nSaved {path.relative_to(path.parents[2])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
