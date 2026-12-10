"""Slack signature checks: valid, missing, forged, and stale timestamps."""

from __future__ import annotations

import json
import time

from tests.conftest import sign


def test_url_verification_accepts_a_valid_signature(client) -> None:
    body = json.dumps({"type": "url_verification", "challenge": "chal-1"}).encode()
    response = client.post(
        "/slack/events", content=body, headers={**sign(body), "Content-Type": "application/json"}
    )
    assert response.status_code == 200
    assert response.json()["challenge"] == "chal-1"


def test_missing_signature_is_rejected(client) -> None:
    response = client.post("/slack/events", json={"type": "url_verification", "challenge": "x"})
    assert response.status_code == 401


def test_bad_signature_is_rejected(client) -> None:
    body = b'{"type":"url_verification","challenge":"x"}'
    headers = sign(body)
    headers["X-Slack-Signature"] = "v0=" + "ab" * 32
    response = client.post(
        "/slack/events", content=body, headers={**headers, "Content-Type": "application/json"}
    )
    assert response.status_code == 401


def test_stale_timestamp_is_rejected(client) -> None:
    body = b'{"type":"url_verification","challenge":"x"}'
    stale = str(int(time.time()) - 301)
    response = client.post(
        "/slack/events",
        content=body,
        headers={**sign(body, timestamp=stale), "Content-Type": "application/json"},
    )
    assert response.status_code == 401
