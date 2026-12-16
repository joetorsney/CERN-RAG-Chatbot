import asyncio
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import psycopg2
import pytest
from mcp import Client
from mcp.types import CallToolResult

from app.mcp import db
from app.mcp.server import mcp


@pytest.fixture
def conn(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace the database connection the tools open with a mock."""
    conn = MagicMock()
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    return conn


@pytest.fixture
def db_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make connecting to the database fail, with "host x" in the error."""
    error = psycopg2.OperationalError("host x")
    monkeypatch.setattr(db, "get_connection", MagicMock(side_effect=error))


@pytest.fixture
def call_tool() -> Callable[..., CallToolResult]:
    """Call a tool by name through an in-memory MCP client."""

    def call(tool: str, **arguments: Any) -> CallToolResult:
        async def _call() -> CallToolResult:
            async with Client(mcp) as client:
                return await client.call_tool(tool, arguments)

        return asyncio.run(_call())

    return call


@pytest.fixture
def call_tool_error(call_tool: Callable[..., CallToolResult]) -> Callable[..., str]:
    """Call a tool that should fail, and return the error text the agent sees."""

    def call(tool: str, **arguments: Any) -> str:
        result = call_tool(tool, **arguments)
        assert result.is_error
        return result.content[0].text  # type: ignore[union-attr]

    return call
