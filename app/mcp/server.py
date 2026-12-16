"""MCP server letting agents search the document chunks (vector + BM25) and read around them.

Speaks MCP over stdio, so stdout carries the protocol: log to stderr, never print().
Run it with `make mcp`, which loads the DB and embedding settings from .env.

To add a tool, write it as a function in its own directory under `tools/` and register it here.
"""

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp.tools.get_neighboring_chunks.get_neighboring_chunks import get_neighboring_chunks
from app.mcp.tools.search_chunks.search_chunks import search_chunks

mcp = MCPServer(
    "cern-rag",
    instructions=(
        "Searches the text of CMS Physics Analysis Summaries (CERN). "
        "Use search_chunks to find passages that answer a physics question, then "
        "get_neighboring_chunks to read the text around a passage that is cut short."
    ),
)

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)

mcp.tool(annotations=READ_ONLY)(search_chunks)
mcp.tool(annotations=READ_ONLY)(get_neighboring_chunks)


if __name__ == "__main__":
    mcp.run()
