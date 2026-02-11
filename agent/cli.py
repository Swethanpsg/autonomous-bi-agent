import json
import sys

from agent.db import health_check
from agent.tools_db import describe_table, list_tables, run_sql_select, sample_rows
from agent.investigate import investigate_ios_checkout_drop


def _print(obj):
    print(json.dumps(obj, indent=2, default=str))


def main():

    if len(sys.argv) < 2:
        print(
            "Usage:\n"
            "  python -m agent.cli health\n"
            "  python -m agent.cli tables\n"
            "  python -m agent.cli describe <schema> <table>\n"
            "  python -m agent.cli sample <schema> <table> [n]\n"
            "  python -m agent.cli sql \"<SELECT ...>\""
        )
        return 1
    cmd = sys.argv[1]

    if cmd == "health":
        _print(health_check())
        return 0

    if cmd == "tables":
        res = list_tables()
        _print(res.__dict__)
        return 0 if res.ok else 1

    if cmd == "describe":
        schema, table = sys.argv[2], sys.argv[3]
        res = describe_table(schema, table)
        _print(res.__dict__)
        return 0 if res.ok else 1

    if cmd == "sample":
        schema, table = sys.argv[2], sys.argv[3]
        n = int(sys.argv[4]) if len(sys.argv) > 4 else 5
        res = sample_rows(schema, table, n)
        _print(res.__dict__)
        return 0 if res.ok else 1

    if cmd == "sql":
        q = sys.argv[2]
        res = run_sql_select(q)
        _print(res.__dict__)
        return 0 if res.ok else 1

    if cmd == "investigate":
        res = investigate_ios_checkout_drop()
        _print(res)
        return 0 if res.get("ok") else 1


    print(f"Unknown command: {cmd}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
