from pathlib import Path

QUERIES_DIR = Path(__file__).parent / "queries"


def run_query(conn, name, params=None):
    sql = (QUERIES_DIR / f"{name}.sql").read_text()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        if cur.description:
            return cur.fetchall()
