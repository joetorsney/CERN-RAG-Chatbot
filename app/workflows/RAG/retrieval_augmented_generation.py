from dataclasses import dataclass

from psycopg2.extensions import connection

from app.llm import complete
from database.query import run_query
from embeddings.generate_embedding import EMBEDDING_MODEL, generate_embedding

SYSTEM_PROMPT = (
    "You are a helpful assistant answering questions about CERN physics documents. "
    "Answer the user's query using only the document chunks provided. "
    "If the chunks don't contain the answer, say so rather than guessing."
)


@dataclass
class RetrievedChunk:
    chunk_id: int
    record_id: int
    text: str
    title: str | None
    score: float  # cosine similarity, higher is closer


@dataclass
class RAGResult:
    answer: str
    chunks: list[RetrievedChunk]


def retrieve(conn: connection, embedding: list[float], k: int = 5) -> list[RetrievedChunk]:
    rows = run_query(
        conn,
        "top_k_chunks",
        {
            "embedding": "[" + ",".join(str(v) for v in embedding) + "]",
            "embedding_model": EMBEDDING_MODEL,
            "k": k,
        },
    )
    return [RetrievedChunk(*row) for row in rows or []]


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


def retrieval_augmented_generation(query: str, conn: connection) -> RAGResult:
    # Embed the query
    embedded = generate_embedding(query)

    # Perform a vector comparison search on the db
    chunks = retrieve(conn, embedded)

    # Construct the prompt and make the LLM call
    answer = complete(SYSTEM_PROMPT, make_prompt(query, chunks))

    return RAGResult(answer=answer, chunks=chunks)
