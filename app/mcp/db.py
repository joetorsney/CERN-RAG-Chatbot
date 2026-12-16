import logging
from collections.abc import Iterator
from contextlib import closing, contextmanager

import psycopg2
from mcp.server.mcpserver.exceptions import ToolError
from psycopg2.extensions import connection

from database.connect import get_connection

logger = logging.getLogger(__name__)


@contextmanager
def tool_db() -> Iterator[connection]:
    """Open a connection for one tool call, telling the agent if the database is down.

    Exceptions other than ToolError reach the agent only as a generic error.
    """
    try:
        with closing(get_connection()) as conn:
            yield conn
    except psycopg2.OperationalError as e:
        logger.exception("Database error")
        raise ToolError("The chunk database is unavailable") from e
