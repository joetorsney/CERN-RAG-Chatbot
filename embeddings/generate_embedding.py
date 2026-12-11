import math
import os
from functools import lru_cache

from openai import OpenAI

EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIM = 1024  # must match vector(N) on chunk.embedding in database/schema.sql
BATCH_SIZE = int(os.environ.get("EMBEDDING_BATCH_SIZE", "64"))


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    return OpenAI(
        base_url=os.environ.get("EMBEDDING_BASE_URL") or None,  # None -> api.openai.com
        api_key=os.environ["EMBEDDING_API_KEY"],
    )


def _to_dim(vec: list[float]) -> list[float]:
    """Truncate to EMBEDDING_DIM and L2-normalise.

    OpenAI's text-embedding-3 models (and Qwen3-Embedding) are Matryoshka-trained,
    so a prefix of the full vector is a valid lower-dim embedding once
    renormalised. A no-op when the API honours `dimensions`; a fallback for
    OpenAI-compatible providers that ignore it.
    """
    if len(vec) < EMBEDDING_DIM:
        raise ValueError(f"Embedding has {len(vec)} dims, expected at least {EMBEDDING_DIM}")
    vec = vec[:EMBEDDING_DIM]
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _embed(texts: list[str]) -> list[list[float]]:
    embeddings: list[list[float]] = []
    for i in range(0, len(texts), BATCH_SIZE):
        response = _client().embeddings.create(
            model=EMBEDDING_MODEL,
            input=texts[i : i + BATCH_SIZE],
            dimensions=EMBEDDING_DIM,
        )
        ordered = sorted(response.data, key=lambda d: d.index)
        embeddings.extend(_to_dim(d.embedding) for d in ordered)
    return embeddings


def generate_embedding(text: str) -> list[float]:
    return _embed([text])[0]


def generate_embedding_with_context(doc_title: str, section_title: str, chunk: str) -> list[float]:
    return generate_embedding(f"{doc_title}-{section_title}\n\n{chunk}")


def generate_embeddings_batch(doc_title: str, chunks: list[tuple[str, str]]) -> list[list[float]]:
    """Embed all (section_title, chunk) pairs, BATCH_SIZE texts per request."""
    texts = [f"{doc_title}-{section_title}\n\n{chunk}" for section_title, chunk in chunks]
    return _embed(texts)
