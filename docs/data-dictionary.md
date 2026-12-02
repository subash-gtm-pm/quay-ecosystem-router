# Data dictionary

All timestamps are naive UTC. The demo clock is `2026-12-02 15:00:00` when `QUAY_AS_OF=2026-12-02`. Booleans are stored as integers on SQLite. JSON columns hold lists or objects.

The seed data is fictional. `accounts.synthetic` is true for every shipped row.

## accounts

The book of business a signal is matched to.

| Column | Meaning |
| --- | --- |
| `id` | Stable id, `acct_` plus a short name |
| `name` | Fictional company name |
| `domain` | Email domain, unique, `.example` in the seed |
| `slack_team_id` | Workspace id, unique, used before the email domain |
| `arr_usd` | Annual recurring revenue in dollars |
| `tier` | `starter`, `growth`, or `enterprise` |
| `renewal_date` | Contract renewal date |
| `ae_name`, `ae_slack_id` | Account executive. The Slack id is where a routed card is also sent |
| `csm_name`, `csm_slack_id` | Customer success manager, copied when renewal is inside 90 days |
| `seats` | Seats on the account. Scoring uses seats on the request, not this column |
| `industry`, `region` | Descriptive only |
| `synthetic` | True when the row is not a real customer |
| `created_at` | When the row was inserted |

## workspace_contacts

A small cache of the Slack users the demo knows, standing in for `users:read.email`.

| Column | Meaning |
| --- | --- |
| `team_id`, `user_id` | Unique together |
| `email` | Used when the event has a user id but no email |
| `display_name` | Shown as the requester when the payload has no name |

## signals

One captured request.

| Column | Meaning |
| --- | --- |
| `id` | `sig_` plus random hex |
| `external_event_id` | Slack `event_id`, shortcut id, or client idempotency key. Unique. Nulls are allowed |
| `source` | `app_mention`, `message`, `modal`, `shortcut`, `operator`, and similar |
| `disposition` | Routing decision: `noise`, `deduped`, `cooldown`, `logged`, `queued`, `routed`. Not updated later |
| `status` | Starts equal to disposition, then `claimed`, `opportunity_created`, `snoozed`, or `escalated` |
| `workspace_id`, `channel_id`, `user_id`, `user_name`, `user_email` | Who sent it |
| `domain` | Domain used for the account match |
| `shared_channel` | True for Slack Connect |
| `account_id` | Nullable foreign key |
| `category` | `feature`, `integration`, `marketplace`, `upgrade`, or null for noise |
| `title`, `detail`, `raw_text` | Title is the short label. Detail and raw text keep the request |
| `urgency` | `low`, `medium`, `high`, `blocker` |
| `blocker` | True when the ask blocks a rollout or expansion |
| `seats_affected` | Seats stated on the request |
| `capabilities` | Scoring capabilities such as `sso` or `enterprise_connector` |
| `demand_keys` | Chart keys. A named product replaces the generic connector |
| `intent_labels` | Which phrase groups matched |
| `multi_team` | Org-wide or multi-team language |
| `classifier_method` | `deterministic` or `deterministic+llm` |
| `score`, `score_band` | Capped score and `route`, `queue`, or `log` |
| `reasons` | List of `{code, points}` plus `uncapped` on `score_capped` |
| `arr_at_capture`, `tier_at_capture`, `renewal_at_capture` | Account facts frozen at intake |
| `route_owner`, `route_csm`, `route_channel`, `page_owner` | Who was notified |
| `duplicate_of` | Signal id this row collapsed into |
| `dedup_key` | `account|capabilities|category` |
| `card_payload` | Block Kit payload, when a card exists |
| `claimed_by`, `claimed_at` | First claim wins |
| `snooze_until` | When a snooze ends |
| `routed_at` | When the card was first queued. Escalation reads this |
| `escalated_at` | When the unclaimed window elapsed |
| `crm_provider`, `crm_opportunity_id` | Set when an opportunity exists |
| `illustrative_amount_usd` | Rule-of-thumb expansion dollars |
| `processing_ms` | Intake duration for this row |
| `synthetic` | Copied from the account, or from the process flag when unmapped |
| `occurred_at`, `created_at`, `updated_at` | The demo backdates `occurred_at` and `created_at` together |

## audit_events

Append-only. ORM events and database triggers reject update and delete.

| Column | Meaning |
| --- | --- |
| `id` | Monotonic integer |
| `signal_id` | Nullable for process-level rows |
| `action` | `captured`, `routed`, `queued`, `deduped`, `cooldown_suppressed`, `noise_ignored`, `replay_ignored`, `claimed`, `opportunity_created`, `crm_failed`, `snoozed`, `escalated` |
| `actor` | Who did it: a person, `slack`, `simulator`, or `quay` |
| `payload` | Small JSON context |
| `created_at` | When the row was written |

## cooldowns

| Column | Meaning |
| --- | --- |
| `account_key` | Account id, or `domain:{domain}` when the workspace is unknown |
| `capability` | Capability or category that was paged |
| `last_routed_at` | Start of the cooldown window |
| `signal_id` | The signal that last paged this pair |

Unique on `(account_key, capability)`.

## opportunities

One row per signal.

| Column | Meaning |
| --- | --- |
| `id` | `opp_` plus random hex |
| `signal_id` | Unique foreign key |
| `account_id` | Account the deal is for |
| `provider` | `mock`, `salesforce`, or `hubspot` |
| `external_id` | `mock_{signal}`, `offline_sf_{signal}`, `offline_hs_{signal}`, or the vendor id |
| `name`, `amount_usd`, `stage`, `owner_name` | Deal fields |
| `mode` | `mock`, `offline-mock`, or `live` |
| `payload` | Exact JSON that was or would be posted |
| `created_at` | When the row was written |

## demand_links

| Column | Meaning |
| --- | --- |
| `signal_id`, `demand_key` | Unique together |
| `account_id` | Nullable |
| `arr_usd` | Account ARR at link time. The chart recomputes distinct account ARR and does not sum this column |
| `created_at` | When the link was written |

## webhook_deliveries

The backlog fan-out, including offline payloads.

| Column | Meaning |
| --- | --- |
| `provider` | `mock`, `linear`, or `jira` |
| `target_url` | `mock://…`, `offline://…`, or a real URL |
| `signal_id` | Source signal |
| `payload` | Linear issue or Jira issue body |
| `status` | `mock`, `offline-mock`, `sent`, or `error` |
| `error` | Short failure text |
| `created_at` | When the attempt was recorded |

## slack_outbox

| Column | Meaning |
| --- | --- |
| `method` | `chat.postMessage`, `chat.update`, `views.open`, `views.publish` |
| `destination` | Channel, user id, or trigger id |
| `signal_id` | Nullable |
| `payload` | API body |
| `mode` | `offline` or `live` |
| `error` | Slack error code when a live call failed and was kept local |
| `created_at` | When the call was recorded |

## installations

One row per Slack workspace that completes OAuth. `bot_token` stays in this table and is not returned by the console API. `raw` stores team, scope, and app id, not the token.

## oauth_states

Single-use `state` values for the OAuth redirect. Deleted when the callback is hit.

## app_home_snapshots

The view published for `app_home_opened`. The console preview rebuilds the home tab from the live queue rather than trusting an old snapshot.
