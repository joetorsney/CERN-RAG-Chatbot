"""Generate a retrieval test set: questions paired with the chunk each was written from.

Samples random chunks, at most one per paper, and asks the LLM to write a question that
each one answers. Chunks the LLM finds no substance in (plot axis labels, references, ...)
are skipped and replaced by a chunk from another paper, as are replies that aren't the
JSON asked for. Each question is saved with the LLM's answer and the evidence for it.

The output is meant to be committed, so that every eval run uses the same questions.
"""

import argparse
import json
import sys
from collections.abc import Iterable, Iterator
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from app.llm import complete
from database.connect import get_connection
from database.query import run_query
from embeddings.generate_embedding import EMBEDDING_MODEL

TEST_SETS_DIR = Path(__file__).parent / "test_sets"
# A quarter of the price of gpt-6.2-astra; the chatbot itself uses app.llm.LLM_MODEL.
DEFAULT_MODEL = "gpt-6.2-sol"

SYSTEM_PROMPT = (
    "You will be given an excerpt from a CMS Physics Analysis Summary. "
    "Write one question a physicist might ask that this excerpt answers.\n\n"
    "Rules for the question:\n"
    "- It must ask about something specific to this analysis: a measured result, limit, "
    "selection or method particular to it.\n"
    "- It must contain enough detail (e.g. the process or decay channel, and the "
    "centre-of-mass energy) that only this analysis would answer it. Never say "
    '"this paper", "this analysis" or similar.\n'
    "- Vary how you refer to the analysis: sometimes use the exact notation from the "
    "excerpt, sometimes describe it in plain words as a physicist talking to a "
    'colleague would (e.g. "Higgs decaying to four leptons" rather than "H→ZZ→4ℓ").\n'
    "- Ask about one fact only, not several things joined with 'and'.\n"
    "- Apart from identifying the analysis, use your own wording rather than copying "
    "phrases from the excerpt.\n"
    "- The answer must be fully contained in the excerpt.\n\n"
    "Reply SKIP if:\n"
    "- the excerpt is mostly references, acknowledgements, author lists, or figure/table "
    "residue (axis labels, stray numbers) with little prose;\n"
    "- the excerpt only describes the CMS detector, trigger, standard object reconstruction "
    "or generic methods that many analyses share.\n\n"
    "Otherwise reply with JSON only, no other text:\n"
    '{"question": "...", '
    '"answer": "short answer", '
    '"evidence": "verbatim quote from the excerpt containing the answer", '
    '"style": "exact" or "paraphrased"}'
)


class _RequiredFields(TypedDict):
    question: str
    source_chunk_id: int
    source_paper_id: int


class TestCase(_RequiredFields, total=False):
    """One question, with the chunk it was written from and the LLM's answer to it."""

    answer: str
    evidence: str  # quote from the source chunk containing the answer
    style: str  # "exact" or "paraphrased": how the question names the analysis


def generate_question(chunk_text: str, model: str) -> dict[str, str] | None:
    """Ask the LLM for a question the chunk answers, as the fields of a TestCase.

    Returns None if the LLM skipped the chunk or its reply wasn't the JSON asked for.
    """
    reply = complete(SYSTEM_PROMPT, chunk_text, model).strip()
    if not reply or reply.upper().startswith("SKIP"):
        return None
    try:
        fields = json.loads(reply)
    except json.JSONDecodeError:
        print(f"  reply was not valid JSON: {reply[:200]!r}", file=sys.stderr)
        return None
    if not isinstance(fields, dict) or not isinstance(fields.get("question"), str):
        print(f"  reply had no question: {reply[:200]!r}", file=sys.stderr)
        return None
    keys = ("question", "answer", "evidence", "style")
    return {k: v for k, v in fields.items() if k in keys and isinstance(v, str)}


def generate_test_cases(
    chunks: Iterable[tuple[int, int, str]], model: str
) -> Iterator[TestCase]:
    for chunk_id, record_id, text in chunks:
        fields = generate_question(text, model)
        if fields is None:
            print(f"  skipped chunk {chunk_id} (paper {record_id})", file=sys.stderr)
            continue
        case: TestCase = {
            "question": fields["question"],
            "source_chunk_id": chunk_id,
            "source_paper_id": record_id,
        }
        if "answer" in fields:
            case["answer"] = fields["answer"]
        if "evidence" in fields:
            case["evidence"] = fields["evidence"]
        if "style" in fields:
            case["style"] = fields["style"]
        yield case


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a retrieval test set as JSONL.")
    parser.add_argument("-n", type=int, default=100, help="Questions to generate (default: 100)")
    parser.add_argument("--seed", default="0", help="Changes which chunks are picked (default: 0)")
    parser.add_argument(
        "--output",
        type=Path,
        help="JSONL file (default: evals/test_sets/<YYYYMMDDHHMM>/test_set.jsonl)",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"LLM that writes the questions (default: {DEFAULT_MODEL})",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite an existing output file")
    args = parser.parse_args()
    if args.n < 1:
        parser.error("-n must be at least 1")
    if args.output is None:
        args.output = TEST_SETS_DIR / f"{datetime.now():%Y%m%d%H%M}" / "test_set.jsonl"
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

    print(f"Writing {args.n} questions with {args.model} from {len(chunks)} papers")
    cases: list[TestCase] = []
    for case in generate_test_cases(chunks, args.model):
        cases.append(case)
        print(f"[{len(cases)}/{args.n}] {case['question']}")
        if len(cases) == args.n:
            break

    # Written only once complete, so a failed run never leaves a partial test set behind.
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as f:
        for case in cases:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"Wrote {len(cases)} questions to {args.output}")
    if len(cases) < args.n:
        sys.exit(f"Ran out of papers: wanted {args.n} questions, got {len(cases)}")


if __name__ == "__main__":
    main()
