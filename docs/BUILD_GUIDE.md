# Build guide

This is the order Quay was built, written so you can reproduce it from an empty directory. Each step says what was added, why that shape won, and the command that proves it.

You need Python 3.12. Commands assume the repository root.

## 0. The problem, before any code

A B2B company with a Slack app or a marketplace listing hears expansion demand in the worst possible place: a sentence in a shared channel, a slash command from an admin, a shortcut on someone else’s message. The account executive hears about it later, usually after the renewal conversation has already been framed.

The product has to do five things and no more:

1. Accept the request in the shapes Slack actually sends.
2. Attach it to an account, with ARR, tier, and renewal date.
3. Score it with reasons a seller can argue with.
4. Page the owner once, not every time the customer repeats themselves.
5. Write one record that sales (opportunity) and product (demand) both see.

The name is Quay: the place a shipment is tied up and then sent to the right owner. The data that ships with the repo is fictional on purpose. A portfolio that pretends sample rows are customers is worse than no portfolio.

## 1. Project file

Create `pyproject.toml` with FastAPI, Uvicorn, SQLAlchemy 2, Alembic, Pydantic settings, PyYAML, HTTPX, and python-multipart. Dev dependencies are pytest and Ruff. Python is pinned to 3.12.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Decision: a single installable package named `quay`, not a notebook and not a pile of scripts. The demo, the tests, and the server import the same modules.

## 2. Settings

`quay/config.py` reads the environment. The important idea is the business clock. `QUAY_AS_OF=2026-12-02` makes “now” `2026-12-02T15:00:00`. Renewal math and the escalation window both use that instant, so the demo you run in a year still matches the README. An empty value means the real date, which is what you want only after the fictional catalog is gone.

Copy `.env.example` to `.env` when you want overrides. You do not need a `.env` for `make demo`.

## 3. Tables

`quay/models.py` is the schema. The signal row keeps two fields that look redundant and are not:

- `disposition` is the routing decision. It never changes.
- `status` starts equal to disposition and later becomes claimed, snoozed, escalated, or opportunity created.

If you only stored status, a claimed signal would disappear from the “how many did we route?” count.

`external_event_id` is unique. Slack retries the same `event_id`. The second insert fails the unique constraint and the service returns the original row.

`audit_events` is append-only twice. The ORM raises if you update or delete a row. The Alembic revision also installs a database trigger, because a bulk SQL update would skip the ORM. SQLite uses `RAISE(ABORT)`. Postgres uses a PL/pgSQL function. One revision, two dialects.

`alembic/versions/0001_initial.py` calls `Base.metadata.create_all` and then adds the triggers. The first revision therefore cannot drift from the models. Later changes should be new revisions with explicit operations, not edits to this file.

```bash
alembic upgrade head
```

Decision: SQLite by default, Postgres by changing `DATABASE_URL`. SQLAlchemy’s `JSON` type works on both. There is no JSONB-only column.

## 4. Scoring rules in YAML

`quay/scoring/rules.yaml` holds every point value. The engine does not contain the number 25 for “enterprise”. It looks up `tier_enterprise`.

Bands do not stack. An account at $480,000 gets the $250k ARR band, not the $100k band as well. Seats and renewal work the same way. The total is capped at 100, and the raw total is stored as the reason `score_capped` so a seller can see that the score was not “exactly 100 of carefully chosen points”.

A route threshold of 60 and a queue threshold of 35 are the product decision. Under 35, product still hears about it and sales does not get paged. Between 35 and 59, the channel sees it and the AE does not get a direct card. At 60 or above, the AE is paged, and the CSM is copied when renewal is inside 90 days.

The illustrative opportunity amount is also in the YAML. It is a fraction of ARR, higher when the request is a blocker and an enterprise capability. The UI calls it illustrative so nobody treats it as a forecast.

```bash
python -c "from quay.scoring.engine import load_rules; print(load_rules().route_threshold)"
```

Decision: editable rules, fixed reason codes. Changing a weight changes scores. Renaming a code would break the console labels in `quay/copy.py`, so the codes are a contract.

## 5. Classifier

`quay/classifier/engine.py` is a pile of regular expressions on purpose. “Okta SSO”, “240 seats”, “multiple teams”, and “blocker” are stable phrases. A model is optional and is not allowed to win an argument: `classify()` will add an allow-listed capability from an LLM and will ignore anything else, including a label the model invented. Urgency and the blocker flag stay with the rules.

“Not urgent” must not match the word urgent. The high-urgency pattern uses a lookbehind for `not ` and `no `.

Slack markup is stripped first (`<@U123>`), or every mention would be noise.

Decision: deterministic first. The demo never calls a model. Tests pass a fake enricher that tries to add `drop_database` and assert it is dropped.

## 6. Routing as a pure function

`quay/routing/engine.py` takes priors and cooldown rows and returns a decision. It does not query. Dedup is 24 hours on the same account and the same capability set. Cooldown is 72 hours per capability, and it only applies after the dedup window, so the two mechanisms stay visible in the metrics: one duplicate, one cooldown, in the demo.

A deduped row does not add product demand. A cooldown row does. The second ask is a real later request. The first was already counted, and the chart counts the account’s ARR once anyway.

## 7. Intake

`quay/services/intake.py` is the only place a signal is born. Slack, the console form, and the demo all pass a `Draft`.

Account resolution order:

1. Slack team id on the account.
2. Email domain, including a contact-cache lookup when the event only has a user id.
3. A domain typed into the modal, for an internal solutions engineer filing on behalf of a customer.

On Slack Connect, the author’s team is preferred over the workspace that hosts the app. Otherwise every shared-channel message would attach to the vendor.

The service flushes the insert before side effects that must be visible to the next call. SQLAlchemy autoflush is on, so a cooldown row written by request N is visible when request N+1 checks the table inside the same session. The demo replays the whole queue in one transaction. That bug is easy to miss if you only test through HTTP, where each request commits.

## 8. Slack surfaces

`quay/slack/verify.py` checks the signature. Tests cover a missing header, a wrong HMAC, and a timestamp 301 seconds old.

`quay/slack/payloads.py` understands three body shapes Slack actually uses: JSON events, form-encoded slash commands, and form-encoded interactive payloads whose `payload` field is JSON.

`quay/slack/blocks.py` builds the modal and the card. The card’s buttons carry the signal id. Claim and Create Opportunity call `quay/services/actions.py`. Snooze from Slack opens a second modal. The console uses the same service and offers 4, 24, and 72 hours.

`quay/slack/client.py` posts to Slack only when `SLACK_BOT_TOKEN` is set. Otherwise it writes `slack_outbox` with mode `offline`. A live failure is also stored, and the signal is not rolled back. Losing a card is recoverable. Losing the request is not.

The manifest in `slack/manifest.yaml` is the contract for a marketplace install: command, two shortcuts, home tab, bot events, scopes, and interactivity URL.

## 9. CRM and backlog

`quay/crm.py` builds the Salesforce opportunity body and the HubSpot deal body as plain functions, so a test can read `LeadSource == "Quay"` without a network. The default provider is `mock`, which stores the Salesforce body. `salesforce` or `hubspot` with an empty token stores the same kind of body as `offline-mock`. A second create returns the existing row.

`quay/backlog.py` writes `demand_links` and a webhook row. The chart does not sum `arr_usd` off the link table, because two links for one account would double the dollars. It groups by demand key and sums distinct accounts.

Decision: the local database is the system of record. Vendors are projections. Product and sales share the signal id.

## 10. The fictional book and the queue

`quay/catalog/seed.py` is 18 companies on `.example` domains. Names, ARR, and renewal dates are chosen so the score bands show up: a near-renewal enterprise SSO blocker caps at 100, a growth account can still route when the renewal is close, a starter “csv export” stays in the log, and “love the product” is noise.

`quay/demo/scenarios.py` is a script, not a random generator. One Halcyon GDPR note is 30 hours old so the follow-up is a cooldown rather than a duplicate. One Copperline SSO note is 45 minutes old and unclaimed so escalation fires. The last scenario repeats an event id so the replay counter moves.

```bash
make demo
```

The command prints the funnel and writes `docs/demo-metrics.json`. The test in `tests/test_demo.py` locks the business counts. Latency is only bounded, because a millisecond changes between laptops.

## 11. The console

`quay/console/` is static HTML, CSS, and JavaScript served by FastAPI. It is the operator surface: queue, inbox, ARR-weighted demand, accounts, audit, and the Slack card.

The card is rendered from the stored Block Kit payload, and the buttons call the JSON API. That is the same action service Slack calls. There is a loading state, an error state, and an empty state that offers to load the synthetic dataset.

The banner says the data is synthetic and cannot be dismissed. That is a product decision, not a decoration.

```bash
make serve
```

Then open http://127.0.0.1:8741.

## 12. Tests, Ruff, CI, Docker

`tests/conftest.py` gives every test its own SQLite file and the pinned clock. Signature tests do not need the catalog. Slack flow tests seed it. Idempotency tests call the service directly so they can backdate a row, which the public HTTP API does not allow.

```bash
make ci
```

`.github/workflows/ci.yml` runs the same two commands on Ubuntu with Python 3.12.

The Dockerfile runs as a non-root user after the entrypoint fixes volume ownership. Compose publishes port 8741. A Postgres service is behind the `postgres` profile so the default `docker compose up` stays on SQLite.

## 13. What was deliberately left out

- No login. The console is an internal tool in this version. Putting auth in front of fictional data would only hide the product.
- No live LLM call in the demo. The adapter exists and fails closed.
- No Socket Mode. The Events API is what a listed Slack app uses.
- No second design system. The console is one CSS file.

If you change a point value in `rules.yaml`, run `make demo` and then `pytest`. The demo test will tell you which published number moved. Update the README only after that, and only with the new measured figure.
