from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import pytest
from mcp.types import CallToolResult

from app.mcp.tools.search_chunks import search_chunks
from app.retrievers.registry import build_retriever
from app.retrievers.types import RetrievedChunk

CHUNK = RetrievedChunk(chunk_id=1, record_id=2, text="some text", title="A paper", score=0.03)


@pytest.fixture
def build(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace build_retriever with a mock whose retriever returns CHUNK."""
    build = MagicMock()
    build.return_value.return_value = [CHUNK]
    monkeypatch.setattr(search_chunks, "build_retriever", build)
    return build


def test_returns_chunks_from_hybrid_retriever(
    conn: MagicMock, build: MagicMock, call_tool: Callable[..., CallToolResult]
):
    result = call_tool("search_chunks", query="top quark mass", k=3)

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
def test_rejects_bad_arguments(
    conn: MagicMock,
    build: MagicMock,
    arguments: dict[str, Any],
    call_tool: Callable[..., CallToolResult],
):
    assert call_tool("search_chunks", **arguments).is_error
    build.assert_not_called()


def test_database_outage_is_reported(db_down: None, call_tool_error: Callable[..., str]):
    message = call_tool_error("search_chunks", query="q")
    assert "database is unavailable" in message
    assert "host x" not in message


def test_connection_closed_when_retrieval_fails(
    conn: MagicMock, build: MagicMock, call_tool_error: Callable[..., str]
):
    build.return_value.side_effect = RuntimeError("boom")
    assert "boom" not in call_tool_error("search_chunks", query="q")
    conn.close.assert_called_once()


def test_building_the_retriever_leaves_stdout_alone(capsys: pytest.CaptureFixture[str]):
    # Over stdio, anything printed would corrupt the protocol stream.
    build_retriever("hybrid", {"k": 5})
    assert capsys.readouterr().out == ""
