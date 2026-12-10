# Design decisions

These match the README. They explain why the code is shaped this way. They do not add behavior.

## Rules instead of a model

A seller has to defend the score on a call. `quay/scoring/rules.yaml` holds every point value, and `quay/scoring/engine.py` only looks those values up. Reason codes travel with the signal. A trained model would hide the reason and would not be reproducible offline.

## The classifier cannot be talked out of a blocker

`quay/classifier/engine.py` owns urgency and the blocker flag. An optional LLM may add a capability from `ALLOWED_LLM_CAPABILITIES`. Unknown labels are dropped. The demo does not call a model. The point is that a helpful model must not turn “SSO is blocking the rollout” into a low-urgency feature request.

## Disposition and status are separate

`disposition` is the routing decision and is not updated later. `status` becomes claimed, snoozed, escalated, or opportunity created. If only status were stored, a claimed signal would disappear from the routed count in `quay/services/metrics.py`.

## Dedup and cooldown do different jobs

Dedup is the same account and capability set inside 24 hours. It does not add another product-demand row. Cooldown is 72 hours per capability so the account executive is not paged again. A cooldown repeat still records demand, and the ARR chart counts each account once, so the dollars do not double. Both windows live in the rules file.

## The database is the shared record

`quay/crm.py` and `quay/backlog.py` are projections. Salesforce, HubSpot, Linear, and Jira receive a payload when credentials exist. Otherwise the same payload is stored locally with mode `mock` or `offline-mock`. One signal id is the join between sales and product.

## The score caps at 100

Enterprise tier, a near renewal, a blocker, and several capabilities would otherwise stack past any threshold and make every large account look identical. The cap is in the rules file. The uncapped total is kept on the reason `score_capped` so the card can show that the number was cut.

## Bands do not stack

ARR, seats, and renewal each contribute the single highest matching band. A $480,000 account gets the $250k band, not the $100k band as well. Stacking would reward the same fact twice.

## Slack Connect uses the author’s team

`quay/slack/payloads.py` prefers `user_team` over the host workspace. The host is often the vendor. Mapping the host would attach the customer’s request to the wrong account.

## Idempotency is the Slack event id

`signals.external_event_id` is unique. Slack retries the same event. `quay/services/intake.py` returns the original row and writes `replay_ignored` instead of a second signal.

## The audit log cannot be edited

Sales and product will disagree about what was routed. `audit_events` rejects updates and deletes in the ORM and with a database trigger in `alembic/versions/0001_initial.py`.

## The demo clock is pinned

`QUAY_AS_OF=2026-12-02` makes “now” 15:00 UTC on that date. Renewal bands and the 30-minute escalation window stay stable. A deployment with a real catalog leaves the variable unset. The 30-minute window is short on purpose so one seeded, unclaimed signal escalates during `python -m quay.demo.run`.

## Telemetry is off and OpenTelemetry is pinned

FastAPI 0.165 calls `get_logger` with positional arguments. OpenTelemetry 1.46 made those arguments keyword-only, which broke TestClient. `pyproject.toml` pins `opentelemetry-api>=1.44,<1.46`, and `quay/app.py` turns tracing, metrics, and logs off.

## What this project is not

It is not a data-science model, not a production CRM integration, and not a customer dataset. The roles it demonstrates are GTM Engineer, Data Engineer, Data Analyst, and, narrowly, AI Engineer for the allow-listed LLM adapter.
