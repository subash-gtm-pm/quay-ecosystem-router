"""App Home view. Published on app_home_opened and stored for the console preview."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from quay.config import Settings
from quay.models import Signal


def build_home_view(session: Session, settings: Settings) -> dict[str, Any]:
    rows = (
        session.query(Signal)
        .filter(Signal.status.in_(("routed", "queued", "escalated")))
        .order_by(Signal.score.desc(), Signal.created_at.desc())
        .limit(5)
        .all()
    )
    blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": "Quay"}},
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"*{len(rows)}* open expansion signals are waiting in the routed, "
                    "queued, or escalated states."
                ),
            },
        },
    ]
    if settings.quay_synthetic_only:
        blocks.append(
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": "Synthetic demo catalog. These are not live customers.",
                    }
                ],
            }
        )
    if not rows:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "Nothing is waiting. New marketplace asks will land here.",
                },
            }
        )
    for row in rows:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*{row.score}* · {row.title}\n{row.status}",
                },
            }
        )
    blocks.append(
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "action_id": "open_request_modal",
                    "text": {"type": "plain_text", "text": "Request a feature"},
                    "value": "home",
                }
            ],
        }
    )
    return {"type": "home", "blocks": blocks}
