"""Build a local HTML report from the router's usage log."""
import argparse
import html
import sqlite3
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


def dashboard(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    rows = defaultdict(lambda: [0, 0, Decimal(0)])
    try:
        for day, provider, model, usd, state in db.execute(
            "SELECT day,provider,model,usd,state FROM attempts"
        ):
            values = rows[(day, provider, model)]
            values[0] += 1
            values[1] += state == "ok"
            values[2] += Decimal(usd)
    finally:
        db.close()
    peak = max([v[2] for v in rows.values()] + [Decimal("0.000001")])
    yield """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>AI spend report</title>
    <style>body{font:16px/1.6 system-ui;background:#f3f7f7;color:#093235;margin:6% auto;max-width:980px;padding:0 16px}
    main{overflow:auto}table{width:100%;text-align:left;background:white;border-collapse:collapse}td,th{padding:14px;border-bottom:1px solid #dae6e6}th{background:#094545;color:white}i{display:block;height:5px;background:#09ad87;border-radius:5px;margin-top:6px}small{letter-spacing:2px;color:#05745e}</style>
    <small>ROUTER / LOCAL USAGE</small><h1>Estimated AI spend</h1><p>UTC dates · Includes reserved estimates for incomplete and unsuccessful attempts.</p><main><table><tr><th>Date<th>Provider<th>Model<th>Attempts<th>OK<th>USD estimate</tr>"""
    for keys, values in sorted(rows.items(), reverse=True):
        cells = "".join("<td>" + html.escape(str(v)) for v in [*keys, *values])
        yield f'<tr>{cells}<i style="width:{100*values[2]/peak:.2f}%"></i></td></tr>'
    yield "</table></main></html>"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", nargs="?", default="usage.sqlite3", type=Path)
    parser.add_argument("--output", default="report.html", type=Path)
    args = parser.parse_args(argv)
    result = "\n".join(dashboard(args.db))
    with open(args.output, "x", encoding="utf-8") as output:
        output.write(result)
    print(f"Open {args.output} locally.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
