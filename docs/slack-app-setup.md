# Slack app setup

Quay speaks Slack’s HTTP APIs: slash commands, shortcuts, interactive modals, Block Kit buttons, App Home, and the Events API. Socket Mode is not the path this app is built for. You need a public HTTPS URL for a real workspace. The demo does not.

The manifest is [`slack/manifest.yaml`](../slack/manifest.yaml). It uses `https://example.com` as a placeholder.

## 1. Create the app

1. Open [api.slack.com/apps](https://api.slack.com/apps) and choose **Create New App**, then **From a manifest**.
2. Paste `slack/manifest.yaml`.
3. Replace every `https://example.com` with your public base, the same value as `PUBLIC_BASE_URL`, with no trailing slash. The three URLs are:
   - `POST /slack/commands`
   - `POST /slack/interactions`
   - `POST /slack/events`
   - `GET /slack/oauth/callback` is the redirect, not a Slack request URL.
4. Create the app. Slack will show the signing secret. Put it in `SLACK_SIGNING_SECRET`. Do not commit it.

## 2. Install it

Set `SLACK_CLIENT_ID` and `SLACK_CLIENT_SECRET` from the app’s Basic Information page. Restart Quay and open `/slack/install`.

Quay generates a `state` value, stores it, and sends you to Slack’s OAuth v2 authorize URL with the bot scopes in the manifest. The callback exchanges the code at `oauth.v2.access`, stores the bot token on `installations`, and does not print the token. The `state` row is deleted so it cannot be replayed.

If the client id is empty, `/slack/install` explains that the process is in demo mode and links back to the console. That is the expected offline behavior.

## 3. Events and the five-minute clock

Slack signs every request, including `url_verification`. Quay checks:

```
v0:{X-Slack-Request-Timestamp}:{raw body}
```

with HMAC-SHA256 and the signing secret. A timestamp more than 300 seconds from the process clock is rejected. If your proxy buffers the body or rewrites it, the signature will not match. Terminate TLS in front of Uvicorn and forward the raw body unchanged.

When Slack retries, it sends `X-Slack-Retry-Num`. Quay still verifies the signature. The unique `event_id` makes the retry a no-op and writes `replay_ignored`.

Subscribe the bot to the events in the manifest. Invite the bot to `#expansion-signals` or `chat.postMessage` returns `not_in_channel`.

For Slack Connect, the message event should include the author’s team. Quay prefers `event.user_team`, then `event.team`, then the payload `team_id`. Mapping the host workspace instead of the customer is the usual mistake. The test `test_shared_channel_event_uses_the_author_team` locks the preference.

## 4. What each surface does

| Surface | Behavior |
| --- | --- |
| `/request-feature` | Opens the request modal. The command text prefills the detail field |
| Global shortcut “Request a feature” | Same modal |
| Message shortcut “Route as expansion signal” | Classifies that message and routes it |
| Modal submit | Validates seats, then runs intake |
| Card buttons | Claim and Create Opportunity run immediately. Snooze opens a 4 / 24 / 72 hour modal |
| App Home | Counts open routed, queued, and escalated signals |

## 5. Try it without a public URL

`make demo` and `make serve` exercise the same parsers and the same action service. The console’s Slack card buttons call Claim, Create Opportunity, and Snooze. The outbox shows the `views.open` and `chat.postMessage` bodies that a token would have sent.

A tunnel such as a cloudflared or ngrok HTTPS URL is enough for a developer workspace. Point the manifest at that origin, set the signing secret, and reinstall. Keep the catalog synthetic until you mean to connect a real account list.
