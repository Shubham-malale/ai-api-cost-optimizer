"""Exercise the same CLI entry points as installed users, outside the checkout."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class FirstRun(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def cli(self, module, *args, code=0):
        run = subprocess.run(
            [sys.executable, str(ROOT / module), *args], cwd=self.folder,
            text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(run.returncode, code, run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        return run

    def test_clean_folder_and_fictional_rates(self):
        sample = json.loads(self.cli("optimizer.py", "--json").stdout)
        fixture = json.loads(self.cli("optimizer.py", str(ROOT / "rates.csv"), "--json").stdout)
        self.assertEqual(sample["routes"], fixture["routes"])
        self.assertEqual(sample["rate_source"], "sample")
        self.assertEqual(fixture["rate_source"], "file")
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertIn("fictional", self.cli("optimizer.py").stdout.lower())

    def test_demo_and_no_overwrite(self):
        self.cli("demo.py")
        report = self.folder / "demo-report.html"
        before = report.read_bytes()
        self.assertIn(b"groq", before)
        self.cli("demo.py", code=2)
        self.assertEqual(report.read_bytes(), before)

    def test_explicit_missing_and_invalid_files_never_fall_back(self):
        self.cli("optimizer.py", "rates.csv", code=2)
        self.cli("optimizer.py", "missing.csv", code=2)
        local = self.folder / "rates.csv"
        local.write_text("bad file\n", encoding="utf-8")
        self.cli("optimizer.py", code=2)
        self.cli("demo.py", code=2)
        local.write_text("provider,model,input_usd_m,output_usd_m,daily_requests\ngroq,custom,1,2,80\n")
        data = json.loads(self.cli("optimizer.py", "--json").stdout)
        self.assertEqual(data["routes"][0]["model"], "custom")

    def test_monthly_estimate_and_daily_limit(self):
        result = self.cli("optimizer.py", "--days", "30", "--daily-usd", "1", "--requests", "70",
                          "--forecast", "cost.html", "--json")
        payload = json.loads(result.stdout)
        cheapest = payload["routes"][0]
        self.assertEqual(cheapest["total_usd"], "0.061600")
        self.assertEqual(cheapest["period_usd"], "1.848000")
        self.assertEqual(cheapest["shortfall"], 20)
        self.assertEqual(payload["days"], 30)
        text = (self.folder / "cost.html").read_text(encoding="utf-8")
        for expected in ("1.848000", "30 days", "fictional", "Shortfall 20/day"):
            self.assertIn(expected, text)
        self.cli("optimizer.py", "--days", "0", code=2)
        self.cli("optimizer.py", "--days", "30", "--daily-usd", "1", "--requests", "200", code=1)

    def test_period_rounds_only_after_multiplication(self):
        with (self.folder / "rates.csv").open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["provider", "model", "input_usd_m", "output_usd_m", "daily_requests"])
            writer.writerow(["openai", "fraction", "0.1", "0", "1"])
        run = self.cli("optimizer.py", "--days", "31", "--input", "1", "--requests", "1", "--json")
        self.assertEqual(json.loads(run.stdout)["routes"][0]["period_usd"], "0.000003")
