# AGENTS.md — AI API Cost Optimizer

Instructions for automated coding agents (including OpenAI Codex) and contributors working on this repository.

## Project Goal
Standard-library-only Python 3.10+ token cost planner, quota checker, opt-in chat completion router, offline JavaScript planner (`planner.mjs`), local HTML dashboard, and network-isolated Docker image.

## Verification Commands
- Python tests: `python -m unittest discover -v`
- Quota CLI check: `python optimizer.py --daily-usd 1 --requests 70`
- Simulated fallback demo: `python demo.py --output /tmp/demo-report.html` (or unused temp path)
- Package install check: `python -m pip install . && ai-cost --help`
- JS planner check: `node --input-type=module -e "import {rank} from './planner.mjs'; import assert from 'node:assert/strict'; assert.equal(rank([{input_usd_m:0.4,output_usd_m:1}],1200,400)[0].usd,0.00088); assert.throws(()=>rank([{input_usd_m:'0x10',output_usd_m:1}],100,100),RangeError)"`

## Hard Invariants
- CI and unit tests must stay 100% offline with synthetic fixtures — never call live paid AI APIs.
- Keep `NoRedirect` enabled so `Authorization` headers cannot leak across HTTP redirects.
- Retain `BEGIN IMMEDIATE` reservation and `'unconfirmed'` state on ambiguous errors to avoid double billing.
- Cap `Retry-After` cooldowns at `MAX_RETRY_SECONDS` (24 hours).
- Never store prompts, API keys, or responses in `usage.sqlite3` or HTML reports.
- Keep the Python CLI standard-library-only and preserve exclusive (`"x"`) output file creation.
