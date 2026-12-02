# Runbook

Quay is one process and one database. This page is how to run it, how to tell mock from live, and what to do when a card or a deal looks wrong.

## Start and stop

From the repository root:

```bash
make demo    # reset SQLite, migrate, replay the fictional queue, print metrics
make serve   # http://127.0.0.1:8741 with the demo clock pinned
```

Docker:

```bash
docker compose up --build
```

The compose file keeps SQLite on the `quaydata` volume. The entrypoint migrates and, when the catalog is empty, replays the demo. A second start does not duplicate the queue.

Stop with Ctrl-C, or `docker compose down`. The volume remains until `docker compose down -v`.

## Demo clock versus a real clock

`QUAY_AS_OF=2026-12-02` freezes “now” at 15:00 UTC on that date. Renewal bands and the 30-minute escalation window are computed from that instant. Leave the variable unset only when the catalog is real and you want the wall clock. Do not point a real clock at the shipped demo rows: they are dated December 2026 and will all look overdue or already escalated later.

## Promote an adapter from mock to live

1. Set a real `SLACK_SIGNING_SECRET`. The production environment logs a warning if the demo secret is still set.
2. Create the Slack app from `slack/manifest.yaml`. Replace `https://example.com` with `PUBLIC_BASE_URL`. See [slack-app-setup.md](slack-app-setup.md).
3. Set `SLACK_BOT_TOKEN`. New cards go to Slack and are still copied to `slack_outbox` with mode `live`.
4. For Salesforce, set `CRM_PROVIDER=salesforce`, `SALESFORCE_INSTANCE_URL`, and `SALESFORCE_ACCESS_TOKEN`. Until both are set, opportunities stay `offline-mock` and the payload is stored.
5. For HubSpot, set `CRM_PROVIDER=hubspot` and `HUBSPOT_ACCESS_TOKEN`.
6. For Linear, set `BACKLOG_PROVIDER=linear` and `LINEAR_WEBHOOK_URL`.
7. For Jira, set `BACKLOG_PROVIDER=jira`, `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, and `JIRA_PROJECT_KEY`.

A failed CRM call returns 502 to the console and writes `crm_failed`. The signal stays claimable. A failed backlog call does not block the card.

## Postgres

```bash
docker compose --profile postgres up -d postgres
pip install -e ".[postgres]"
export DATABASE_URL=postgresql+psycopg://quay:quay@127.0.0.1:54329/quay
alembic upgrade head
```

`make demo` on Postgres drops the Quay tables and the audit function, then migrates and reseeds. Do not point it at a database you need to keep.

The audit trigger on Postgres rejects update and delete. Grant the application role `INSERT` and `SELECT` on `audit_events` only, if you split roles later.

## Backup

SQLite:

```bash
sqlite3 var/quay.db ".backup var/quay-backup.db"
```

Take the backup while the process is running. SQLite’s backup API is safe. Copying the file directly during a write is not.

Postgres: `pg_dump` the database named in `DATABASE_URL`.

## Read a signal

```bash
sqlite3 var/quay.db "SELECT id, disposition, status, score, route_owner FROM signals ORDER BY score DESC LIMIT 10;"
sqlite3 var/quay.db "SELECT action, actor, signal_id FROM audit_events ORDER BY id DESC LIMIT 20;"
```

The console Audit view shows the same rows. Do not `UPDATE` or `DELETE` the audit table. The trigger will abort the statement.

## When a seller says they did not get the card

1. Find the signal. If `disposition` is `noise`, `deduped`, `cooldown`, or `logged`, no owner was paged. The reason codes are on the row.
2. If `disposition` is `routed` and `slack_outbox.mode` is `offline`, the bot token is empty. The card is in the outbox and in the console preview.
3. If mode is `live` and `error` is set, Slack rejected the call. `not_in_channel` means the bot has not joined `#expansion-signals`. `invalid_auth` means the token is wrong.
4. If status is `escalated`, the card was sent and nobody claimed it before the window. The second outbox row is the escalation.

## When product and sales disagree on the count

The chart sums distinct account ARR per demand key. Two requests from Northline for SSO count as two requests and one ARR. A deduped replay does not add a demand link. A cooldown repeat does, because it is a later ask. Quote `docs/demo-metrics.json` rather than a screenshot when you need the measured funnel.

## Incident: signing secret leaked

1. Rotate the secret in the Slack app configuration and in `SLACK_SIGNING_SECRET`.
2. Restart the process. Requests signed with the old secret start failing closed with 401.
3. The secret is not written to the audit log or the outbox. Confirm that before you paste logs anywhere.

## Incident: bot token leaked

1. Reinstall or regenerate the bot token in Slack.
2. Update `SLACK_BOT_TOKEN` and the `installations.bot_token` row for that workspace.
3. Restart. Old tokens fail Slack calls; Quay records the error and keeps the signal.

## Health

`GET /health` returns the database, CRM mode, Slack mode, and version. `database: missing` means migrate has not been run. The process itself is up.
