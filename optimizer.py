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
from decimal import Decimal

ENDPOINTS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}


def number(raw):
    value = Decimal(str(raw))
    if not value.is_finite() or value < 0:
        raise ValueError("Expected a nonnegative finite rate or budget")
    return value


def plan(routes, inputs, outputs):
    """Return a stable cheapest-first ordering with exact decimal costs."""
    if any(type(n) is not int or n < 0 for n in (inputs, outputs)):
        raise ValueError("Token counts must be nonnegative integers")
    results = []
    seen = set()
    for r in routes:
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
    conn = sqlite3.connect(db, timeout=10)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS attempts(day TEXT, provider TEXT, model TEXT, usd TEXT, until REAL, state TEXT)")
        for cost, r in plan(routes, input_estimate, max_output):
            name, model = r["provider"], r["model"]
            if transport is send and not os.getenv(name.upper()+"_API_KEY"):
                continue
            limit = int(r["daily_requests"])
            day = datetime.now(timezone.utc).date().isoformat()
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                used = sum(Decimal(row[0]) for row in conn.execute("SELECT usd FROM attempts WHERE day=?", (day,)))
                count = conn.execute("SELECT count(*) FROM attempts WHERE day=? AND provider=?", (day,name)).fetchone()[0]
                until = conn.execute("SELECT max(until) FROM attempts WHERE provider=?", (name,)).fetchone()[0]
                if used + cost > cap or count >= limit or (until or 0) > time.time():
                    continue
                rid = conn.execute("INSERT INTO attempts VALUES(?,?,?,?,0,'reserved')",
                                   (day, name, model, str(cost))).lastrowid
            try:
                data = transport(r, messages, max_output)
                answer = data["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                exc.close()
                delay = 0
                if exc.code == 429:
                    raw = (exc.headers or {}).get("Retry-After","")
                    delay = int(raw) if raw.isdigit() and len(raw)<9 else 60
                with conn:
                    conn.execute("UPDATE attempts SET until=?, state=? WHERE rowid=?",
                                 (time.time()+delay, str(exc.code),rid))
                if exc.code in (429,500,502,503,504):
                    continue
                raise
            usage = data.get("usage") or {}
            actual = cost
            if "prompt_tokens" in usage and "completion_tokens" in usage:
                actual = plan([r],usage["prompt_tokens"],usage["completion_tokens"])[0][0]
            with conn:
                conn.execute("UPDATE attempts SET usd=?,state='ok' WHERE rowid=?",(str(actual),rid))
            return {"provider":name,"model":model,"text":answer,"estimated_usd":str(actual)}
        raise RuntimeError("No eligible route. Check keys, quotas, cooldowns and estimated budget.")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Offline comparison. No API calls.")
    parser.add_argument("rates", nargs="?", default="rates.csv")
    parser.add_argument("--input", type=int, default=1200)
    parser.add_argument("--output", type=int, default=400)
    parser.add_argument("--requests", type=int, default=1000)
    args = parser.parse_args()
    if args.requests <= 0:
        parser.error("requests must be positive")
    with open(args.rates, encoding="utf-8-sig", newline="") as f:
        for price, route in plan(csv.DictReader(f), args.input, args.output):
            print(f"{route['provider']:12} {route['model']:24} USD {price*args.requests:.6f} for {args.requests} requests")
