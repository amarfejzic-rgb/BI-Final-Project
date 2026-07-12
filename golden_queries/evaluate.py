"""
Golden-query evaluation harness.

For each query in golden_queries.yaml that has an `expected_sql`, this runs the SQL
against the warehouse (read-only) and checks the live result against the stored
`expected_result`. Reports per-query PASS/FAIL and an overall pass rate.

Use it after Phase 3 has filled in expected_sql / expected_result:
    python golden_queries/evaluate.py

Comparison is order-insensitive (rows are sorted and stringified), so a correct query
that returns rows in a different order still passes.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
YAML_PATH = Path(__file__).resolve().parent / "golden_queries.yaml"


def normalize(rows) -> list:
    """Turn a result set into an order-insensitive, type-insensitive comparable form."""
    out = []
    for r in rows or []:
        if isinstance(r, dict):
            out.append(tuple(str(r[k]) for k in sorted(r.keys())))
        elif isinstance(r, (list, tuple)):
            out.append(tuple(str(v) for v in r))
        else:
            out.append((str(r),))
    return sorted(out)


def run(sql: str) -> list:
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    conn.set_session(readonly=True)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql)
        rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def main() -> None:
    if "DATABASE_URL" not in os.environ:
        sys.exit("DATABASE_URL is not set — fill it into .env first.")

    data = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8")) or {}
    queries = data.get("queries", [])

    evaluated = passed = skipped = 0
    for q in queries:
        qid = q.get("id", "?")
        sql = q.get("expected_sql")
        expected = q.get("expected_result")

        if not sql:
            print(f"[SKIP] {qid}: no expected_sql yet")
            skipped += 1
            continue

        try:
            live = run(sql)
        except Exception as e:  # noqa: BLE001
            print(f"[FAIL] {qid}: SQL error: {e}")
            evaluated += 1
            continue

        evaluated += 1
        if expected is None:
            print(f"[----] {qid}: ran OK ({len(live)} rows) but no expected_result stored to compare")
            continue

        if normalize(live) == normalize(expected):
            print(f"[PASS] {qid}")
            passed += 1
        else:
            print(f"[FAIL] {qid}: mismatch (live {len(live)} rows vs expected {len(expected)} rows)")

    print("-" * 44)
    print(f"Evaluated: {evaluated}   Passed: {passed}   Skipped (no SQL): {skipped}")
    if evaluated:
        print(f"Pass rate: {passed}/{evaluated} = {100 * passed / evaluated:.0f}%")
    sys.exit(0 if evaluated and passed == evaluated else 1)


if __name__ == "__main__":
    main()
