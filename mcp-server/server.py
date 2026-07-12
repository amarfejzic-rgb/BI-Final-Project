"""
bi-warehouse — custom MCP server for the Olist BI data warehouse (IT 501 Final Project).

WHY a custom server instead of only the generic postgres extension?
  1. SAFETY: every query runs inside a READ ONLY transaction *and* is keyword-screened,
     so the agent physically cannot mutate the warehouse while doing analysis.
  2. BUSINESS SEMANTICS: it exposes the project's metric definitions and star-schema
     map as first-class tools, so the agent answers using the project's own vocabulary.
  3. ERGONOMICS: describe_table returns columns + primary key + foreign keys in one
     call, so the agent joins facts to dimensions correctly instead of guessing.

Transport: stdio (Gemini CLI launches it per .gemini/settings.json).
Connection: DATABASE_URL from .env (Supabase session pooler).
Run standalone for a smoke test:  python mcp-server/server.py
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from fastmcp import FastMCP

# This file lives in mcp-server/, so the repo root (and .env) is one level up.
REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env")

mcp = FastMCP("bi-warehouse")

MAX_ROWS = 500  # hard cap on rows ever returned to the agent

# Belt-and-suspenders keyword screen (the READ ONLY transaction is the real guarantee).
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|"
    r"copy|vacuum|reindex|call|merge)\b",
    re.IGNORECASE,
)
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# Mirrors GEMINI.md so the agent can fetch project semantics over MCP.
_SCHEMA_OVERVIEW = """\
Star schema (Olist e-commerce data warehouse on Supabase PostgreSQL):
  Facts:
    fact_order_items  — grain: one row per order item (price, freight_value, FKs to order/product/seller/date)
    fact_payments     — grain: one row per order payment (type, installments, value)
  Dimensions:
    dim_customer, dim_seller, dim_product, dim_date,
    dim_geolocation, dim_order_status, dim_order_reviews
Always confirm live column names with describe_table before writing SQL."""

_METRIC_DEFINITIONS = """\
Revenue            = SUM(price + freight_value) over delivered order items, unless stated otherwise.
AOV                = revenue / COUNT(DISTINCT orders).
On-time delivery % = delivered on/before order_estimated_delivery_date / delivered orders.
Repeat-customer %  = customers with >1 order / all customers (use customer_unique_id)."""


def _connect():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set — fill it into .env (Supabase session pooler URL).")
    return psycopg2.connect(url)


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", " ", sql)                  # line comments
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)  # block comments
    return sql.strip()


@mcp.tool
def get_schema_overview() -> dict:
    """Return the star-schema map and the project's business metric definitions.

    Call this first when unsure how tables relate or what a business term means.
    """
    return {"schema": _SCHEMA_OVERVIEW, "metrics": _METRIC_DEFINITIONS}


@mcp.tool
def list_tables() -> dict:
    """List all base tables in the public schema with their row-count estimates."""
    sql = """
        SELECT c.relname AS table_name,
               COALESCE(s.n_live_tup, 0) AS approx_rows
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid
        WHERE n.nspname = 'public' AND c.relkind = 'r'
        ORDER BY c.relname;
    """
    try:
        conn = _connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql)
            rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return {"table_count": len(rows), "tables": rows}
    except Exception as e:  # noqa: BLE001 — surface the DB error to the agent
        return {"error": str(e)}


@mcp.tool
def describe_table(table_name: str) -> dict:
    """Return columns (name, type, nullable), the primary key, and foreign keys for a table."""
    if not _IDENT.fullmatch(table_name or ""):
        return {"error": "Invalid table name."}
    cols_sql = """
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s
        ORDER BY ordinal_position;
    """
    pk_sql = """
        SELECT kcu.column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
        WHERE tc.table_schema = 'public' AND tc.table_name = %s
          AND tc.constraint_type = 'PRIMARY KEY'
        ORDER BY kcu.ordinal_position;
    """
    fk_sql = """
        SELECT kcu.column_name,
               ccu.table_name  AS references_table,
               ccu.column_name AS references_column
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
        JOIN information_schema.constraint_column_usage ccu
          ON tc.constraint_name = ccu.constraint_name AND tc.table_schema = ccu.table_schema
        WHERE tc.table_schema = 'public' AND tc.table_name = %s
          AND tc.constraint_type = 'FOREIGN KEY';
    """
    try:
        conn = _connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(cols_sql, (table_name,))
            columns = [dict(r) for r in cur.fetchall()]
            if not columns:
                conn.close()
                return {"error": f"Table '{table_name}' not found in public schema."}
            cur.execute(pk_sql, (table_name,))
            pk = [r["column_name"] for r in cur.fetchall()]
            cur.execute(fk_sql, (table_name,))
            fks = [dict(r) for r in cur.fetchall()]
        conn.close()
        return {"table": table_name, "columns": columns, "primary_key": pk, "foreign_keys": fks}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


@mcp.tool
def run_sql(query: str, row_limit: int = 100) -> dict:
    """Execute a READ-ONLY query (SELECT/WITH only) and return rows.

    Rejects anything that isn't a single SELECT/WITH statement, screens for
    write/DDL keywords, and runs inside a READ ONLY transaction as a hard
    guarantee. Returns at most MAX_ROWS rows; set row_limit to control the cut.
    """
    cleaned = _strip_comments(query)
    if not cleaned:
        return {"error": "Empty query."}
    if cleaned.rstrip(";").count(";") > 0:
        return {"error": "Only a single statement is allowed."}
    head = cleaned.lstrip("(").lower()
    if not (head.startswith("select") or head.startswith("with")):
        return {"error": "Only SELECT/WITH queries are permitted (this server is read-only)."}
    if _FORBIDDEN.search(cleaned):
        return {"error": "Query contains a write/DDL keyword; this server is read-only."}

    limit = max(1, min(int(row_limit), MAX_ROWS))
    try:
        conn = _connect()
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(cleaned)
            rows = [dict(r) for r in cur.fetchmany(limit)]
        conn.rollback()  # never commit — this is analysis only
        conn.close()
        return {"row_count": len(rows), "rows": rows, "truncated": len(rows) == limit}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


if __name__ == "__main__":
    mcp.run()
