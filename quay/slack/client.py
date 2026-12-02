"""Slack Web API client. With no bot token every call is stored in the local outbox."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy.orm import Session

from quay.config import Settings
from quay.models import SlackOutbox

log = logging.getLogger("quay.slack")


class SlackClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def token(self) -> str:
        return self.settings.slack_bot_token

    def post_message(
        self,
        session: Session,
        destination: str,
        blocks: list[dict[str, Any]],
        text: str,
        signal_id: str | None,
        *,
        when: Any,
    ) -> None:
        body = {"channel": destination, "text": text, "blocks": blocks}
        self._call(session, "chat.postMessage", destination, body, signal_id, when)

    def views_open(self, session: Session, trigger_id: str, view: dict[str, Any], *, when: Any) -> None:
        body = {"trigger_id": trigger_id, "view": view}
        self._call(session, "views.open", trigger_id, body, None, when)

    def views_publish(self, session: Session, user_id: str, view: dict[str, Any], *, when: Any) -> None:
        body = {"user_id": user_id, "view": view}
        self._call(session, "views.publish", user_id, body, None, when)

    def update_message(self, session: Session, signal: Any, *, when: Any) -> None:
        card = signal.card_payload or {}
        body = {
            "channel": signal.route_channel,
            "text": card.get("text") or signal.title,
            "blocks": card.get("blocks") or [],
        }
        self._call(session, "chat.update", signal.route_channel, body, signal.id, when)

    def deliver_card(self, session: Session, signal: Any, account: Any | None, *, when: Any) -> None:
        card = signal.card_payload or {}
        blocks = card.get("blocks") or []
        text = card.get("text") or signal.title
        destinations: list[str] = []
        if signal.route_channel:
            destinations.append(signal.route_channel)
        if signal.page_owner and account is not None and account.ae_slack_id:
            destinations.append(account.ae_slack_id)
        if signal.route_csm and account is not None and account.csm_slack_id:
            destinations.append(account.csm_slack_id)
        for destination in destinations:
            self.post_message(session, destination, blocks, text, signal.id, when=when)

    def _call(
        self,
        session: Session,
        method: str,
        destination: str | None,
        body: dict[str, Any],
        signal_id: str | None,
        when: Any,
    ) -> None:
        mode = "offline"
        error: str | None = None
        if self.token:
            try:
                response = httpx.post(
                    f"https://slack.com/api/{method}",
                    headers={"Authorization": f"Bearer {self.token}"},
                    json=body,
                    timeout=5.0,
                )
                data = response.json()
                if response.is_success and data.get("ok"):
                    mode = "live"
                else:
                    error = str(data.get("error") or response.status_code)
            except (httpx.HTTPError, ValueError) as exc:
                error = exc.__class__.__name__
                log.warning("slack %s failed: %s", method, error)
        session.add(
            SlackOutbox(
                method=method,
                destination=destination,
                signal_id=signal_id,
                payload=body,
                mode=mode,
                error=error,
                created_at=when,
            )
        )
