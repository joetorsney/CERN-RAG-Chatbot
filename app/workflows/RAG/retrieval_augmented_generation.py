from dataclasses import dataclass

from psycopg2.extensions import connection

from app.llm import complete
from app.retrievers.types import BoundRetriever, RetrievedChunk

SYSTEM_PROMPT = (
    "You are a helpful assistant answering questions about CERN physics documents. "
    "Answer the user's query using only the document chunks provided. "
    "If the chunks don't contain the answer, say so rather than guessing."
)


@dataclass
class RAGResult:
    answer: str
    chunks: list[RetrievedChunk]


def format_chunk(c: RetrievedChunk) -> str:
    return (
        f"---BEGIN CHUNK ID {c.chunk_id}---\n"
        f"From Document: {c.title}\n\n"
        f"{c.text}\n"
        "---END CHUNK---"
    )


def make_prompt(query: str, chunks: list[RetrievedChunk]) -> str:
    formatted_chunks = "\n\n".join(format_chunk(c) for c in chunks)
    return f"CHUNKS:\n{formatted_chunks}\n\nQUERY: {query}"


def retrieval_augmented_generation(
    query: str, conn: connection, retrieve: BoundRetriever
) -> RAGResult:
    chunks = retrieve(conn, query)

    # Construct the prompt and make the LLM call
    answer = complete(SYSTEM_PROMPT, make_prompt(query, chunks))

    return RAGResult(answer=answer, chunks=chunks)
