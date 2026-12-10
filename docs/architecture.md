# Architecture

The README is the walkthrough: plain-English summary, file-by-file data flow, synthetic data, and the measured funnel. This page is the operator view of the same design. Decision notes are in [decisions.md](decisions.md). The numbers in the README are the ones in `docs/demo-metrics.json`.

Quay is a single FastAPI process. Slack, the operator console, scoring, and the CRM projection share one database transaction per request.

## Boundaries

The intake service is the only writer of a new signal. Slack routes, the console form, and the demo runner all build a `Draft` and call it. Scoring and routing are pure functions: they do not touch the database. The service loads the account, the recent signals, and the cooldown rows, then asks those functions what to do.

That split is what makes the tests fast. A score can be checked without Slack. A cooldown decision can be checked without SQL. The HTTP tests exist to prove the signature check and the payload parsers, which are the parts that fail in production when a byte changes.

## Request path

1. Verify the Slack signature when the caller is Slack. Console calls are same-origin and are not signed.
2. Resolve the account by Slack team id, then by email domain, then by an explicit domain hint. On a Slack Connect message the author’s team wins over the host team, because the host is often the vendor.
3. Classify. The deterministic rules own urgency and the blocker flag. An optional LLM may add a capability from a fixed allow-list. It cannot downgrade a blocker.
4. Score from `rules.yaml`. Only the highest ARR band, seat band, and renewal band apply. The total is capped at 100, and the raw total is kept as `score_capped`.
5. Decide.
   - Same account, same capability set, inside 24 hours: `deduped`. No card, no extra demand.
   - Same account and any overlapping capability inside 72 hours, after the dedup window: `cooldown`. Demand is recorded, the owner is not paged again.
   - Score at least 60: `routed`. Card to `#expansion-signals`, the AE, and the CSM when renewal is inside 90 days.
   - Score at least 35: `queued`. Card to the channel only.
   - Otherwise: `logged`. Backlog only.
   - No commercial intent: `noise`.
6. Insert the signal. A repeated Slack `event_id` hits the unique key and is recorded as `replay_ignored`.
7. Fan out the card to the outbox and the backlog payload to `webhook_deliveries`.

`disposition` is the routing decision and does not change. `status` moves later to `claimed`, `opportunity_created`, `snoozed`, or `escalated`.

## Escalation

On startup, and at the end of the demo, Quay looks for signals whose status is still `routed`, which have no claim, and whose `routed_at` is older than `escalation_minutes` (30 in the default rules). Those become `escalated` and a second card is queued. Queued signals are not escalated, because nobody was paged. Snoozed and claimed signals are not escalated.

The demo clock is pinned so this rule is visible: one Copperline SSO signal is planted 45 minutes before the clock and is the one that escalates.

## CRM and backlog

Quay’s database is the shared record. Salesforce, HubSpot, Linear, and Jira are projections.

- `CRM_PROVIDER=mock` writes a Salesforce opportunity body with mode `mock`.
- `salesforce` or `hubspot` without a token writes the live payload shape with mode `offline-mock`.
- A token posts to the vendor API. A failed post does not mark the signal as created. The audit row is `crm_failed`.
- Creating the same opportunity twice returns the existing external id.
- Demand links are unique on `(signal_id, demand_key)`. ARR rollup counts each account once.
- A named product (Salesforce, Snowflake, Workday, HubSpot, NetSuite) becomes its own demand key. The generic `enterprise_connector` capability still scores, but it does not double-count in the chart.

The illustrative amount is a planning fraction from the rules file, not a forecast. Blocker plus an enterprise capability uses 18% of ARR. The card says “illustrative”.

## Slack application shape

The manifest at `slack/manifest.yaml` declares:

- `/request-feature`
- a global shortcut and a message shortcut
- App Home
- events: `app_mention`, `message.channels`, `message.groups`, `app_home_opened`
- interactivity for the modal and the card buttons

Signature verification uses the raw body, a five-minute timestamp window, and `hmac.compare_digest`. The console’s Claim, Create Opportunity, and Snooze buttons call the same action service as the Block Kit buttons. Snooze from Slack opens a modal for 4, 24, or 72 hours. The console snooze control offers the same choices.

With no bot token, `views.open`, `chat.postMessage`, `chat.update`, and `views.publish` are stored in `slack_outbox` with mode `offline`.

## Audit log

`audit_events` has no update path in the service layer. The ORM raises on update or delete. The migration also installs a database trigger, so a bulk SQL update cannot rewrite history. Postgres gets the same rule as a PL/pgSQL trigger. SQLite gets `RAISE(ABORT)`.

## Failure behavior

- Bad Slack signature: 401, nothing written.
- Invalid modal seats: 200 with `response_action: errors`, nothing written.
- Unknown signal on a button: Slack gets 200 so it does not retry forever. The console gets 404.
- CRM network failure: 502, audit `crm_failed`, no opportunity row.
- Backlog network failure: the signal still routes. The delivery row is `error`.
- Missing migration: console APIs return 503 with the command to migrate.

## Synthetic data

Every seeded account has `synthetic=true` and an `.example` domain. Cards carry the line “Synthetic demo signal. Not a live customer.” when `QUAY_SYNTHETIC_ONLY` is true, which is the default. The console banner cannot be dismissed.
