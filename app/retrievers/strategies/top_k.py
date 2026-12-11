from psycopg2.extensions import connection
from pydantic import Field

from app.retrievers.types import RetrievedChunk, RetrieverParams
from database.query import run_query
from embeddings.generate_embedding import EMBEDDING_MODEL, generate_embedding


class TopKParams(RetrieverParams):
    # Upper bound keeps the prompt within the LLM's context; raise it if that allows.
    k: int = Field(default=5, ge=1, le=50, description="Number of chunks to retrieve")


def retrieve(conn: connection, query: str, params: TopKParams) -> list[RetrievedChunk]:
    """Return the k chunks whose embeddings are closest (cosine) to the query's."""
    embedding = generate_embedding(query)
    rows = run_query(
        conn,
        "top_k_chunks",
        {
            "embedding": "[" + ",".join(str(v) for v in embedding) + "]",
            "embedding_model": EMBEDDING_MODEL,  # TODO should probably harmonise this somewhere
            "k": params.k,
        },
    )
    return [RetrievedChunk(*row) for row in rows or []]
