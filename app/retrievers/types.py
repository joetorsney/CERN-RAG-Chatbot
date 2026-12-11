from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeVar

from psycopg2.extensions import connection
from pydantic import BaseModel, ConfigDict


@dataclass
class RetrievedChunk:
    chunk_id: int
    record_id: int
    text: str
    title: str | None
    score: float  # higher is more relevant; scale depends on the retriever


class RetrieverParams(BaseModel):
    """Base for a retriever's params: subclass it, giving each field a type and default.

    Unknown param names are rejected, and validated params can't be changed afterwards.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)


P = TypeVar("P", bound=RetrieverParams)

# A retrieval strategy: (conn, query text, its validated params) -> chunks.
# Retrievers take text rather than an embedding so that non-vector strategies (e.g. BM25)
# fit the same interface; vector retrievers embed the query themselves.
RetrieverFn = Callable[[connection, str, P], list[RetrievedChunk]]


class BoundRetriever(Protocol):
    """A retriever with its params already applied, ready for the RAG pipeline to call."""

    def __call__(self, conn: connection, query: str) -> list[RetrievedChunk]: ...
