"""Slack command, modal, event, shortcut, and App Home flows against the synthetic catalog."""

from __future__ import annotations

import json
from urllib.parse import urlencode

from tests.conftest import sign


def _post(client, path: str, body: bytes, content_type: str):
    headers = sign(body)
    headers["Content-Type"] = content_type
    return client.post(path, content=body, headers=headers)


def test_slash_command_opens_a_modal(client) -> None:
    body = urlencode(
        {
            "command": "/request-feature",
            "text": "SSO for the renewal",
            "trigger_id": "trig-1",
            "channel_id": "C1",
            "team_id": "T_NORTH",
            "user_id": "U1",
            "user_name": "helen",
        }
    ).encode()
    response = _post(client, "/slack/commands", body, "application/x-www-form-urlencoded")
    assert response.status_code == 200
    assert "form" in response.json()["text"].lower()
    outbox = client.get("/api/outbox")
    assert outbox.status_code == 200
    methods = [row["method"] for row in outbox.json()]
    assert "views.open" in methods


def test_modal_submission_parses_and_creates_a_signal(seeded) -> None:
    payload = {
        "type": "view_submission",
        "trigger_id": "trig-modal",
        "user": {"id": "U_MARLOW", "name": "samuel"},
        "team": {"id": "T_MARLOW"},
        "view": {
            "callback_id": "feature_request_modal",
            "private_metadata": json.dumps({"channel_id": "C_MARLOW"}),
            "state": {
                "values": {
                    "category_block": {"category": {"selected_option": {"value": "integration"}}},
                    "urgency_block": {"urgency": {"selected_option": {"value": "blocker"}}},
                    "blocker_block": {"blocker": {"selected_options": [{"value": "yes"}]}},
                    "seats_block": {"seats": {"value": "190"}},
                    "capability_block": {"capability": {"value": "SCIM provisioning"}},
                    "domain_block": {"domain": {"value": ""}},
                    "detail_block": {"detail": {"value": "SCIM is blocking the yard rollout."}},
                }
            },
        },
    }
    body = urlencode({"payload": json.dumps(payload)}).encode()
    response = _post(seeded, "/slack/interactions", body, "application/x-www-form-urlencoded")
    assert response.status_code == 200
    assert response.json()["response_action"] == "clear"
    signals = seeded.get("/api/signals").json()
    created = [row for row in signals if row["source"] == "modal"]
    assert created
    signal = created[0]
    assert signal["blocker"] is True
    assert signal["seats_affected"] == 190
    assert signal["account_name"] == "Marlow Freight"
    assert "scim" in signal["capabilities"]
    assert signal["score"] >= 60


def test_bad_seat_count_returns_a_modal_error(client) -> None:
    payload = {
        "type": "view_submission",
        "user": {"id": "U1", "name": "a"},
        "team": {"id": "T_NORTH"},
        "view": {
            "callback_id": "feature_request_modal",
            "private_metadata": "{}",
            "state": {
                "values": {
                    "category_block": {"category": {"selected_option": {"value": "feature"}}},
                    "urgency_block": {"urgency": {"selected_option": {"value": "low"}}},
                    "seats_block": {"seats": {"value": "many"}},
                    "detail_block": {"detail": {"value": "A real note."}},
                }
            },
        },
    }
    body = urlencode({"payload": json.dumps(payload)}).encode()
    response = _post(client, "/slack/interactions", body, "application/x-www-form-urlencoded")
    assert response.status_code == 200
    assert "seats_block" in response.json()["errors"]


def test_shared_channel_event_uses_the_author_team(seeded) -> None:
    payload = {
        "type": "event_callback",
        "event_id": "Ev-connect-1",
        "team_id": "T_VENDOR",
        "event": {
            "type": "message",
            "user": "U_LUMEN",
            "text": "The Salesforce connector is a blocker for rolling this out org-wide.",
            "channel": "CSHARED",
            "channel_type": "group",
            "user_team": "T_LUMEN",
            "is_ext_shared_channel": True,
            "ts": "1700000000.000100",
        },
    }
    body = json.dumps(payload).encode()
    response = _post(seeded, "/slack/events", body, "application/json")
    assert response.status_code == 200
    signals = seeded.get("/api/signals").json()
    signal = next(row for row in signals if row["external_event_id"] == "Ev-connect-1")
    assert signal["account_name"] == "Lumenfield Health"
    assert signal["shared_channel"] is True
    assert signal["disposition"] == "routed"
    assert signal["card"]["blocks"]


def test_message_shortcut_routes_the_message(seeded) -> None:
    payload = {
        "type": "message_action",
        "callback_id": "route_message_shortcut",
        "trigger_id": "trig-shortcut",
        "user": {"id": "U_WEST", "name": "andre"},
        "team": {"id": "T_WEST"},
        "channel": {"id": "C_WEST"},
        "message": {"text": "We need the Snowflake connector for 120 seats.", "ts": "9.9"},
    }
    body = urlencode({"payload": json.dumps(payload)}).encode()
    response = _post(seeded, "/slack/interactions", body, "application/x-www-form-urlencoded")
    assert response.status_code == 200
    signals = seeded.get("/api/signals").json()
    assert any(row["source"] == "shortcut" and row["account_name"] == "Westferry Capital" for row in signals)


def test_app_home_opened_publishes_a_view(seeded) -> None:
    payload = {
        "type": "event_callback",
        "event_id": "Ev-home",
        "team_id": "T_NORTH",
        "event": {"type": "app_home_opened", "user": "U_NORTH"},
    }
    body = json.dumps(payload).encode()
    response = _post(seeded, "/slack/events", body, "application/json")
    assert response.status_code == 200
    home = seeded.get("/api/app-home").json()["view"]
    assert home["type"] == "home"
    assert any(block["type"] == "header" for block in home["blocks"])


def test_console_shell_is_served(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Synthetic dataset" in response.text
    assert "Quay" in response.text
