# Security

## What this repository is

Quay is an offline-first demo of a Slack and CRM routing service. The account catalog is fictional. Do not load real customer data into it without reviewing the notes below.

## Supported deployment notes

- Set `SLACK_SIGNING_SECRET` to the secret from the Slack app. The default `demo-signing-secret` is for local signature tests. `QUAY_ENV=production` logs a warning when that default is still in use. Requests with a bad signature are rejected with 401.
- Slack signatures cover the raw body and expire after five minutes.
- Bot tokens and OAuth client secrets belong in the environment or in `installations`, not in git, logs, or the console API. The OAuth callback page does not echo the token. The `raw` installation payload omits it.
- CRM and backlog tokens are read from the environment and sent only to the vendor URL for that adapter. Empty tokens stay in offline mock and do not open a socket.
- The optional LLM adapter sends request text to the URL in `QUAY_LLM_BASE_URL`. Leave it empty unless you intend that. The model cannot override urgency. Unknown capability labels are dropped.
- `audit_events` is append-only at the ORM and in the database. Do not grant the application role `UPDATE` or `DELETE` on that table if you split database roles.

## Reporting a vulnerability

Contact the repository maintainer in private. Do not open a public issue that includes a live signing secret, bot token, or customer payload. This repository does not publish a security inbox. Replace this paragraph with a monitored address before a public launch.

There is no bug bounty.

## Out of scope

The demo signing secret, the fictional catalog, and the local SQLite file are not production secrets. Findings that require the default secret to still be deployed on a public host are misconfiguration, and the fix is to rotate it.
