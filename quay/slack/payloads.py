"""Parse Slack command, event, modal, and shortcut payloads into plain dicts."""

from __future__ import annotations

import json
import urllib.parse
from typing import Any


class ModalError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("modal validation failed")
        self.errors = errors


REQUEST_CALLBACK = "feature_request_modal"
SNOOZE_CALLBACK = "snooze_modal"
ROUTE_MESSAGE_CALLBACK = "route_message_shortcut"
GLOBAL_SHORTCUT_CALLBACK = "request_feature_shortcut"

_CATEGORIES = {"feature", "integration", "marketplace", "upgrade"}
_URGENCIES = {"low", "medium", "high", "blocker"}


def parse_body(body: bytes, content_type: str) -> dict[str, Any]:
    ctype = (content_type or "").lower()
    if "application/json" in ctype or body[:1] in (b"{", b"["):
        parsed = json.loads(body.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("slack payload must be an object")
        return parsed
    form = urllib.parse.parse_qs(body.decode("utf-8"), keep_blank_values=True)
    if "payload" in form:
        payload = json.loads(form["payload"][0])
        if not isinstance(payload, dict):
            raise ValueError("interaction payload must be an object")
        return payload
    return {key: values[0] if len(values) == 1 else values for key, values in form.items()}


def _selected(values: dict[str, Any], block: str, action: str) -> str | None:
    block_state = values.get(block) or {}
    element = block_state.get(action) or {}
    option = element.get("selected_option") or {}
    value = option.get("value")
    return str(value) if value else None


def _text(values: dict[str, Any], block: str, action: str) -> str:
    block_state = values.get(block) or {}
    element = block_state.get(action) or {}
    return str(element.get("value") or "").strip()


def _checked(values: dict[str, Any], block: str, action: str) -> bool:
    block_state = values.get(block) or {}
    element = block_state.get(action) or {}
    options = element.get("selected_options") or []
    return any(str(option.get("value")) == "yes" for option in options)


def parse_request_modal(payload: dict[str, Any]) -> dict[str, Any]:
    view = payload.get("view") or {}
    if view.get("callback_id") != REQUEST_CALLBACK:
        raise ModalError({"view": "Unexpected modal."})
    values = (view.get("state") or {}).get("values") or {}
    errors: dict[str, str] = {}
    category = _selected(values, "category_block", "category")
    urgency = _selected(values, "urgency_block", "urgency")
    if category not in _CATEGORIES:
        errors["category_block"] = "Choose a category."
    if urgency not in _URGENCIES:
        errors["urgency_block"] = "Choose an urgency."
    seats_raw = _text(values, "seats_block", "seats")
    seats: int | None = None
    if seats_raw:
        if not seats_raw.isdigit():
            errors["seats_block"] = "Enter a whole number of seats."
        else:
            seats = int(seats_raw)
    detail = _text(values, "detail_block", "detail")
    if not detail:
        errors["detail_block"] = "Describe the request."
    if errors:
        raise ModalError(errors)
    metadata: dict[str, Any] = {}
    raw_meta = view.get("private_metadata") or ""
    if raw_meta:
        try:
            loaded = json.loads(raw_meta)
            if isinstance(loaded, dict):
                metadata = loaded
        except json.JSONDecodeError:
            metadata = {}
    user = payload.get("user") or {}
    team = payload.get("team") or {}
    return {
        "category": category,
        "urgency": urgency,
        "blocker": _checked(values, "blocker_block", "blocker"),
        "seats_affected": seats,
        "capability_text": _text(values, "capability_block", "capability"),
        "detail": detail,
        "domain_hint": _text(values, "domain_block", "domain") or None,
        "team_id": team.get("id") or metadata.get("team_id"),
        "channel_id": metadata.get("channel_id"),
        "user_id": user.get("id"),
        "user_name": user.get("name") or user.get("username"),
    }


def parse_snooze_modal(payload: dict[str, Any]) -> dict[str, Any]:
    view = payload.get("view") or {}
    if view.get("callback_id") != SNOOZE_CALLBACK:
        raise ModalError({"view": "Unexpected modal."})
    values = (view.get("state") or {}).get("values") or {}
    hours_raw = _selected(values, "hours_block", "hours")
    if hours_raw not in {"4", "24", "72"}:
        raise ModalError({"hours_block": "Choose 4, 24, or 72 hours."})
    try:
        metadata = json.loads(view.get("private_metadata") or "{}")
    except json.JSONDecodeError as exc:
        raise ModalError({"view": "Missing signal."}) from exc
    signal_id = str(metadata.get("signal_id") or "")
    if not signal_id:
        raise ModalError({"view": "Missing signal."})
    user = payload.get("user") or {}
    return {
        "signal_id": signal_id,
        "hours": int(hours_raw),
        "user_name": user.get("name") or user.get("username") or user.get("id") or "slack",
    }


def parse_block_action(payload: dict[str, Any]) -> dict[str, Any]:
    actions = payload.get("actions") or []
    action = actions[0] if actions else {}
    user = payload.get("user") or {}
    return {
        "action_id": action.get("action_id"),
        "signal_id": action.get("value"),
        "trigger_id": payload.get("trigger_id"),
        "user_id": user.get("id"),
        "user_name": user.get("name") or user.get("username") or user.get("id") or "slack",
    }


def event_author_team(payload: dict[str, Any]) -> str | None:
    """Prefer the message author's team so Slack Connect maps to the customer account."""
    event = payload.get("event") or {}
    return event.get("user_team") or event.get("team") or payload.get("team_id")


def shared_channel(payload: dict[str, Any]) -> bool:
    event = payload.get("event") or {}
    channel = payload.get("channel") or {}
    return bool(
        event.get("is_ext_shared_channel")
        or payload.get("is_ext_shared_channel")
        or channel.get("is_ext_shared_channel")
    )
