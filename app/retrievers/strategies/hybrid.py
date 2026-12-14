from psycopg2.extensions import connection
from pydantic import Field, model_validator

from app.retrievers.types import RetrievedChunk, RetrieverParams
from database.query import run_query, to_pgvector
from embeddings.generate_embedding import EMBEDDING_MODEL, generate_embedding


class HybridParams(RetrieverParams):
    # Upper bound keeps the prompt within the LLM's context; raise it if that allows.
    k: int = Field(default=5, ge=1, le=50, description="Number of chunks to retrieve")
    candidates: int = Field(
        default=50,
        ge=1,
        le=500,
        description="Chunks each of the vector and BM25 searches contributes before fusion",
    )
    rrf_k: int = Field(
        default=60, ge=1, description="RRF damping constant: higher flattens rank differences"
    )

    @model_validator(mode="after")
    def _candidates_cover_k(self) -> "HybridParams":
        if self.candidates < self.k:
            raise ValueError(f"candidates ({self.candidates}) must be at least k ({self.k})")
        return self


def retrieve(conn: connection, query: str, params: HybridParams) -> list[RetrievedChunk]:
    """Return the k chunks ranked highest by Reciprocal Rank Fusion of vector and BM25 search.

    `score` is the RRF score (at most 2 / (rrf_k + 1)), not comparable to other retrievers'.
    """
    embedding = generate_embedding(query)
    rows = run_query(
        conn,
        "hybrid_chunks",
        {
            "embedding": to_pgvector(embedding),
            "embedding_model": EMBEDDING_MODEL,
            "query": query,
            "candidates": params.candidates,
            "rrf_k": params.rrf_k,
            "k": params.k,
        },
    )
    return [RetrievedChunk(*row) for row in rows or []]
