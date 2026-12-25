# Changelog

All notable changes to AI API Cost Optimizer are documented in this file.

## [0.1.2] - 2026-12-25

- Added `--json` output mode to `optimizer.py` (`ai-cost`) for structured route cost, daily capacity, and shortfall reporting in CI and dashboards.
- Updated GitHub Actions workflows via Dependabot (`actions/checkout`, `setup-python`, `setup-node` v7).

## [0.1.1] - 2026-12-25

- Added `pyproject.toml` packaging with `ai-cost`, `ai-cost-dashboard`, and `ai-cost-demo` CLI entry points.
- Capped `Retry-After` cooldowns at 24 hours (`86400s`), enabled SQLite `WAL` mode, fixed dashboard HTML table markup, added `--output` flags to `dashboard.py` and `demo.py`, and rejected non-decimal hex strings in `planner.mjs`.
- Added `AGENTS.md` and `.github/dependabot.yml`.

## [0.1.0] - 2026-12-25

- Initial baseline release: token-cost ranking CLI (`optimizer.py`), simulated 429 fallback demo (`demo.py`), local SQLite HTML report (`dashboard.py`), offline JavaScript planner (`planner.mjs`), network-isolated Docker image, and multi-OS CI.
- Added `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, and GitHub issue/PR templates.
