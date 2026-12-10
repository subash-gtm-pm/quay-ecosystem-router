# Changelog

## 0.1.1

- Pin `opentelemetry-api` to `>=1.44,<1.46` and turn off FastAPI’s built-in telemetry. FastAPI 0.165 calls `get_logger` positionally, and OpenTelemetry 1.46 made those arguments keyword-only.

## 0.1.0

First public build of Quay, an ecosystem integration lead router.

- Slack slash command, request modal, global shortcut, message shortcut, Block Kit routing cards, App Home, and Events API handling, with signing-secret verification.
- Deterministic classifier and an optional allow-listed LLM adapter that cannot override urgency.
- YAML scoring with reason codes, deduplication, per-account cooldown, and escalation of unclaimed routed signals.
- Salesforce and HubSpot adapters that default to offline mock, plus a Linear/Jira-shaped backlog fan-out.
- SQLite by default, Postgres via `DATABASE_URL`, Alembic migration, append-only audit log.
- Operator console and `make demo` on a synthetic 18-account catalog.
- Pytest, Ruff, GitHub Actions, Dockerfile, and Compose.
