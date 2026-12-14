from psycopg2.extensions import connection
from pydantic import Field

from app.retrievers.types import RetrievedChunk, RetrieverParams
from database.query import run_query


class BM25Params(RetrieverParams):
    # Upper bound keeps the prompt within the LLM's context; raise it if that allows.
    k: int = Field(default=5, ge=1, le=50, description="Number of chunks to retrieve")


def retrieve(conn: connection, query: str, params: BM25Params) -> list[RetrievedChunk]:
    """Return the k chunks whose text scores highest for the query under BM25 (pg_textsearch)."""
    rows = run_query(conn, "bm25_chunks", {"query": query, "k": params.k})
    return [RetrievedChunk(*row) for row in rows or []]
