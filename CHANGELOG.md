# Changelog

All notable changes to AI API Cost Optimizer are documented in this file.

## [Unreleased]

- Added CI, Python, Docker, and License badges plus a Quick Commands table in `README.md`.
- Added `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, and GitHub issue/PR templates.
- Current baseline includes:
  - Token-cost ranking CLI (`optimizer.py`) with daily USD budget and quota validation
  - Simulated 429 fallback demo (`demo.py`) and offline HTML spend report (`dashboard.py`)
  - Offline JavaScript planner (`planner.mjs`) and network-isolated Docker build
  - Automated Windows/Linux Python, Node.js, and Docker CI workflow