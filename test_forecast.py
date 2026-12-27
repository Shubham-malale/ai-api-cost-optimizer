from contextlib import redirect_stdout, redirect_stderr
from tempfile import TemporaryDirectory
from pathlib import Path
import io
import unittest
from optimizer import main


class Forecast(unittest.TestCase):
    def test_custom_price_and_quota(self):
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            csv = Path(folder)/"custom.csv"
            html = Path(folder)/"out.html"
            csv.write_text("provider,model,input_usd_m,output_usd_m,daily_requests\nopenai,<tag>,1,2,1\n")
            args = [str(csv), "--requests", "2", "--daily-usd", "1", "--forecast", str(html)]
            self.assertEqual(main(args), 1)
            text = html.read_text(encoding="utf8")
            self.assertIn("USD 0.004000", text)
            self.assertIn("Shortfall 1", text)
            self.assertIn("&lt;tag&gt;", text)
            self.assertNotIn("<tag>", text)
            with self.assertRaises(SystemExit):
                main(args)
            self.assertEqual(html.read_text(encoding="utf8"), text)
