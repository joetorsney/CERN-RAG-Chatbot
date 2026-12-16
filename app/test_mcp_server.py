import asyncio
from typing import Any
from unittest.mock import MagicMock

import psycopg2
import pytest
from mcp import Client
from mcp.types import CallToolResult

from app import mcp_server
from app.retrievers.types import RetrievedChunk

CHUNK = RetrievedChunk(chunk_id=1, record_id=2, text="some text", title="A paper", score=0.03)


@pytest.fixture
def conn(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    conn = MagicMock()
    monkeypatch.setattr(mcp_server, "get_connection", lambda: conn)
    return conn


@pytest.fixture
def build(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace build_retriever with a mock whose retriever returns CHUNK."""
    build = MagicMock()
    build.return_value.return_value = [CHUNK]
    monkeypatch.setattr(mcp_server, "build_retriever", build)
    return build


def call(**arguments: Any) -> CallToolResult:
    async def _call() -> CallToolResult:
        async with Client(mcp_server.mcp) as client:
            return await client.call_tool("search_chunks", arguments)

    return asyncio.run(_call())


def error_text(result: CallToolResult) -> str:
    assert result.is_error
    return result.content[0].text  # type: ignore[union-attr]


def test_returns_chunks_from_hybrid_retriever(conn: MagicMock, build: MagicMock):
    result = call(query="top quark mass", k=3)

    assert not result.is_error
    assert result.structured_content == {
        "result": [
            {
                "chunk_id": 1,
                "record_id": 2,
                "title": "A paper",
                "text": "some text",
                "score": 0.03,
            }
        ]
    }
    build.assert_called_once_with("hybrid", {"k": 3})
    build.return_value.assert_called_once_with(conn, "top quark mass")
    conn.close.assert_called_once()


@pytest.mark.parametrize(
    "arguments", [{"query": ""}, {"query": "q", "k": 0}, {"query": "q", "k": 51}]
)
def test_rejects_bad_arguments(conn: MagicMock, build: MagicMock, arguments: dict[str, Any]):
    assert call(**arguments).is_error
    build.assert_not_called()


def test_database_outage_is_reported(monkeypatch: pytest.MonkeyPatch, build: MagicMock):
    monkeypatch.setattr(
        mcp_server, "get_connection", MagicMock(side_effect=psycopg2.OperationalError("host x"))
    )
    message = error_text(call(query="q"))
    assert "database is unavailable" in message
    assert "host x" not in message


def test_connection_closed_when_retrieval_fails(conn: MagicMock, build: MagicMock):
    build.return_value.side_effect = RuntimeError("boom")
    assert "boom" not in error_text(call(query="q"))
    conn.close.assert_called_once()


def test_building_the_retriever_leaves_stdout_alone(capsys: pytest.CaptureFixture[str]):
    # Over stdio, anything printed would corrupt the protocol stream.
    mcp_server.build_retriever("hybrid", {"k": 5})
    assert capsys.readouterr().out == ""
