# Contributing to AI API Cost Optimizer

Contributions, bug reports, and documentation improvements are welcome.

## Development Setup

1. Fork and clone the repository.
2. Ensure Python 3.10+ (and Node.js 24+ / Docker if testing `planner.mjs` or the container image).
3. Run the automated verification suite:

~~~sh
python -m unittest discover -v
python optimizer.py --daily-usd 1 --requests 70
python demo.py
~~~

## Pull Request Guidelines

- Keep tests 100% offline with synthetic fixtures — never require live paid AI API calls in CI.
- Do not commit real API keys, private rate sheets, prompts, or response logs.
- Keep the Python CLI standard-library-only unless discussed in an issue first.
- Add or update unit tests for routing, quota, timeout, or pricing changes.
- Ensure Windows and Linux CI checks pass before requesting a review.