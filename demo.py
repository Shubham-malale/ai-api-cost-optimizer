"""Simulate a rate limit with dummy data and render a disposable report."""
import argparse
import csv
import tempfile
from pathlib import Path
from urllib.error import HTTPError
from optimizer import chat
from dashboard import dashboard


def mock(route, *args):
    if route["provider"] == "groq":
        raise HTTPError("demo", 429, "limit", {"Retry-After": "60"}, None)
    return {
        "choices": [{"message": {"content": "Example reply"}}],
        "usage": {"prompt_tokens": 1100, "completion_tokens": 210},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="demo-report.html", type=Path)
    args = parser.parse_args(argv)
    with open("rates.csv", encoding="utf-8-sig", newline="") as source:
        routes = list(csv.DictReader(source))
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "demo.db"
        print(chat(routes, [{"role": "user", "content": "Hello"}], 1200, 400, 1, db, mock))
        with open(args.output, "x", encoding="utf-8") as output:
            output.write("\n".join(dashboard(db)))
    print(f"Open {args.output}. All prices and responses are simulated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
