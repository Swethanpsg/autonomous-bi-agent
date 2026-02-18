import json
import sys

from agent.db import health_check
from agent.tools_db import describe_table, list_tables, run_sql_select, sample_rows
from agent.investigate import investigate_ios_checkout_drop
from agent.ai_agent import run_ai_incident_commander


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
            "  python -m agent.cli sql \"<SELECT ...>\"\n"
            "  python -m agent.cli investigate\n"
            "  python -m agent.cli ai \"<question>\""
        )
        return 1

    cmd = sys.argv[1]
    if cmd in ("commander", "incident", "ic"):
        cmd = "ai"
    if cmd in ("commander", "incident", "ic"):
        cmd = "ai"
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

    if cmd == "ai":
        question = sys.argv[2]
        res = run_ai_incident_commander(question)

        # Always save full output
        import os
        os.makedirs("out", exist_ok=True)
        with open("out/last_incident.json", "w") as f:
            json.dump(res, f, indent=2, default=str)

        if not res.get("ok"):
            print("AI execution failed.")
            _print(res)
            return 1

        r = res.get("result") or {}

        print("\n=== INCIDENT REPORT ===")
        print(f"Model: {res.get('model')}")
        print(f"Classification: {r.get('classification')} | Confidence: {r.get('confidence')}")
        print(f"\nSummary:\n{r.get('summary')}\n")

        print("Top Reasons:")
        for i, w in enumerate((r.get("why") or [])[:4], 1):
            print(f"  {i}. {w}")

        print("\nNext Actions:")
        for i, a in enumerate((r.get("next_actions") or [])[:4], 1):
            print(f"  {i}. {a}")

        print("\nFull JSON saved to: out/last_incident.json\n")

        return 0

    
        
    print(f"Unknown command: {cmd}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
