from pathlib import Path

QUERIES_DIR = Path(__file__).parent / "queries"


def to_pgvector(embedding: list[float]) -> str:
    """Format an embedding as a pgvector literal, for a `%s::vector` query param."""
    return "[" + ",".join(str(v) for v in embedding) + "]"


def run_query(conn, name, params=None):
    sql = (QUERIES_DIR / f"{name}.sql").read_text()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        if cur.description:
            return cur.fetchall()
