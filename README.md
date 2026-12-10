# Quay

![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)
![CI](https://github.com/subash-gtm-pm/quay-ecosystem-router/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

## In plain English

Quay watches Slack for customers asking for an integration, a marketplace listing, or a feature that is blocking a rollout. It looks up which company asked, how much they pay, and when they renew, then decides whether a salesperson should hear about it now. Account executives and customer-success managers use it so a valuable ask does not sit in a channel until after the renewal meeting. Product uses the same record to see which requests come from the largest books of business, not just the loudest threads.

## The business problem

B2B software companies hear expansion demand in the wrong place: a Slack Connect thread, a `/request-feature` command, or a message shortcut on someone else’s note. That sentence is often the first sign a customer will buy more seats or a higher plan, and it usually reaches the account owner late. Sales and product then keep two versions of the same request. Quay makes one record, scores it, and pages the owner while the renewal window is still open.

## GTM context

Go-to-market teams treat app marketplaces and shared Slack channels as distribution, not as a support inbox. An enterprise customer who says “SSO is blocking the rollout” near renewal is an expansion signal. A starter customer asking for dark mode is product feedback. Quay is the router between those two motions: integration-led growth on one side, a backlog weighted by account revenue on the other. The people, companies, and dollar figures in this repo are synthetic so the product can be demonstrated without customer data.

## Roles this demonstrates

- **GTM Engineer.** This is the job the project is built for: Slack intake, account matching, expansion scoring, routing to the account executive, and a CRM opportunity.
- **Data Engineer.** The intake path is a small pipeline: idempotent events, a scored table, an append-only audit log, and projections into CRM and backlog systems.
- **Data Analyst.** The console and `make demo` report a funnel and an ARR-weighted demand rollup, with reason codes a seller can read.
- **AI Engineer.** An optional LLM may add a capability from a fixed allow-list. It cannot lower urgency or remove a blocker. The demo never calls a model.

**Data Scientist does not apply.** There is no trained model, feature matrix, or holdout evaluation. The score is a YAML rules file.

## How it works

```mermaid
flowchart LR
  subgraph slackApp [Slack]
    CMD["/request-feature"]
    MODAL[Modal and shortcuts]
    EVT[Events API]
    HOME[App Home]
  end
  subgraph quayApp [Quay]
    HTTP["quay/app.py"]
    VERIFY["quay/slack/verify.py"]
    CLASS["quay/classifier/engine.py"]
    SCORE["quay/scoring/engine.py"]
    ROUTE["quay/routing/engine.py"]
    DB[(SQLite or Postgres)]
  end
  subgraph records [Systems of record]
    CRM["quay/crm.py"]
    BACKLOG["quay/backlog.py"]
    CARD["quay/slack/blocks.py"]
  end
  CMD --> HTTP
  MODAL --> HTTP
  EVT --> HTTP
  HOME --> HTTP
  HTTP --> VERIFY --> CLASS --> SCORE --> ROUTE
  ROUTE --> DB
  ROUTE --> CARD
  ROUTE --> CRM
  ROUTE --> BACKLOG
```

1. Slack calls `quay/app.py` (`/slack/commands`, `/slack/interactions`, `/slack/events`). `quay/slack/verify.py` checks the signing secret against the raw body and rejects timestamps older than five minutes.
2. `quay/slack/payloads.py` turns the slash command, modal, shortcut, or event into fields. The console posts the same shape to `/api/intake`.
3. `quay/services/intake.py` is the only place a signal is created. It resolves the account in `quay/catalog/seed.py` by Slack team id, then email domain, then a domain typed into the modal. On Slack Connect it prefers the author’s team, not the host workspace.
4. `quay/classifier/engine.py` labels capability, urgency, and whether the ask blocks a rollout. Explicit modal fields win over the text.
5. `quay/scoring/engine.py` applies `quay/scoring/rules.yaml`. Only the highest ARR band, seat band, and renewal band count. The score caps at 100. At least 60 pages the account executive. From 35 to 59 the channel sees it. Below 35 it is backlog only.
6. `quay/routing/engine.py` drops a duplicate inside 24 hours and suppresses a repeat of the same capability inside 72 hours. A duplicate does not add demand. A cooldown repeat does, because it is a later ask, and the chart still counts that account’s ARR once.
7. A paged signal gets a Block Kit card from `quay/slack/blocks.py`. `quay/slack/client.py` posts it to Slack when a bot token exists and always stores the call in `slack_outbox`.
8. `quay/crm.py` and `quay/backlog.py` write the sales opportunity and the product-demand row. With no token they store the payload locally.
9. Claim, Create Opportunity, and Snooze go through `quay/services/actions.py` from both the card and the console. `quay/services/escalate.py` marks a routed signal that nobody claimed within 30 minutes.
10. `quay/console/` renders the queue, the card, and the ARR bars from those tables.

```mermaid
sequenceDiagram
  participant Slack
  participant App as quay/app.py
  participant Intake as quay/services/intake.py
  participant Rules as quay/scoring/rules.yaml
  participant Owner
  Slack->>App: Signed app_mention or Slack Connect message
  App->>App: quay/slack/verify.py
  App->>Intake: Draft
  Intake->>Intake: Classify, match account, score, dedup
  Intake->>Rules: Point values
  Intake->>Owner: Block Kit card
  Intake->>Intake: Audit row and demand link
```

## Data

Every company, person, and dollar in the shipped catalog is synthetic. `quay/catalog/seed.py` inserts 18 fictional accounts on `.example` domains with `synthetic=true`. `quay/demo/scenarios.py` is a hand-written script of Slack messages and modals, not a random generator and not a scrape. One request is dated 30 hours before the demo clock so the follow-up is a cooldown. One is dated 45 minutes before it and left unclaimed so escalation fires. The last scenario repeats an event id so the replay counter moves.

The main tables are in `quay/models.py`. `docs/data-dictionary.md` lists every column.

| Table | What it holds |
| --- | --- |
| `accounts` | Name, domain, Slack team, ARR, tier, renewal date, AE, CSM. `synthetic` is true on every seeded row. |
| `signals` | One request. `disposition` is the routing decision and does not change. `status` later becomes claimed, snoozed, escalated, or opportunity created. `score` and `reasons` are frozen at intake. |
| `audit_events` | Append-only history. The database rejects updates and deletes. |
| `demand_links` | One row per signal and capability. The chart sums distinct account ARR, so a second request does not double the dollars. |
| `opportunities` | The Salesforce or HubSpot payload. `mode` is `mock`, `offline-mock`, or `live`. |
| `slack_outbox` | The Slack API body that was, or would have been, sent. |

What is realistic: Slack payload shapes, HMAC verification, idempotent event ids, reason codes, and a CRM body a seller would recognize. What is simplified: 18 accounts instead of a CRM sync, keyword classification instead of a model, a fixed point table, and a 30-minute escalation window chosen so the demo can show it. Illustrative opportunity dollars are a fraction of ARR from the rules file, not a forecast.

## Run it in 5 minutes

These commands were run from the repository root on Python 3.12. They do not need Slack, Salesforce, or an API key.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
python -m quay.demo.run
QUAY_AS_OF=2026-12-02 uvicorn quay.main:app --host 127.0.0.1 --port 8741
```

`python -m quay.demo.run` resets the local SQLite file, replays the fictional queue, prints the funnel, and writes `docs/demo-metrics.json`. The server then serves the console at [http://127.0.0.1:8741](http://127.0.0.1:8741). `QUAY_AS_OF` keeps renewal math and escalation on 2 December 2026. `make demo` and `make serve` are the Makefile names for those two commands.

## Results

Business counts below are what `python -m quay.demo.run` prints and what `pytest` locks in `tests/test_demo.py`. They are also stored in [`docs/demo-metrics.json`](docs/demo-metrics.json). Do not treat them as live customer results.

| Result | Value | Reproduce with |
| --- | ---: | --- |
| Fictional accounts | 18 | `python -m quay.demo.run` |
| Non-synthetic accounts | 0 | same command, field `non_synthetic_accounts` |
| Requests captured | 22 | same command, field `requests_captured` |
| Routed to an owner | 11 | same command, field `routed` |
| ARR on routed accounts | $4,704,000 | same command, field `arr_routed_usd` |
| Queued in the channel only | 4 | same command, field `queued` |
| Logged to the backlog only | 4 | same command, field `logged_only` |
| Duplicates suppressed | 1 | same command, field `deduped` |
| Cooldown suppressions | 1 | same command, field `cooldown_suppressed` |
| Noise ignored | 1 | same command, field `noise_ignored` |
| Idempotent replays ignored | 1 | same command, field `replays_ignored` |
| Unclaimed signal escalated | 1 | same command, field `escalated` |
| Claimed, no opportunity yet | 1 | same command, field `claimed` |
| Opportunities written | 3 | same command, field `opportunities_created` |
| Illustrative opportunity amount | $383,400 | same command, field `opportunity_amount_usd` |
| Snoozed | 1 | same command, field `snoozed` |
| Distinct product-demand keys | 12 | same command, field `backlog_capabilities` |
| Largest ARR-weighted ask | Snowflake connector, $1,200,000, 1 request | same command, `top_capability` fields |
| Median score of commercial requests | 75 | same command, field `median_commercial_score` |
| Slack cards queued offline | 39 | same command, field `slack_cards_queued` |
| Backlog webhook payloads stored | 20 | same command, field `webhook_deliveries` |

The same file records intake latency from the run that wrote it: p50 `2.909` ms and p95 `4.494` ms (`processing_p50_ms`, `processing_p95_ms`). Those milliseconds move between machines. The test only asserts `processing_p95_ms < 2000`.

ARR-weighted demand from that same file. Each account is counted once. Reproduce with `python -m quay.demo.run` and read the `demand` array.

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

Request count and ARR disagree on purpose. SSO showed up on four accounts. Snowflake showed up once, on a $1.2M book.

## Design decisions and tradeoffs

The longer notes are in [`docs/decisions.md`](docs/decisions.md).

- **Rules, not a model.** A seller has to argue with the score. YAML points and reason codes are editable. A model would hide the reason.
- **Deterministic classifier wins.** An LLM may add an allow-listed capability. It cannot talk a blocker down to “nice to have.”
- **Two clocks for status.** `disposition` is the routing decision. `status` is what happened later. Otherwise a claimed signal would vanish from the routed count.
- **Dedup and cooldown are different.** Dedup is the same ask inside 24 hours and does not double product demand. Cooldown is 72 hours per capability so the owner is not paged twice, while a later ask still counts as demand.
- **Local database is the shared record.** Salesforce, HubSpot, Linear, and Jira are projections. The demo works with no tokens.
- **Score cap at 100.** Stacking every enterprise point would make the number meaningless. The raw total is kept as `score_capped`.
- **Pinned demo clock.** `QUAY_AS_OF=2026-12-02` keeps the published renewal windows stable. A real deployment leaves it unset.

## Limitations

- The catalog is 18 fictional accounts. There is no live CRM sync.
- Classification is keywords and phrases. Polite or unusual wording can be missed or over-tagged.
- Escalation is 30 minutes so the demo can show an unclaimed card. A real team would set hours.
- Illustrative opportunity amounts are a fixed fraction of ARR, not a forecast.
- Slack, Salesforce, HubSpot, Linear, and Jira calls are stored locally unless tokens are set.
- The console has no login. It is an internal tool in front of synthetic data.
- Intake latency in the checked-in metrics file is one machine’s measurement, not a service level.

## What I'd build next

- A map for Slack Connect authors whose email domain is not already on an account.
- A cap so one account executive is not paged for two accounts in the same few minutes.
- Write the Linear or Jira issue id back onto the demand row when the webhook returns one.
- Per-workspace scoring overlays, so one buyer can weight data residency higher than another.
- Socket Mode for local development. The listed app would still use the HTTP Events API.

## Glossary

| Term | Meaning in this repo |
| --- | --- |
| ARR | Annual recurring revenue of the account, in dollars. |
| AE | Account executive. The seller who is paged when the score is at least 60. |
| CSM | Customer success manager. Copied when renewal is inside 90 days. |
| GTM | Go to market. The motion that turns product usage and requests into pipeline. |
| Expansion signal | A request that suggests the account may buy more, especially near renewal. |
| Slack Connect | A shared channel between the vendor and the customer. |
| Tier | `starter`, `growth`, or `enterprise` on the account. |
| Disposition | The routing decision: noise, deduped, cooldown, logged, queued, or routed. |
| Reason code | A short name for one scoring factor, such as `renewal_within_30`. |
| Idempotency | Sending the same Slack event id twice creates one signal. |
| Cooldown | Do not page the owner again for the same capability inside 72 hours. |
| Illustrative amount | A planning fraction of ARR, labeled as such on the card. |

A seller claims the card or opens an opportunity in `quay/services/actions.py`. With no token, `quay/crm.py` stores the payload locally and labels the mode `mock` or `offline-mock`.

## Docker

Optional container path. The five-minute commands above are the ones run for this repo. The image still loads the synthetic queue on an empty volume.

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
