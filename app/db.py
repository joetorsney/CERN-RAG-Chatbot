from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from psycopg2.extensions import connection

from database.connect import get_connection


def get_db() -> Iterator[connection]:
    """Open a connection for the request and close it once the response is sent."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


DbConn = Annotated[connection, Depends(get_db)]
