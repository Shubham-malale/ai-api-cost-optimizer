"""Local token cost planner and opt-in chat completion router. Python 3.10+."""
import argparse
import csv
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime

ENDPOINTS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}


def number(raw):
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        raise ValueError("Invalid rate or budget") from None
    if not value.is_finite() or value < 0:
        raise ValueError("Expected a nonnegative finite rate or budget")
    return value


MAX_RETRY_SECONDS = 86400


def retry_seconds(value, now):
    """Accept delta-seconds or HTTP dates, capped at 24 hours."""
    raw = str(value).strip()
    if raw.isascii() and raw.isdigit():
        trimmed = raw.lstrip("0") or "0"
        return MAX_RETRY_SECONDS if len(trimmed) > 10 else min(int(trimmed), MAX_RETRY_SECONDS)
    try:
        when = parsedate_to_datetime(raw)
        if when.tzinfo is not None:
            return min(max(0, when.timestamp() - now), MAX_RETRY_SECONDS)
    except (ValueError, TypeError, OverflowError, OSError):
        pass
    return 60


def quotas(ranked):
    """One provider must have one quota, regardless of the selected model."""
    caps = {}
    for _, route in ranked:
        name = route["provider"]
        raw = str(route.get("daily_requests", "")).strip()
        if not raw.isascii() or not raw.isdigit():
            raise ValueError("daily_requests must be a nonnegative integer")
        if caps.setdefault(name, int(raw)) != int(raw):
            raise ValueError("Conflicting daily_requests for " + name)
    return caps


def plan(routes, inputs, outputs):
    """Return a stable cheapest-first ordering with exact decimal costs."""
    if any(type(n) is not int or n < 0 for n in (inputs, outputs)):
        raise ValueError("Token counts must be nonnegative integers")
    results = []
    seen = set()
    for r in routes:
        if not isinstance(r.get("model"), str):
            raise ValueError("Missing model identifier")
        key = (r["provider"], r["model"])
        if key in seen or key[0] not in ENDPOINTS or not key[1].strip():
            raise ValueError("Unknown or duplicate route")
        seen.add(key)
        cost = (number(r["input_usd_m"]) * inputs + number(r["output_usd_m"]) * outputs) / 1000000
        results.append((cost, r))
    return sorted(results, key=lambda pair: pair[0])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def send(route, messages, output_limit):
    provider = route["provider"]
    key = os.environ[provider.upper() + "_API_KEY"]
    payload = {"messages": messages, "model": route["model"]}
    payload["max_completion_tokens" if provider == "openai" else "max_tokens"] = output_limit
    request = urllib.request.Request(ENDPOINTS[provider], json.dumps(payload).encode(),
                                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
        return json.load(response)


def chat(routes, messages, input_estimate, max_output, daily_usd, db="usage.sqlite3", transport=send):
    """Only pass approved routes. Every attempt reserves a UTC-day quota slot."""
    if max_output <= 0 or input_estimate <= 0:
        raise ValueError("Provide positive input and output token estimates")
    cap = number(daily_usd)
    ranked = plan(routes, input_estimate, max_output)
    limits = quotas(ranked)
    conn = sqlite3.connect(db, timeout=10)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE IF NOT EXISTS attempts(day TEXT, provider TEXT, model TEXT, usd TEXT, until REAL, state TEXT)")
        conn.execute("CREATE INDEX IF NOT EXISTS by_day ON attempts(day,provider)")
        conn.execute("CREATE INDEX IF NOT EXISTS by_cooldown ON attempts(provider,until)")
        for cost, r in ranked:
            name, model = r["provider"], r["model"]
            if transport is send and not os.getenv(name.upper()+"_API_KEY"):
                continue
            limit = limits[name]
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                day = datetime.now(timezone.utc).date().isoformat()
                used = sum(
                    (Decimal(row[0]) for row in conn.execute("SELECT usd FROM attempts WHERE day=?", (day,))),
                    Decimal(0),
                )
                count = conn.execute("SELECT count(*) FROM attempts WHERE day=? AND provider=?", (day,name)).fetchone()[0]
                until = conn.execute("SELECT max(until) FROM attempts WHERE provider=?", (name,)).fetchone()[0]
                if used + cost > cap or count >= limit or (until or 0) > time.time():
                    continue
                rid = conn.execute("INSERT INTO attempts VALUES(?,?,?,?,0,'reserved')",
                                   (day, name, model, str(cost))).lastrowid
            try:
                data = transport(r, messages, max_output)
                answer = data["choices"][0]["message"]["content"]
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError("Expected nonempty text in the chat response")
            except urllib.error.HTTPError as exc:
                exc.close()
                delay = 0
                raw = (exc.headers or {}).get("Retry-After", "")
                if exc.code == 429 or (exc.code == 503 and raw):
                    delay = retry_seconds(raw, time.time())
                with conn:
                    conn.execute("UPDATE attempts SET until=?, state=? WHERE rowid=?",
                                 (time.time()+delay, str(exc.code),rid))
                if exc.code in (429,500,502,503,504):
                    continue
                raise
            except Exception:
                # Avoid automatic retries for ambiguous outcomes (possible double billing).
                with conn:
                    conn.execute("UPDATE attempts SET state='unconfirmed' WHERE rowid=?", (rid,))
                raise
            usage = data.get("usage") or {}
            actual = cost
            if isinstance(usage, dict) and all(
                type(usage.get(k)) is int and usage[k] >= 0
                for k in ("prompt_tokens", "completion_tokens")
            ) and usage["prompt_tokens"] > 0:
                actual = plan([r],usage["prompt_tokens"],usage["completion_tokens"])[0][0]
            with conn:
                conn.execute("UPDATE attempts SET usd=?,state='ok' WHERE rowid=?",(str(actual),rid))
            return {"provider":name,"model":model,"text":answer,"estimated_usd":str(actual)}
        raise RuntimeError("No eligible route. Check keys, quotas, cooldowns and estimated budget.")
    finally:
        conn.close()


# Installed console scripts have no checkout. test_first_run.py compares this
# built-in example with the repository fixture.
_SAMPLE = """provider,model,input_usd_m,output_usd_m,daily_requests
openai,demo-a,1,3,100
groq,demo-b,0.4,1,50
gemini,demo-c,0.6,2,100
openrouter,demo-d,0.3,1.5,40
"""


def read_rates(path=None):
    """Prefer an explicit CSV, then a local rates.csv, then fictional examples."""
    try:
        with open("rates.csv" if path is None else path, encoding="utf-8-sig", newline="") as src:
            return list(csv.DictReader(src, strict=True)), "file"
    except FileNotFoundError:
        if path is not None or os.path.lexists("rates.csv"):
            raise
        return list(csv.DictReader(_SAMPLE.splitlines(), strict=True)), "sample"


def forecast(rows, path, budget=None, *, days=1, sample=False):
    """Generate a standalone, escaped price comparison without calling providers."""
    from html import escape
    from pathlib import Path
    estimates = [Decimal(row.get("period_usd", row["total_usd"])) for row in rows]
    peak = max(estimates) or Decimal(1)
    limit = "No daily cap supplied" if budget is None else f"Daily budget: USD {budget}"
    span = "1 day" if days == 1 else f"{days} days"
    source = "Built-in fictional rates" if sample else "Rates from CSV"
    page = [
        '<!doctype html><html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>Route cost comparison</title><style>',
        'body{font:16px/1.6 system-ui;color:#153940;background:#f1f6f4;max-width:900px;margin:6% auto;padding:0 18px}',
        'article{padding:20px;background:white;margin:15px 0;border-radius:12px;overflow-wrap:anywhere}',
        'b{font-size:21px}small{display:block;color:#43615b}i{display:block;background:#148071;height:7px;border-radius:4px;margin-top:9px}',
        '</style><h1>Route cost comparison</h1>',
        f'<p>{rows[0]["requests"]} requests per day per route · {span} · {limit}</p>',
        f'<p>{source}. Estimates assume the full workload each day, even when a route falls short. No API calls.</p>',
    ]
    for row, cost in zip(rows, estimates):
        status = "Quota not evaluated"
        if "shortfall" in row:
            status = f'Capacity {row["capacity_per_day"]}/day · Shortfall {row["shortfall"]}/day'
        daily = f'Daily estimate USD {row["total_usd"]} · ' if days > 1 else ""
        name = escape(row["provider"] + " / " + row["model"])
        page.append(f'<article><strong>{name}</strong><br><b>USD {cost:.6f}</b>'
                    f'<small>{daily}{status}</small><i style="width:{100*cost/peak:.3f}%"></i></article>')
    page.append("</html>")
    with Path(path).open("x", encoding="utf-8") as target:
        target.write("\n".join(page))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline comparison. No API calls.")
    parser.add_argument("rates", nargs="?", help="Rates CSV. Defaults to local rates.csv or fictional sample rates.")
    parser.add_argument("--input", type=int, default=1200)
    parser.add_argument("--output", type=int, default=400)
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--days", type=int, default=1, help="Repeat the daily workload for 1 to 366 days")
    parser.add_argument("--forecast", metavar="REPORT.html", help="Save an offline comparison to a new file")
    parser.add_argument("--daily-usd", help="Compare a one-day workload with an estimated USD cap")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    args = parser.parse_args(argv)
    if args.requests <= 0:
        parser.error("requests must be positive")
    if not 1 <= args.days <= 366:
        parser.error("days must be between 1 and 366")
    try:
        routes, source = read_rates(args.rates)
        ranked = plan(routes, args.input, args.output)
        if not ranked:
            parser.error("No rates found")
        limits = quotas(ranked)
        budget = number(args.daily_usd) if args.daily_usd is not None else None
        fits = False
        if source == "sample" and not args.json:
            print("Using fictional sample rates. Pass a rates CSV for your own estimates.")
        rows = []
        for price, route in ranked:
            total = price * args.requests
            entry = {
                "provider": route["provider"],
                "model": route["model"],
                "usd_per_request": f"{price:.6f}",
                "total_usd": f"{total:.6f}",
                "requests": args.requests,
            }
            suffix = ""
            if args.days > 1:
                entry["period_usd"] = f"{total * args.days:.6f}"
                suffix = f" daily | USD {entry['period_usd']} for {args.days} days"
            if budget is not None:
                count = limits[route["provider"]]
                if price:
                    count = min(count, int(budget // price))
                fits |= count >= args.requests
                shortfall = max(0, args.requests - count)
                entry["capacity_per_day"] = count
                entry["shortfall"] = shortfall
                suffix += f" | capacity {count}/day | shortfall {shortfall}/day"
            rows.append(entry)
            if not args.json:
                print(f"{route['provider']:12} {route['model']:24} USD {total:.6f} for {args.requests} requests{suffix}")
        if args.forecast:
            forecast(rows, args.forecast, budget, days=args.days, sample=source == "sample")
        if args.json:
            payload = {
                "rate_source": source,
                "days": args.days,
                "input_tokens": args.input,
                "output_tokens": args.output,
                "requests": args.requests,
                "routes": rows,
            }
            if budget is not None:
                payload["daily_usd"] = str(budget)
                payload["fits"] = fits
            print(json.dumps(payload, indent=2))
        if budget is not None and not fits:
            return 1
        return 0
    except (OSError, KeyError, ValueError, InvalidOperation, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
