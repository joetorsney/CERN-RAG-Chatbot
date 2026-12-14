"""Maps retriever names (as sent in a /chat request's config) to their function and params.

To add a retriever, write it in `strategies/`: a `RetrieverParams` subclass holding its
params (each with a type, a default and any bounds) and a function matching `RetrieverFn`
that takes them. Then register the pair here.
"""

from dataclasses import dataclass
from typing import Any, Generic

from psycopg2.extensions import connection

from app.retrievers.strategies import bm25, hybrid, top_k
from app.retrievers.types import P, BoundRetriever, RetrievedChunk, RetrieverFn


@dataclass(frozen=True)
class RetrieverSpec(Generic[P]):
    fn: RetrieverFn[P]
    params: type[P]


def register(fn: RetrieverFn[P], params: type[P]) -> RetrieverSpec[Any]:
    """Pair a retriever with its params model; mypy rejects a fn that takes other params.

    (Building RetrieverSpec directly inside RETRIEVERS would skip that check, since the
    dict's RetrieverSpec[Any] annotation lets mypy pick Any for P.)
    """
    return RetrieverSpec(fn, params)


RETRIEVERS: dict[str, RetrieverSpec[Any]] = {
    "top_k": register(top_k.retrieve, top_k.TopKParams),
    "bm25": register(bm25.retrieve, bm25.BM25Params),
    "hybrid": register(hybrid.retrieve, hybrid.HybridParams),
}

DEFAULT_RETRIEVER = "hybrid"


def build_retriever(
    name: str | None = None, params: dict[str, Any] | None = None
) -> BoundRetriever:
    """Look up `name` and bind its validated params, defaulting anything not given.

    No name means DEFAULT_RETRIEVER; params left out take the defaults on its params model.
    Raises ValueError for an unknown retriever, and pydantic's ValidationError (itself a
    ValueError) for a param that is unknown, of the wrong type or out of bounds.
    """
    name = name or DEFAULT_RETRIEVER
    print(name)
    spec = RETRIEVERS.get(name)
    if spec is None:
        raise ValueError(f"Unknown retriever {name!r}; choose from {sorted(RETRIEVERS)}")
    validated = spec.params.model_validate(params or {})

    def retrieve(conn: connection, query: str) -> list[RetrievedChunk]:
        return spec.fn(conn, query, validated)

    return retrieve
