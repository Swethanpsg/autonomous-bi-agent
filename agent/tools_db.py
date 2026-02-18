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


import re

import re

def run_sql_select(sql: str, row_limit: int = 200) -> ToolResult:
    sql_stripped = sql.strip().rstrip(";")

    # Allow read-only queries that start with SELECT or WITH (CTEs)
    first = sql_stripped.lstrip().lower()
    if not (first.startswith("select") or first.startswith("with")):
        return ToolResult(ok=False, error="Only SELECT/CTE statements are allowed for now.")

    # Remove any trailing LIMIT/OFFSET so we never end up with "... LIMIT 10 LIMIT 200"
    sql_stripped = re.sub(r"\s+limit\s+\d+\s*$", "", sql_stripped, flags=re.IGNORECASE)
    sql_stripped = re.sub(r"\s+offset\s+\d+\s*$", "", sql_stripped, flags=re.IGNORECASE)

    # Always enforce our safety limit
    sql_stripped = f"{sql_stripped} LIMIT {row_limit}"

    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql_stripped)
                return ToolResult(ok=True, data=cur.fetchall())
    except Exception as e:
        return ToolResult(ok=False, error=str(e))

# tools_db.py (append)

def run_sql_exec(sql: str, params: Optional[tuple] = None) -> ToolResult:
    """
    Execute safe SQL (DDL + INSERT/UPDATE) with optional params.
    Blocks dangerous operations (DROP DATABASE, DELETE without WHERE, etc.)
    """
    sql_stripped = (sql or "").strip().rstrip(";")
    first = sql_stripped.lstrip().split(None, 1)[0].lower() if sql_stripped else ""

    # Allow only a small safe set
    allowed = {"create", "alter", "insert", "update"}
    if first not in allowed:
        return ToolResult(ok=False, error=f"Only {sorted(allowed)} statements are allowed.")

    # Basic safety blocks
    dangerous = ["drop database", "truncate", "delete from", "drop table"]
    lowered = sql_stripped.lower()
    for d in dangerous:
        if d in lowered:
            return ToolResult(ok=False, error=f"Blocked dangerous statement: {d}")

    # If UPDATE, require WHERE
    if first == "update" and " where " not in lowered:
        return ToolResult(ok=False, error="UPDATE must include WHERE clause.")

    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql_stripped, params)
                conn.commit()
                return ToolResult(ok=True, data={"rowcount": cur.rowcount})
    except Exception as e:
        return ToolResult(ok=False, error=str(e))
