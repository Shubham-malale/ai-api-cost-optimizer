import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from optimizer import chat, main, plan


class RouterTests(unittest.TestCase):
    def setUp(self):
        with open("rates.csv") as source:
            self.routes=list(csv.DictReader(source))
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/"log.db"

    def test_cost(self):
        price,route=plan(self.routes,1200,400)[0]
        self.assertEqual(route["provider"],"groq")
        self.assertEqual(str(price),"0.00088")

    def test_bad_price(self):
        with self.assertRaises(ValueError):
            plan([dict(self.routes[0],input_usd_m="-1")],100,2)

    def test_budget(self):
        with self.assertRaises(RuntimeError):
            chat(self.routes,[],1200,400,0,self.db,self.fail)

    def test_fallback_cooldown(self):
        calls=[]
        def fake(route,*args):
            calls.append(route["provider"])
            if route["provider"]=="groq":
                raise HTTPError("test",429,"limit",{"Retry-After":"120"},None)
            return {"choices":[{"message":{"content":"ok"}}],"usage":{"prompt_tokens":15,"completion_tokens":3}}
        for _ in range(2):
            self.assertEqual(chat(self.routes,[],1200,400,1,self.db,fake)["text"],"ok")
        self.assertEqual(calls,["groq","openrouter","openrouter"])

    def test_cap(self):
        def fake(*args):
            return {"choices":[{"message":{"content":"ok"}}]}
        routes=[dict(self.routes[0],daily_requests=1)]
        chat(routes,[],1,2,1,self.db,fake)
        with self.assertRaises(RuntimeError):
            chat(routes,[],1,2,1,self.db,fake)

    def test_inconsistent_limits_never_send(self):
        routes = [self.routes[0], dict(self.routes[0], model="other", daily_requests=500)]
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            chat(routes, [], 10, 10, 1, self.db, self.fail)

    def test_http_dates(self):
        from optimizer import retry_seconds, MAX_RETRY_SECONDS
        self.assertEqual(retry_seconds("Thu, 01 Jan 1970 00:02:00 GMT", 30), 90)
        self.assertEqual(retry_seconds("invalid", 0), 60)
        self.assertEqual(retry_seconds("0", 0), 0)
        self.assertEqual(retry_seconds("9999999999", 0), MAX_RETRY_SECONDS)
        self.assertEqual(retry_seconds("9" * 20, 0), MAX_RETRY_SECONDS)
        self.assertEqual(retry_seconds("Thu, 01 Jan 2099 00:00:00 GMT", 0), MAX_RETRY_SECONDS)

    def test_dashboard_valid_table_cell(self):
        from dashboard import dashboard
        def fake(*args):
            return {"choices":[{"message":{"content":"ok"}}]}
        chat(self.routes, [], 1200, 400, 1, self.db, fake)
        html_out = "\n".join(dashboard(self.db))
        self.assertIn("<i style=", html_out)
        self.assertIn("</i></td></tr>", html_out)

    def test_cli_json_output(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--input", "1200", "--output", "400", "--requests", "1000", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["requests"], 1000)
        self.assertEqual(data["routes"][0]["provider"], "groq")
        self.assertEqual(data["routes"][0]["total_usd"], "0.880000")
        self.assertNotIn("fits", data)

        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            code2 = main(["--daily-usd", "1", "--requests", "70", "--json"])
        self.assertEqual(code2, 0)
        data2 = json.loads(buf2.getvalue())
        self.assertTrue(data2["fits"])
        self.assertEqual(data2["daily_usd"], "1")
        self.assertEqual(data2["routes"][0]["capacity_per_day"], 50)
        self.assertEqual(data2["routes"][0]["shortfall"], 20)

        buf3 = io.StringIO()
        with contextlib.redirect_stdout(buf3):
            code3 = main(["--daily-usd", "1", "--requests", "200", "--json"])
        self.assertEqual(code3, 1)
        data3 = json.loads(buf3.getvalue())
        self.assertFalse(data3["fits"])

    def test_bad_usage_keeps_estimate(self):
        def fake(*args):
            return {"choices":[{"message":{"content":"ok"}}],
                    "usage":{"prompt_tokens":None,"completion_tokens":2}}
        result = chat(self.routes, [], 1200, 400, 1, self.db, fake)
        self.assertEqual(result["estimated_usd"], "0.00088")

    def test_timeout_no_retry(self):
        import sqlite3
        calls = []
        def fail(*args):
            calls.append(1)
            raise TimeoutError()
        with self.assertRaises(TimeoutError):
            chat(self.routes, [], 12, 5, 1, self.db, fail)
        self.assertEqual(len(calls), 1)
        conn = sqlite3.connect(self.db)
        try:
            self.assertEqual(conn.execute("SELECT state FROM attempts").fetchone()[0], "unconfirmed")
        finally:
            conn.close()
