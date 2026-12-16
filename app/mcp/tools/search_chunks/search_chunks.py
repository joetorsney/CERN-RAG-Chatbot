import logging
from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from openai import OpenAIError
from pydantic import BaseModel, Field

from app.mcp.db import tool_db
from app.retrievers.registry import build_retriever

logger = logging.getLogger(__name__)


class Chunk(BaseModel):
    chunk_id: int
    record_id: int = Field(description="CDS record id of the paper the chunk comes from")
    title: str | None = Field(description="Title of the paper")
    text: str
    score: float = Field(
        description="Rank fusion score: orders the results of one search, not a confidence"
    )


def search_chunks(
    query: Annotated[
        str,
        Field(min_length=1, description="A question or keywords, e.g. 'top quark mass at 13 TeV'"),
    ],
    k: Annotated[int, Field(ge=1, le=50, description="Number of chunks to return")] = 5,
) -> list[Chunk]:
    """Search CMS Physics Analysis Summaries and return the most relevant passages, best first.

    Combines semantic (embedding) and keyword (BM25) search, so both natural-language questions
    and exact terms such as dataset names, decay channels or numeric values work. Several chunks
    may come from the same paper; they share a record_id. The closest matches are returned even
    when none is relevant, so check that a passage really answers the question before using it.
    If a passage stops short of the answer, pass its chunk_id to get_neighboring_chunks.
    """
    retrieve = build_retriever("hybrid", {"k": k})
    try:
        with tool_db() as conn:
            chunks = retrieve(conn, query)
    except OpenAIError as e:
        logger.exception("Embedding error")
        raise ToolError("The embedding service failed, so the query can't be searched") from e
    return [
        Chunk(
            chunk_id=c.chunk_id,
            record_id=c.record_id,
            title=c.title,
            text=c.text,
            score=c.score,
        )
        for c in chunks
    ]
