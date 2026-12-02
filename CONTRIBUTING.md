# Contributing

Quay is a small Python service. Changes should keep the demo offline and the synthetic catalog obviously fictional.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
make ci
```

Run commands from the repository root so `alembic.ini` and `var/` resolve.

## Pull requests

- Describe the behavior change and how you tested it.
- Run `make ci` before you push. That is Ruff and pytest.
- Do not commit `.env`, tokens, or a database file. `var/` is gitignored.
- If you change `quay/scoring/rules.yaml` or the demo scenarios, run `make demo` and update `docs/demo-metrics.json` by letting the command rewrite it. Update the README table only with numbers that command printed. `tests/test_demo.py` locks the business counts.
- Do not present the seeded companies, people, or ARR as real. New sample rows use `.example` domains and `synthetic=true`.

## Code style

Ruff formats and lints. The line length is 110. `E501` is ignored where a Slack payload or a sentence cannot break cleanly. Public functions are typed.

## Audit log

Do not add an update or delete path for `audit_events`. The trigger will reject it, and that rejection is tested.
