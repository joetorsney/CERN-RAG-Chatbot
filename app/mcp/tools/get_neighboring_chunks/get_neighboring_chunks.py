from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from app.mcp.db import tool_db
from database.query import run_query


class NeighboringChunk(BaseModel):
    chunk_id: int
    record_id: int = Field(description="CDS record id of the paper the chunk comes from")
    title: str | None = Field(description="Title of the paper")
    text: str
    position: int = Field(
        description="Place relative to the requested chunk: -1 is just before it, 1 just after"
    )


def get_neighboring_chunks(
    chunk_id: Annotated[int, Field(description="A chunk_id returned by search_chunks")],
    before: Annotated[
        int, Field(ge=0, le=5, description="Number of chunks to return from before it")
    ] = 2,
    after: Annotated[
        int, Field(ge=0, le=5, description="Number of chunks to return from after it")
    ] = 2,
) -> list[NeighboringChunk]:
    """Return the chunks just before and after a chunk in the same paper, in reading order.

    Use it when a passage is cut off, or needs context such as a definition, a table caption or
    the collision energy. The requested chunk itself isn't returned, and there are fewer results
    at the start or end of a paper. Consecutive chunks can overlap slightly. References and
    acknowledgements aren't stored, so the text can skip over them.
    """
    with tool_db() as conn:
        rows = run_query(
            conn,
            "get_neighboring_chunks",
            {"chunk_id": chunk_id, "before": before, "after": after},
        )
    if not rows:
        raise ToolError(f"There is no chunk with id {chunk_id}")
    neighbors = [
        NeighboringChunk(chunk_id=id_, record_id=record_id, title=title, text=text, position=pos)
        for id_, record_id, title, text, pos in rows
    ]
    return [n for n in neighbors if n.position != 0]
