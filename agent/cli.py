import json
import sys
from agent.db import health_check


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m agent.cli health")
        return 1

    cmd = sys.argv[1]
    if cmd == "health":
        print(json.dumps(health_check(), indent=2))
        return 0

    print(f"Unknown command: {cmd}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
