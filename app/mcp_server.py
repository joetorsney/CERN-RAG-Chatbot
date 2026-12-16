"""MCP server giving agents hybrid (vector + BM25) search over the document chunks.

Speaks MCP over stdio, so stdout carries the protocol: log to stderr, never print().
Run it with `make mcp`, which loads the DB and embedding settings from .env.
"""

import logging
from contextlib import closing
from typing import Annotated

import psycopg2
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from openai import OpenAIError
from pydantic import BaseModel, Field

from app.retrievers.registry import build_retriever
from database.connect import get_connection

logger = logging.getLogger(__name__)

mcp = MCPServer(
    "cern-rag",
    instructions=(
        "Searches the text of CMS Physics Analysis Summaries (CERN). "
        "Use search_chunks to find passages that answer a physics question."
    ),
)


class Chunk(BaseModel):
    chunk_id: int
    record_id: int = Field(description="CDS record id of the paper the chunk comes from")
    title: str | None = Field(description="Title of the paper")
    text: str
    score: float = Field(
        description="Rank fusion score: orders the results of one search, not a confidence"
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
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
    """
    retrieve = build_retriever("hybrid", {"k": k})
    # Other exceptions reach the agent only as a generic error, so name the likely outages.
    try:
        with closing(get_connection()) as conn:
            chunks = retrieve(conn, query)
    except psycopg2.OperationalError as e:
        logger.exception("Database error")
        raise ToolError("The chunk database is unavailable") from e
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


if __name__ == "__main__":
    mcp.run()
