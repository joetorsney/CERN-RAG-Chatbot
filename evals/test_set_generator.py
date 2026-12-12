"""Generate a retrieval test set: questions paired with the chunk each was written from.

Samples random chunks, at most one per paper, and asks the LLM to write a question that
each one answers. Chunks the LLM finds no substance in (plot axis labels, references, ...)
are skipped and replaced by a chunk from another paper.

The output is meant to be committed, so that every eval run uses the same questions.
"""

import argparse
import json
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import TypedDict

from app.llm import LLM_MODEL, complete
from database.connect import get_connection
from database.query import run_query
from embeddings.generate_embedding import EMBEDDING_MODEL

DEFAULT_OUTPUT = Path(__file__).parent / "test_set.jsonl"

SYSTEM_PROMPT = (
    "Here is an excerpt from a CMS physics summary. Write one question a physicist might ask "
    "that this excerpt answers. The question must make sense on its own without seeing the "
    'excerpt (no "this paper" or "the analysis above"). Use your own wording rather than '
    "copying phrases from the text. If the excerpt has no substantive content (e.g. "
    "references, acknowledgements, a figure caption), reply SKIP. "
    "Reply with only the question, or only SKIP."
)


class TestCase(TypedDict):
    question: str
    source_chunk_id: int
    source_paper_id: int


def generate_question(chunk_text: str) -> str | None:
    """Return a question that the chunk answers, or None if the LLM skipped it."""
    reply = complete(SYSTEM_PROMPT, chunk_text).strip()
    if not reply or reply.upper().startswith("SKIP"):
        return None
    return reply


def generate_test_cases(chunks: Iterable[tuple[int, int, str]]) -> Iterator[TestCase]:
    for chunk_id, record_id, text in chunks:
        question = generate_question(text)
        if question is None:
            print(f"  skipped chunk {chunk_id} (paper {record_id})", file=sys.stderr)
            continue
        yield {
            "question": question,
            "source_chunk_id": chunk_id,
            "source_paper_id": record_id,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a retrieval test set as JSONL.")
    parser.add_argument("-n", type=int, default=100, help="Questions to generate (default: 100)")
    parser.add_argument("--seed", default="0", help="Changes which chunks are picked (default: 0)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--force", action="store_true", help="Overwrite an existing output file")
    args = parser.parse_args()
    if args.n < 1:
        parser.error("-n must be at least 1")
    if args.output.exists() and not args.force:
        parser.error(f"{args.output} already exists; pass --force to replace it")

    conn = get_connection()
    try:
        # Only chunks the retriever can find: it filters on the current embedding model.
        chunks = run_query(
            conn, "sample_chunks", {"embedding_model": EMBEDDING_MODEL, "seed": args.seed}
        )
    finally:
        conn.close()

    print(f"Writing {args.n} questions with {LLM_MODEL} from {len(chunks)} papers")
    cases: list[TestCase] = []
    for case in generate_test_cases(chunks):
        cases.append(case)
        print(f"[{len(cases)}/{args.n}] {case['question']}")
        if len(cases) == args.n:
            break

    # Written only once complete, so a failed run never leaves a partial test set behind.
    with args.output.open("w", encoding="utf-8") as f:
        for case in cases:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"Wrote {len(cases)} questions to {args.output}")
    if len(cases) < args.n:
        sys.exit(f"Ran out of papers: wanted {args.n} questions, got {len(cases)}")


if __name__ == "__main__":
    main()
