from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from psycopg2.extras import RealDictCursor

from agent.db import get_conn


@dataclass
class ToolResult:
    ok: bool
    data: Any = None
    error: Optional[str] = None


def list_tables() -> ToolResult:
    sql = """
    SELECT table_schema, table_name
    FROM information_schema.tables
    WHERE table_type='BASE TABLE'
      AND table_schema NOT IN ('pg_catalog', 'information_schema')
    ORDER BY table_schema, table_name;
    """
    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql)
                return ToolResult(ok=True, data=cur.fetchall())
    except Exception as e:
        return ToolResult(ok=False, error=str(e))


def describe_table(schema: str, table: str) -> ToolResult:
    sql = """
    SELECT
      ordinal_position,
      column_name,
      data_type,
      is_nullable
    FROM information_schema.columns
    WHERE table_schema = %s AND table_name = %s
    ORDER BY ordinal_position;
    """
    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, (schema, table))
                rows = cur.fetchall()
                if not rows:
                    return ToolResult(ok=False, error="Table not found or has no columns.")
                return ToolResult(ok=True, data=rows)
    except Exception as e:
        return ToolResult(ok=False, error=str(e))


def sample_rows(schema: str, table: str, n: int = 5) -> ToolResult:
    n = max(1, min(int(n), 20))
    sql = f'SELECT * FROM "{schema}"."{table}" LIMIT {n};'
    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql)
                return ToolResult(ok=True, data=cur.fetchall())
    except Exception as e:
        return ToolResult(ok=False, error=str(e))


def run_sql_select(sql: str, row_limit: int = 200) -> ToolResult:
    sql_stripped = sql.strip().rstrip(";")
    if not sql_stripped.lower().startswith("select"):
        return ToolResult(ok=False, error="Only SELECT statements are allowed for now.")

    # enforce LIMIT if missing
    if " limit " not in sql_stripped.lower():
        sql_stripped = f"{sql_stripped} LIMIT {row_limit}"

    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql_stripped)
                return ToolResult(ok=True, data=cur.fetchall())
    except Exception as e:
        return ToolResult(ok=False, error=str(e))
