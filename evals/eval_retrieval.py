"""Score a retriever on the test set made by evals/test_set_generator.py.

For each question, checks where the chunk it was written from (and, more leniently, any
chunk from the same paper) comes in the retriever's results. Questions whose source chunk
wasn't retrieved are written to a log file, with what was retrieved instead.
"""

import argparse
import json
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from app.retrievers.registry import RETRIEVERS, build_retriever
from app.retrievers.types import RetrievedChunk
from database.connect import get_connection
from database.query import run_query
from evals.test_set_generator import TEST_SETS_DIR, TestCase

LOGS_DIR = Path(__file__).parent / "logs"


def latest_test_set() -> Path | None:
    """The newest test_sets/<YYYYMMDDHHMM>/test_set.jsonl (the names sort by date)."""
    return max(TEST_SETS_DIR.glob("*/test_set.jsonl"), default=None)


def load_test_set(path: Path) -> list[TestCase]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def rank_of(target: int, retrieved: Sequence[int]) -> int | None:
    """1-based position of the first match, or None if the target wasn't retrieved."""
    return retrieved.index(target) + 1 if target in retrieved else None


def hit_rate(ranks: list[int | None]) -> float:
    return sum(r is not None for r in ranks) / len(ranks)


def mean_reciprocal_rank(ranks: list[int | None]) -> float:
    return sum(1 / r for r in ranks if r is not None) / len(ranks)


def style_breakdown(cases: list[TestCase], failures: list[TestCase]) -> list[str]:
    """Summary lines: how the failures split by question style ("exact" or "paraphrased").

    Each style's miss rate is shown too, since its share of failures also depends on how
    many questions of that style the test set has.
    """
    totals = Counter(case.get("style", "unknown") for case in cases)
    failed = Counter(case.get("style", "unknown") for case in failures)
    lines = [f"Failures by question style ({len(failures)} failed):"]
    for style, total in sorted(totals.items()):
        share = failed[style] / len(failures) if failures else 0.0
        lines.append(
            f"  {style:12}{failed[style]:>4} ({share:6.1%} of failures)   "
            f"missed {failed[style]}/{total} {style} questions ({failed[style] / total:.1%})"
        )
    return lines


def format_failure(
    case: TestCase, source: tuple[str | None, str] | None, results: list[RetrievedChunk]
) -> str:
    """Describe a question whose source chunk (given as title, text) wasn't retrieved."""
    title, text = source or (None, "(not in the database; is the test set out of date?)")
    paper_found = any(c.record_id == case["source_paper_id"] for c in results)
    parts = [
        "=" * 99,
        f"QUESTION: {case['question']}",
        f"Style: {case.get('style', 'unknown')}",
        f"Source paper retrieved: {'yes, but a different chunk' if paper_found else 'no'}",
        f"\n--- EXPECTED: chunk {case['source_chunk_id']}, paper {case['source_paper_id']}: "
        f"{title}\n{text.strip()}",
    ]
    for rank, c in enumerate(results, start=1):
        parts.append(
            f"\n--- RETRIEVED #{rank} (score {c.score:.3f}): chunk {c.chunk_id}, "
            f"paper {c.record_id}: {c.title}\n{c.text.strip()}"
        )
    return "\n".join(parts) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a retriever on the test set.")
    parser.add_argument("retriever", choices=sorted(RETRIEVERS), help="Name in the registry")
    parser.add_argument(
        "--params",
        type=json.loads,
        default={},
        help="Retriever params as JSON, e.g. '{\"k\": 10}' (default: the retriever's defaults)",
    )
    parser.add_argument(
        "--test-set", type=Path, help="JSONL file (default: the newest in evals/test_sets/)"
    )
    args = parser.parse_args()

    try:
        retrieve = build_retriever(args.retriever, args.params)
    except ValidationError as e:
        parser.error(str(e))
    test_set = args.test_set or latest_test_set()
    if test_set is None or not test_set.exists():
        parser.error(f"no test set at {test_set or TEST_SETS_DIR}")
    cases = load_test_set(test_set)
    if not cases:
        parser.error(f"{test_set} is empty")

    chunk_ranks: list[int | None] = []
    paper_ranks: list[int | None] = []
    failures: list[tuple[TestCase, list[RetrievedChunk]]] = []
    conn = get_connection()
    try:
        for i, case in enumerate(cases, start=1):
            results = retrieve(conn, case["question"])
            chunk_ranks.append(rank_of(case["source_chunk_id"], [c.chunk_id for c in results]))
            paper_ranks.append(rank_of(case["source_paper_id"], [c.record_id for c in results]))
            if chunk_ranks[-1] is None:
                failures.append((case, results))
            outcome = "FAIL" if chunk_ranks[-1] is None else f"hit at #{chunk_ranks[-1]}"
            print(f"eval ({i}/{len(cases)}) {outcome}: {case['question']}", flush=True)
        source_ids = [case["source_chunk_id"] for case, _ in failures]
        rows = run_query(conn, "get_chunks", {"chunk_ids": source_ids})
        sources = {chunk_id: (title, text) for chunk_id, title, text in rows}
    finally:
        conn.close()

    summary = [
        f"Test set: {test_set}",
        f"{args.retriever} {json.dumps(args.params)} on {len(cases)} questions\n",
        f"{'':8}{'hit rate':>10}{'MRR':>8}",
    ]
    for name, ranks in (("chunk", chunk_ranks), ("paper", paper_ranks)):
        summary.append(f"{name:8}{hit_rate(ranks):>10.3f}{mean_reciprocal_rank(ranks):>8.3f}")
    if any("style" in case for case in cases):
        summary += ["", *style_breakdown(cases, [case for case, _ in failures])]
    print("\n" + "\n".join(summary))

    LOGS_DIR.mkdir(exist_ok=True)
    log_path = LOGS_DIR / f"{args.retriever}-{datetime.now():%Y%m%d-%H%M%S}.log"
    with log_path.open("w", encoding="utf-8") as f:
        f.write("\n".join(summary) + f"\n\n{len(failures)} failed questions\n\n")
        for case, results in failures:
            f.write(format_failure(case, sources.get(case["source_chunk_id"]), results) + "\n")
    print(f"\n{len(failures)} failed questions written to {log_path}")


if __name__ == "__main__":
    main()
