# AGENTS.md: LBO Quick Model

Instructions for coding agents (including Codex Cloud) working in this repository.

## Project
LBO Quick Model: a leveraged buyout model for an Australian SME acquisition. Full requirements are in [SPEC.md](SPEC.md). Read SPEC.md before changing anything and implement all of it.

## Setup, build and test
Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
```

Run the app and CLI:

```bash
streamlit run app/streamlit_app.py
lbo-quick --deal deals/sample_sme_deal.yaml --out exports/lbo_model.xlsx
```

If `pip install -e .` fails because of build isolation without network, use `python -m pip install -e ".[dev]" --no-build-isolation`, or run tests with `PYTHONPATH=src pytest -q`.

## Rules
- Everything must run fully offline. No API keys, no paid services, no network calls at runtime or in tests.
- Keep 0X Technologies' trading and tax figures out of the code, data, docs and outputs.
- Include no secrets, logins, passwords, email addresses or phone numbers. Use only the fictional sample deal.
- Leave the README minimal (a short title and one-line description, plus how to run). A recruiter-friendly README will be written separately afterwards.
- Never create folders named `build`, `dist`, `out`, `coverage` or `target`. Write generated files to `exports/` (gitignored).
- Use a `src/` layout, type hints and concise docstrings. Keep the code readable and not over-engineered.
- Use Australian English in user-facing text and AUD currency formatting.
- Add or update pytest tests for every calculation you add. All tests must pass before finishing, and CI (`.github/workflows/tests.yml`) must pass.
- Make sensible commits. Do not change the MIT LICENSE.
