import unittest
import csv
import tempfile
from pathlib import Path
from optimizer import chat, plan
from urllib.error import HTTPError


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
