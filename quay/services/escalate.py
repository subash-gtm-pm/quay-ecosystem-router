"""Escalate routed signals that nobody claimed before the configured window.

Only status=routed is eligible. Queued items were never paged to an owner, and claimed or
snoozed items are already being handled. The demo window is 30 minutes so one seeded row escalates.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from quay.config import Settings
from quay.models import Account, Signal
from quay.scoring.engine import Rules
from quay.services.audit import audit
from quay.slack.blocks import expansion_card
from quay.slack.client import SlackClient


def run_escalations(session: Session, settings: Settings, rules: Rules, slack: SlackClient) -> list[str]:
    now = settings.clock()
    cutoff = now - timedelta(minutes=rules.escalation_minutes)
    rows = (
        session.query(Signal)
        .filter(
            Signal.status == "routed",
            Signal.routed_at.is_not(None),
            Signal.routed_at <= cutoff,
            Signal.claimed_at.is_(None),
        )
        .all()
    )
    escalated: list[str] = []
    for signal in rows:
        signal.status = "escalated"
        signal.escalated_at = now
        signal.updated_at = now
        account = session.get(Account, signal.account_id) if signal.account_id else None
        signal.card_payload = expansion_card(
            signal,
            account,
            as_of=settings.as_of_date(),
            synthetic=bool(signal.synthetic or settings.quay_synthetic_only),
        )
        audit(
            session,
            signal_id=signal.id,
            action="escalated",
            actor="quay",
            payload={"routed_at": signal.routed_at.isoformat() if signal.routed_at else None},
            when=now,
        )
        slack.deliver_card(session, signal, account, when=now)
        escalated.append(signal.id)
    return escalated
