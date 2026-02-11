import psycopg2
from agent.config import get_settings


def get_conn():
    return psycopg2.connect(get_settings().database_url)


def health_check() -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
            cur.execute("SELECT version();")
            version = cur.fetchone()[0]
    return {"ok": True, "postgres_version": version}
