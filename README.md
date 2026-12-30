# AI API Cost Optimizer

[![Project checks](https://github.com/Shubham-malale/ai-api-cost-optimizer/actions/workflows/checks.yml/badge.svg)](https://github.com/Shubham-malale/ai-api-cost-optimizer/actions/workflows/checks.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Docker offline](https://img.shields.io/badge/docker-offline%20planner-2496ED.svg)](https://github.com/Shubham-malale/ai-api-cost-optimizer/blob/main/Dockerfile)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/Shubham-malale/ai-api-cost-optimizer/blob/main/LICENSE)

[Contributing](https://github.com/Shubham-malale/ai-api-cost-optimizer/blob/main/CONTRIBUTING.md) | [Security](https://github.com/Shubham-malale/ai-api-cost-optimizer/blob/main/SECURITY.md) | [Changelog](https://github.com/Shubham-malale/ai-api-cost-optimizer/blob/main/CHANGELOG.md) | [Code of Conduct](https://github.com/Shubham-malale/ai-api-cost-optimizer/blob/main/CODE_OF_CONDUCT.md) | [AGENTS.md](https://github.com/Shubham-malale/ai-api-cost-optimizer/blob/main/AGENTS.md)

Compare per-token spending before routing a chat request. Python 3.10+, standard library only. Includes a local JavaScript planner, a simulated fallback demo and an offline HTML dashboard.

| Task | Command |
| --- | --- |
| Rank fictional routes | `python optimizer.py --input 1200 --output 400 --requests 1000` |
| Check daily budget & quota | `python optimizer.py --daily-usd 1 --requests 70` |
| Forecast a 30-day workload | `python optimizer.py --daily-usd 1 --requests 70 --days 30 --forecast month.html` |
| Emit structured JSON | `python optimizer.py --daily-usd 1 --requests 70 --json` |
| Run simulated 429 fallback demo | `python demo.py` |
| Build local SQLite HTML report | `python dashboard.py` |
| Run automated tests | `python -m unittest discover -v` |

## Compare custom prices in an offline dashboard

Copy rates.csv to custom.csv, retain its header and supported provider identifiers, then enter your own model names, USD prices per million tokens and daily request limits. The bundled rates are fictional. Use only non-sensitive identifiers, since the HTML includes provider and model names.

~~~sh
python optimizer.py rates.csv --input 1200 --output 400 --daily-usd 1 --requests 70 --forecast forecast.html
~~~

Replace rates.csv with custom.csv for your own estimates. Open forecast.html locally. The bars compare the same workload on each route. Check daily capacity before choosing the cheapest option. The command writes a new file only and returns 1 if none of the routes can serve the full daily workload. For actual attempt history use dashboard.py. No API key is needed for either report.

## Install as a CLI package

In an activated Python 3.10+ virtual environment with Git available, try these commands from an empty folder.

~~~sh
python -m pip install git+https://github.com/Shubham-malale/ai-api-cost-optimizer.git
ai-cost --daily-usd 1 --requests 70 --days 30 --forecast month.html
ai-cost-demo --output demo-report.html
~~~

Open month.html to compare routes and demo-report.html to see the simulated fallback. Use a new filename each time. Both commands work offline after installation. If a Windows launcher exits silently, use `python -m optimizer` or `python -m demo` with the same arguments.

The commands read rates.csv in the current folder if present. Otherwise they use built-in fictional examples. Pass a filename explicitly, e.g. `ai-cost custom.csv --requests 70 --days 30`, to require that file. An unreadable or invalid rate sheet stops the calculation.

### How to read a monthly estimate

`--requests` is the daily volume. Choose 1 to 366 days with `--days` (default 1). Prices and volume are held constant. At 70 requests per day the cheapest example would cost USD 1.848 over 30 days, but its 50-request limit leaves 20 requests uncovered each day. The first example route that covers all 70 costs USD 3.192 over 30 days with a USD 1 daily cap. These estimates assume the full workload, even on routes with insufficient capacity.

In JSON, `total_usd` remains the daily cost. For multiple days, `period_usd` gives the period estimate calculated before rounding. `rate_source` is `sample` for built-in rates or `file` for a CSV. Quotas, shortfalls and budget checks stay daily.

## First run without API keys

~~~sh
python optimizer.py --input 1200 --output 400 --requests 1000
python demo.py
python -m unittest discover -v
~~~

The included rates and model IDs are fictional. With these fixtures the cheapest option costs $0.88 for 1,000 requests. The demo simulates a 429 on that route and selects the next eligible provider. Open demo-report.html to inspect both attempts. Output files are never overwritten.

## Can one model cover today's requests?

Run **python optimizer.py --daily-usd 1 --requests 70** with the sample data. Even when the per-token price is low, the 50-request Groq quota leaves 20 requests uncovered. Each row is an independent scenario starting with an unused daily allowance. This mode exits 1 when no single route fits. Pass `--json` for structured JSON output with per-route costs, daily capacity, and shortfall counts. It does not read your live account or combine providers.

The router rejects conflicting limits for models on the same provider before contacting any endpoint. Rate limits accept both numeric and HTTP-date Retry-After values. Ambiguous network failures retain a reservation and stop without automatically resending the prompt.

## Plan in JavaScript

~~~js
import { rank } from './planner.mjs';
console.log(rank([{model:'sample',input_usd_m:1,output_usd_m:3}],1200,400));
~~~

The JavaScript module estimates cost only. The Docker image also runs only the offline planner.

~~~sh
docker build -t local-ai-cost .
docker run --rm local-ai-cost --input 1200 --output 400
~~~

## Optional Python routing

Make a private copy of rates.csv, enter supported chat model identifiers and current USD prices per million input and output tokens. Set a daily request allowance per provider. Use the same allowance for every model on that provider. Choose only providers permitted to process the entire prompt. Only configured routes with matching environment variables are eligible. The variable names are OPENAI_API_KEY, GEMINI_API_KEY, GROQ_API_KEY and OPENROUTER_API_KEY. Keep credentials outside Git.

The following example **can incur charges**. Running the offline demo above never calls it.

~~~python
import csv
from optimizer import chat
with open("private-rates.csv") as f:
    routes = list(csv.DictReader(f))
result = chat(routes, [{"role":"user","content":"Explain DNS in one sentence."}],
              input_estimate=100, max_output=100, daily_usd="0.25")
print(result["text"])
~~~

Run python dashboard.py to create report.html from usage.sqlite3. The log contains dates, route identifiers, status, estimated USD and cooldowns. It stores no prompts, keys or responses.

## Limits

- The UTC-day allowance is a local estimate, not a provider balance or guaranteed spending cap. Account for other clients, reasoning tokens, caching and price changes independently. Set provider-side limits.
- Each attempt reserves estimated cost. Successful usage replaces that estimate when both token counts are available. Unsuccessful reservations remain counted. Share a single local database across callers.
- Fallback occurs on 429, 500, 502, 503 and 504 responses among explicitly configured routes. Numeric Retry-After sets the 429 cooldown. Timeouts and authentication errors stop the request.
- Supports non-streaming text chat through OpenAI-compatible endpoints. Check the model's parameter support before live use. Tests use simulated responses.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Run the tests and include a small synthetic fixture in any bug report. Never share credentials or real private data. MIT license.
