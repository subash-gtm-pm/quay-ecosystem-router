"""Claim, opportunity, and snooze. The same service backs Slack buttons and the console."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from quay.config import Settings
from quay.crm import CRMWrite, build_crm
from quay.models import Account, Opportunity, Signal
from quay.scoring.engine import Rules
from quay.services.audit import audit
from quay.slack.blocks import expansion_card
from quay.slack.client import SlackClient

CLOSED = {"noise", "deduped"}


class ActionError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class ActionService:
    def __init__(self, settings: Settings, rules: Rules, slack: SlackClient) -> None:
        self.settings = settings
        self.rules = rules
        self.slack = slack
        self.crm = build_crm(settings)

    def claim(self, session: Session, signal_id: str, actor: str) -> tuple[Signal, bool]:
        signal = self._get(session, signal_id)
        # A second claim must not write another audit row or steal the first owner.
        if signal.claimed_by:
            return signal, True
        now = self.settings.clock()
        signal.claimed_by = actor
        signal.claimed_at = now
        if signal.status != "opportunity_created":
            signal.status = "claimed"
        signal.snooze_until = None
        signal.updated_at = now
        audit(
            session,
            signal_id=signal.id,
            action="claimed",
            actor=actor,
            payload={"status": signal.status},
            when=now,
        )
        self._refresh(session, signal, now)
        return signal, False

    def create_opportunity(
        self, session: Session, signal_id: str, actor: str
    ) -> tuple[Signal, bool, str | None]:
        signal = self._get(session, signal_id)
        existing = session.query(Opportunity).filter_by(signal_id=signal.id).one_or_none()
        if existing is not None or signal.crm_opportunity_id:
            return signal, True, None
        if signal.account_id is None:
            raise ActionError(422, "Map this request to an account before opening an opportunity.")
        account = session.get(Account, signal.account_id)
        write: CRMWrite = self.crm.upsert(session, signal, account, self.rules)
        now = self.settings.clock()
        if not write.ok:
            audit(
                session,
                signal_id=signal.id,
                action="crm_failed",
                actor=actor,
                payload={"error": write.error, "provider": write.provider},
                when=now,
            )
            return signal, False, write.error or "CRM sync failed."
        signal.crm_provider = write.provider
        signal.crm_opportunity_id = write.external_id
        signal.status = "opportunity_created"
        if not signal.claimed_by:
            signal.claimed_by = actor
            signal.claimed_at = now
        signal.updated_at = now
        audit(
            session,
            signal_id=signal.id,
            action="opportunity_created",
            actor=actor,
            payload={
                "provider": write.provider,
                "external_id": write.external_id,
                "mode": write.mode,
                "amount_usd": write.amount_usd,
            },
            when=now,
        )
        self._refresh(session, signal, now)
        return signal, False, None

    def snooze(self, session: Session, signal_id: str, actor: str, hours: int) -> tuple[Signal, bool]:
        if hours < 1 or hours > 168:
            raise ActionError(400, "Snooze must be between 1 and 168 hours.")
        signal = self._get(session, signal_id)
        if signal.status == "opportunity_created":
            return signal, True
        now = self.settings.clock()
        signal.status = "snoozed"
        signal.snooze_until = now + timedelta(hours=hours)
        signal.updated_at = now
        audit(
            session,
            signal_id=signal.id,
            action="snoozed",
            actor=actor,
            payload={"hours": hours, "until": signal.snooze_until.isoformat()},
            when=now,
        )
        self._refresh(session, signal, now)
        return signal, False

    def _get(self, session: Session, signal_id: str) -> Signal:
        signal = session.get(Signal, signal_id)
        if signal is None:
            raise ActionError(404, "Signal not found.")
        if signal.disposition in CLOSED:
            raise ActionError(409, f"This request is {signal.disposition} and cannot be actioned.")
        return signal

    def _refresh(self, session: Session, signal: Signal, when) -> None:  # type: ignore[no-untyped-def]
        account = session.get(Account, signal.account_id) if signal.account_id else None
        signal.card_payload = expansion_card(
            signal,
            account,
            as_of=self.settings.as_of_date(),
            synthetic=bool(signal.synthetic or self.settings.quay_synthetic_only),
        )
        if signal.route_channel:
            self.slack.update_message(session, signal, when=when)
