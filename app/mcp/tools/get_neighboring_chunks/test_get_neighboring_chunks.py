from collections.abc import Callable
from unittest.mock import MagicMock

import pytest
from mcp.types import CallToolResult

from app.mcp.tools.get_neighboring_chunks import get_neighboring_chunks


@pytest.fixture
def query(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace run_query with a mock returning chunk 11 (position 0) and its two neighbours."""
    rows = [(10 + i, 2, "A paper", f"text {i}", i - 1) for i in range(3)]
    query = MagicMock(return_value=rows)
    monkeypatch.setattr(get_neighboring_chunks, "run_query", query)
    return query


def test_neighbors_exclude_the_requested_chunk(
    conn: MagicMock, query: MagicMock, call_tool: Callable[..., CallToolResult]
):
    result = call_tool("get_neighboring_chunks", chunk_id=11)

    assert not result.is_error
    assert result.structured_content == {
        "result": [
            {
                "chunk_id": 10,
                "record_id": 2,
                "title": "A paper",
                "text": "text 0",
                "position": -1,
            },
            {"chunk_id": 12, "record_id": 2, "title": "A paper", "text": "text 2", "position": 1},
        ]
    }
    query.assert_called_once_with(
        conn, "get_neighboring_chunks", {"chunk_id": 11, "before": 2, "after": 2}
    )
    conn.close.assert_called_once()


def test_neighbors_of_unknown_chunk_is_an_error(
    conn: MagicMock, query: MagicMock, call_tool_error: Callable[..., str]
):
    query.return_value = []
    assert "no chunk with id 99" in call_tool_error("get_neighboring_chunks", chunk_id=99)
    conn.close.assert_called_once()


@pytest.mark.parametrize("arguments", [{"before": -1}, {"before": 6}, {"after": -1}, {"after": 6}])
def test_neighbors_rejects_out_of_range_counts(
    conn: MagicMock,
    query: MagicMock,
    arguments: dict[str, int],
    call_tool: Callable[..., CallToolResult],
):
    assert call_tool("get_neighboring_chunks", chunk_id=11, **arguments).is_error
    query.assert_not_called()


def test_database_outage_is_reported(db_down: None, call_tool_error: Callable[..., str]):
    message = call_tool_error("get_neighboring_chunks", chunk_id=11)
    assert "database is unavailable" in message
    assert "host x" not in message
