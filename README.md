# Quay

![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)
![CI](https://github.com/subash-gtm-pm/quay-ecosystem-router/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

Quay is an ecosystem integration lead router. It captures feature and integration requests from Slack, scores them against the account that asked, and puts the ones that can move revenue on the account owner’s desk before the renewal window closes.

Marketplace listings and Slack Connect are distribution channels. A sentence in a shared channel (“SSO is blocking the rollout”) is often the earliest expansion signal a company gets. Quay turns that sentence into one record that sales and product both use.

The catalog, the people, and the dollars in this repository are synthetic. They are here so the product can be run offline. They are not customers.

## Results at a glance

These figures come from `make demo` on the pinned clock `2026-12-02T15:00:00Z`. The same object is checked in at [`docs/demo-metrics.json`](docs/demo-metrics.json). Timing is the in-process cost of intake on that run, not a hosted SLO.

| Measured result | Value |
| --- | ---: |
| Fictional accounts in the catalog | 18 |
| Non-synthetic accounts | 0 |
| Requests captured | 22 |
| Routed to an owner | 11 |
| ARR on accounts that were routed | $4,704,000 |
| Queued in the channel only | 4 |
| Logged to the backlog only | 4 |
| Duplicates suppressed | 1 |
| Cooldown suppressions | 1 |
| Noise ignored | 1 |
| Idempotent replays ignored | 1 |
| Unclaimed signal escalated | 1 |
| Claimed, no opportunity yet | 1 |
| Opportunities written | 3 |
| Illustrative opportunity amount | $383,400 |
| Snoozed | 1 |
| Distinct product-demand keys | 12 |
| Largest ARR-weighted ask | Snowflake connector, $1,200,000, 1 request |
| Median score of commercial requests | 75 |
| Slack cards queued offline | 39 |
| Backlog webhook payloads stored | 20 |
| Intake p50 | 2.909 ms |
| Intake p95 | 4.494 ms |

ARR-weighted demand from the same run, each account counted once:

| Ask | Requests | Accounts | ARR |
| --- | ---: | ---: | ---: |
| Snowflake connector | 1 | 1 | $1,200,000 |
| API access | 3 | 3 | $1,095,000 |
| SSO / SAML | 4 | 4 | $1,019,000 |
| Salesforce connector | 1 | 1 | $920,000 |
| Workday connector | 1 | 1 | $730,000 |
| Data residency | 2 | 1 | $640,000 |
| Audit log / SIEM | 1 | 1 | $560,000 |
| HubSpot connector | 1 | 1 | $310,000 |
| SCIM provisioning | 1 | 1 | $275,000 |
| Product request | 3 | 3 | $164,000 |
| Marketplace listing | 1 | 1 | $150,000 |
| Integration (unspecified) | 1 | 1 | $41,000 |

Request count and ARR disagree on purpose. SSO showed up on four accounts. Snowflake showed up once, on a $1.2M book. Product and sales should see both.

## How it fits together

```mermaid
flowchart LR
  subgraph slackApp [Slack]
    CMD["/request-feature"]
    MODAL[Modal and shortcuts]
    EVT[Events API]
    HOME[App Home]
    CARD[Block Kit card]
  end
  subgraph quayApp [Quay]
    HTTP[FastAPI]
    CLASS[Deterministic classifier]
    SCORE[YAML scoring rules]
    ROUTE[Dedup, cooldown, escalation]
    DB[(SQLite or Postgres)]
  end
  subgraph records [Systems of record]
    CRM[Salesforce or HubSpot]
    BACKLOG[Linear or Jira]
  end
  CMD --> HTTP
  MODAL --> HTTP
  EVT --> HTTP
  HOME --> HTTP
  HTTP --> CLASS --> SCORE --> ROUTE
  ROUTE --> DB
  ROUTE --> CARD
  ROUTE --> CRM
  ROUTE --> BACKLOG
```

```mermaid
sequenceDiagram
  participant Slack
  participant Quay
  participant Catalog
  participant Rules
  participant Owner
  Slack->>Quay: Signed app_mention or Slack Connect message
  Quay->>Quay: Verify HMAC and timestamp
  Quay->>Quay: Classify capability, urgency, blocker
  Quay->>Catalog: Map workspace or email domain to an account
  Quay->>Rules: Score with reason codes
  Quay->>Quay: Drop duplicates and cooldown repeats
  Quay->>Owner: Card with Claim, Create Opportunity, Snooze
  Quay->>Quay: Append the audit row and the product-demand link
```

A seller then claims the card or opens an opportunity. The opportunity payload is the Salesforce or HubSpot shape. With no token, Quay stores it locally and labels the mode `mock` or `offline-mock`. The product backlog receives the same signal, weighted later by account ARR.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
make demo
make serve
```

Open [http://127.0.0.1:8741](http://127.0.0.1:8741). `make serve` pins `QUAY_AS_OF` to `2026-12-02` so the published queue does not escalate itself against the wall clock.

`make demo` deletes the local SQLite file, migrates, replays the fictional queue, and prints the table above. `make ci` runs Ruff and pytest.

Docker, still offline:

```bash
docker compose up --build
```

The container listens on port 8741 and loads the synthetic queue the first time the volume is empty.

## What is mocked, and what is real

| Piece | Default | With credentials |
| --- | --- | --- |
| Slack signing secret check | Real HMAC, demo secret | Set `SLACK_SIGNING_SECRET` |
| Slash command, modal, shortcuts, events, App Home | Real payload shapes, calls stored in `slack_outbox` | Set `SLACK_BOT_TOKEN` and the calls go to Slack |
| OAuth install | Install page explains demo mode | Set client id and secret, then `/slack/install` |
| Account catalog | 18 fictional `.example` accounts | Replace the seed; keep `synthetic=false` only for real rows |
| CRM | Salesforce-shaped payload, provider `mock` | `CRM_PROVIDER=salesforce` or `hubspot` plus a token |
| Backlog | Linear-shaped payload stored locally | `BACKLOG_PROVIDER=linear` or `jira` plus a URL or token |
| Classifier | Deterministic rules | Optional LLM may only add capabilities from a fixed allow-list |
| Database | SQLite at `var/quay.db` | `DATABASE_URL=postgresql+psycopg://...` after `pip install -e ".[postgres]"` |

Offline is the supported demo. A live token is an adapter, not a requirement.

## Configuration

Copy [`.env.example`](.env.example) to `.env`. Environment variables override the file.

| Variable | Default | Role |
| --- | --- | --- |
| `QUAY_ENV` | `development` | `production` warns if the signing secret is still the demo value |
| `QUAY_AS_OF` | empty (real date) | Pins renewal math and the escalation clock. The demo sets `2026-12-02` |
| `QUAY_SYNTHETIC_ONLY` | `true` | Keeps the synthetic banner and the card footnote |
| `DATABASE_URL` | `sqlite:///./var/quay.db` | SQLAlchemy URL |
| `SLACK_SIGNING_SECRET` | `demo-signing-secret` | HMAC key for Slack requests |
| `SLACK_CLIENT_ID` / `SLACK_CLIENT_SECRET` | empty | OAuth install |
| `SLACK_BOT_TOKEN` | empty | Live `chat.postMessage`, `views.open`, `views.publish` |
| `SLACK_EXPANSION_CHANNEL` | `#expansion-signals` | Channel that receives cards |
| `SLACK_SLASH_COMMAND` | `/request-feature` | Command name, must match the manifest |
| `PUBLIC_BASE_URL` | `http://127.0.0.1:8741` | OAuth redirect base |
| `CRM_PROVIDER` | `mock` | `mock`, `salesforce`, or `hubspot` |
| `SALESFORCE_INSTANCE_URL` / `SALESFORCE_ACCESS_TOKEN` | empty | Live Salesforce. Empty stays offline |
| `HUBSPOT_ACCESS_TOKEN` | empty | Live HubSpot. Empty stays offline |
| `BACKLOG_PROVIDER` | `mock` | `mock`, `linear`, or `jira` |
| `LINEAR_WEBHOOK_URL` | empty | Live Linear fan-out |
| `JIRA_BASE_URL` / `JIRA_EMAIL` / `JIRA_API_TOKEN` / `JIRA_PROJECT_KEY` | empty / `PROD` | Live Jira |
| `QUAY_LLM_BASE_URL` / `QUAY_LLM_API_KEY` / `QUAY_LLM_MODEL` | empty / `gpt-4o-mini` | Optional classifier assist |
| `QUAY_RULES_PATH` | packaged `rules.yaml` | Override the scoring file |

Scoring weights, thresholds, dedup hours, cooldown hours, and the escalation window live in [`quay/scoring/rules.yaml`](quay/scoring/rules.yaml). A routed score is 60 or higher. A queued score is 35 to 59. Below that, the request is backlog only.

## Project tree

```
quay/                 FastAPI app, scoring, Slack, CRM, demo, console
  scoring/rules.yaml  Editable points and thresholds
  console/            Operator console
  catalog/seed.py     Fictional account book
  demo/scenarios.py   Fictional Slack requests
slack/manifest.yaml   Marketplace-style Slack manifest
alembic/              Migrations, including append-only audit triggers
tests/                Signature, parsing, scoring, routing, idempotency
docs/                 Architecture, data dictionary, runbook, setup, build guide
.github/workflows/    Ruff and pytest
```

## Tests

```bash
make ci
```

Pytest covers Slack signature verification (missing, forged, and stale timestamps), modal and event parsing, the deterministic classifier, YAML scoring, dedup and cooldown, idempotent event ids, claim and opportunity idempotency, the append-only audit log, and the demo’s measured funnel. The demo test locks the business counts above so a quiet rule change cannot drift the published numbers. Latency is asserted only as an upper bound, because it moves between machines.

## Troubleshooting

**`unable to open database file`.** Run commands from the repository root. `make demo` creates `var/`.

**The console says the database is not migrated.** Run `make demo` or `alembic upgrade head`.

**Every routed signal escalated after I opened the app.** `make serve` pins the demo clock. A bare `uvicorn` against the demo database uses the real time and will escalate anything older than 30 minutes. Export `QUAY_AS_OF=2026-12-02` or clear the database and stop using the demo rows.

**Slack returns 401.** The signing secret does not match, or the timestamp is outside five minutes. Replay the raw body. Quay signs `v0:{timestamp}:{raw body}`.

**A modal field is rejected.** Seats must be a whole number. Category and urgency are required. Slack shows the error on the field.

**No card was posted.** The score was under 35, the text had no commercial intent, it duplicated a request from the last 24 hours, or that capability is inside the 72 hour cooldown.

**Salesforce did not receive the opportunity.** With an empty token the row is stored locally as `offline-mock` or `mock`. That is success for the demo. Check `opportunities.mode` before debugging the network.

## Roadmap

- Workspace admin map so a Slack Connect author can be linked when the domain is new.
- Owner capacity: do not page the same AE for a second account inside a short window.
- A real Linear issue id written back onto the demand row when the webhook returns one.
- Per-workspace rule overlays, so one enterprise can weight residency higher than another.
- Socket Mode as a developer convenience. HTTP Events remain the marketplace path.

## License

MIT. See [LICENSE](LICENSE).
