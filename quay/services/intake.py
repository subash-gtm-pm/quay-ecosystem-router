"""Turn a draft into a scored signal, then dedup, cool down, or page.

This is the only writer of a new signal. Slack, the console, and the demo all call it so
idempotency and scoring cannot drift between entry points.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from quay.backlog import record_demand
from quay.classifier.engine import LLMEnricher, classify
from quay.config import Settings
from quay.domain import Draft
from quay.ids import new_id
from quay.models import Account, Cooldown, Signal, WorkspaceContact
from quay.routing.engine import (
    CooldownView,
    Decision,
    PriorSignal,
    cooldown_keys,
    decide,
    make_dedup_key,
)
from quay.scoring.engine import Rules, estimate_expansion_usd, score_request
from quay.services.audit import audit
from quay.slack.blocks import expansion_card
from quay.slack.client import SlackClient


@dataclass
class IntakeOutcome:
    signal_id: str
    created: bool
    status: str
    disposition: str
    score: int
    duplicate_of: str | None
    account_name: str | None
    message: str


def email_domain(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    domain = email.split("@", 1)[1].lower().strip()
    return domain or None


def resolve_account(
    session: Session,
    *,
    team_id: str | None,
    email: str | None,
    domain_hint: str | None,
) -> tuple[Account | None, str | None]:
    """Match a workspace before an email domain.

    Team id wins because a Slack Connect message can carry the customer's team on the event
    and the vendor's team on the payload. Falling through to email covers an internal user
    filing on behalf of an account by domain.
    """
    if team_id:
        matched = session.query(Account).filter_by(slack_team_id=team_id).one_or_none()
        if matched is not None:
            return matched, matched.domain
    domain = email_domain(email) or ((domain_hint or "").lower().strip() or None)
    if not domain:
        return None, None
    matched = session.query(Account).filter_by(domain=domain).one_or_none()
    return matched, domain


class IntakeService:
    def __init__(self, settings: Settings, rules: Rules, slack: SlackClient, llm: LLMEnricher | None) -> None:
        self.settings = settings
        self.rules = rules
        self.slack = slack
        self.llm = llm

    def ingest(self, session: Session, draft: Draft) -> IntakeOutcome:
        started = time.perf_counter()
        now = self.settings.clock()
        # Slack retries the same event_id. Returning the original row is the idempotent path.
        if draft.external_event_id:
            existing = (
                session.query(Signal).filter_by(external_event_id=draft.external_event_id).one_or_none()
            )
            if existing is not None:
                self._replay(session, existing, draft.actor, now)
                return self._outcome(session, existing, created=False)

        email = draft.user_email
        user_name = draft.user_name
        if draft.team_id and draft.user_id and not email:
            contact = (
                session.query(WorkspaceContact)
                .filter_by(team_id=draft.team_id, user_id=draft.user_id)
                .one_or_none()
            )
            if contact is not None:
                email = contact.email
                user_name = user_name or contact.display_name
        account, domain = resolve_account(
            session, team_id=draft.team_id, email=email, domain_hint=draft.domain_hint
        )
        classification = classify(
            draft.text,
            category=draft.category,
            urgency=draft.urgency,
            blocker=draft.blocker,
            capability_text=draft.capability_text,
            llm=self.llm,
        )
        seats = draft.seats_affected if draft.seats_affected is not None else classification.seats_mentioned
        as_of = self.settings.as_of_date()
        scored = score_request(
            account=account,
            capabilities=classification.capabilities,
            urgency=classification.urgency,
            blocker=classification.blocker,
            seats=seats,
            multi_team=classification.multi_team,
            shared_channel=draft.shared_channel,
            as_of=as_of,
            rules=self.rules,
        )
        occurred = draft.occurred_at or now
        account_key = account.id if account is not None else (f"domain:{domain}" if domain else None)
        dedup_key = make_dedup_key(account_key, domain, classification.capabilities, classification.category)
        title = self._title(classification.title_hint, account, draft.text)
        illustrative = None
        if not classification.is_noise:
            illustrative = estimate_expansion_usd(
                arr=account.arr_usd if account is not None else None,
                seats=seats,
                blocker=classification.blocker,
                capabilities=classification.capabilities,
                rules=self.rules,
            )
        signal = Signal(
            id=new_id("sig"),
            external_event_id=draft.external_event_id,
            source=draft.source,
            disposition="noise",
            status="noise",
            workspace_id=draft.team_id,
            channel_id=draft.channel_id,
            user_id=draft.user_id,
            user_name=user_name,
            user_email=email,
            domain=domain,
            shared_channel=draft.shared_channel,
            account_id=account.id if account is not None else None,
            category=classification.category,
            title=title,
            detail=(draft.text or "")[:4000],
            raw_text=draft.text or "",
            urgency=classification.urgency,
            blocker=classification.blocker,
            seats_affected=seats,
            capabilities=list(classification.capabilities),
            demand_keys=list(classification.demand_keys),
            intent_labels=list(classification.intent_labels),
            multi_team=classification.multi_team,
            classifier_method=classification.method,
            score=scored.score,
            score_band=scored.band,
            reasons=list(scored.reasons),
            arr_at_capture=account.arr_usd if account is not None else None,
            tier_at_capture=account.tier if account is not None else None,
            renewal_at_capture=account.renewal_date if account is not None else None,
            route_owner=account.ae_name if account is not None else None,
            illustrative_amount_usd=illustrative,
            synthetic=account.synthetic if account is not None else self.settings.quay_synthetic_only,
            dedup_key=dedup_key,
            processing_ms=0,
            occurred_at=occurred,
            created_at=occurred,
            updated_at=occurred,
        )

        decision: Decision | None = None
        if not classification.is_noise:
            renewal_days = (account.renewal_date - as_of).days if account is not None else None
            priors = [
                PriorSignal(
                    id=row.id,
                    dedup_key=row.dedup_key or "",
                    created_at=row.created_at,
                    disposition=row.disposition,
                )
                for row in session.query(Signal).filter(Signal.dedup_key == dedup_key).all()
            ]
            cooldown_rows = (
                session.query(Cooldown).filter_by(account_key=account_key).all() if account_key else []
            )
            decision = decide(
                dedup_key=dedup_key,
                account_key=account_key,
                capabilities=classification.capabilities,
                category=classification.category,
                band=scored.band,
                renewal_days=renewal_days,
                priors=priors,
                cooldowns=[
                    CooldownView(row.account_key, row.capability, row.last_routed_at) for row in cooldown_rows
                ],
                now=now,
                rules=self.rules,
            )
            signal.disposition = decision.disposition
            signal.status = decision.disposition
            signal.duplicate_of = decision.duplicate_of
            signal.page_owner = decision.page_owner
            if decision.copy_csm and account is not None:
                signal.route_csm = account.csm_name
            if decision.page_channel:
                signal.route_channel = self.settings.slack_expansion_channel
                signal.routed_at = occurred
                signal.card_payload = expansion_card(
                    signal,
                    account,
                    as_of=as_of,
                    synthetic=bool(signal.synthetic),
                )

        saved, created = self._insert(session, signal)
        if not created:
            self._replay(session, saved, draft.actor, now)
            return self._outcome(session, saved, created=False)

        audit(
            session,
            signal_id=saved.id,
            action="captured",
            actor=draft.actor,
            payload={
                "source": draft.source,
                "disposition": saved.disposition,
                "score": saved.score,
                "reasons": saved.reasons,
                "synthetic": saved.synthetic,
            },
            when=occurred,
        )
        if decision is not None and decision.record_demand:
            record_demand(session, saved, account, self.settings, occurred)
        if decision is not None and decision.set_cooldown and account_key:
            for key in cooldown_keys(classification.capabilities, classification.category):
                self._touch_cooldown(session, account_key, key, saved.id, occurred)
        if decision is not None and decision.page_channel:
            self.slack.deliver_card(session, saved, account, when=occurred)
            audit(
                session,
                signal_id=saved.id,
                action="routed" if decision.page_owner else "queued",
                actor="quay",
                payload={
                    "channel": saved.route_channel,
                    "owner": saved.route_owner,
                    "csm": saved.route_csm,
                    "page_owner": decision.page_owner,
                },
                when=occurred,
            )
        elif saved.disposition == "deduped":
            audit(
                session,
                signal_id=saved.id,
                action="deduped",
                actor="quay",
                payload={"duplicate_of": saved.duplicate_of},
                when=occurred,
            )
        elif saved.disposition == "cooldown":
            audit(
                session,
                signal_id=saved.id,
                action="cooldown_suppressed",
                actor="quay",
                payload={"account_key": account_key},
                when=occurred,
            )
        elif saved.disposition == "noise":
            audit(
                session,
                signal_id=saved.id,
                action="noise_ignored",
                actor="quay",
                payload={},
                when=occurred,
            )
        saved.processing_ms = round((time.perf_counter() - started) * 1000, 3)
        return self._outcome(session, saved, created=True)

    def _insert(self, session: Session, signal: Signal) -> tuple[Signal, bool]:
        try:
            with session.begin_nested():
                session.add(signal)
                session.flush()
            return signal, True
        except IntegrityError:
            # A concurrent retry can pass the lookup above and still hit the unique key.
            # The savepoint rolls back only the insert, so the caller's transaction stays usable.
            if not signal.external_event_id:
                raise
            existing = session.query(Signal).filter_by(external_event_id=signal.external_event_id).one()
            return existing, False

    def _replay(self, session: Session, signal: Signal, actor: str, when: datetime) -> None:
        audit(
            session,
            signal_id=signal.id,
            action="replay_ignored",
            actor=actor,
            payload={"external_event_id": signal.external_event_id},
            when=when,
        )

    def _touch_cooldown(
        self, session: Session, account_key: str, capability: str, signal_id: str, when: datetime
    ) -> None:
        row = session.query(Cooldown).filter_by(account_key=account_key, capability=capability).one_or_none()
        if row is None:
            session.add(
                Cooldown(
                    account_key=account_key,
                    capability=capability,
                    last_routed_at=when,
                    signal_id=signal_id,
                )
            )
            return
        row.last_routed_at = when
        row.signal_id = signal_id

    def _title(self, hint: str | None, account: Account | None, text: str) -> str:
        if hint and account is not None:
            return f"{hint} · {account.name}"[:200]
        if hint:
            return hint[:200]
        line = (text or "").strip().splitlines()[0] if text else ""
        return line[:180] or "Untitled request"

    def _outcome(self, session: Session, signal: Signal, *, created: bool) -> IntakeOutcome:
        account_name = None
        if signal.account_id:
            account = session.get(Account, signal.account_id)
            account_name = account.name if account is not None else None
        if not created:
            message = f"Replay ignored. Existing signal {signal.id}."
        else:
            message = {
                "routed": f"Routed to {signal.route_owner or 'the expansion channel'}.",
                "queued": "Queued in the expansion channel. The owner was not paged.",
                "logged": "Logged to the product backlog.",
                "deduped": f"Duplicate of {signal.duplicate_of}.",
                "cooldown": "Suppressed by the per-account cooldown.",
                "noise": "No commercial intent. Not routed.",
            }.get(signal.disposition, signal.disposition)
        return IntakeOutcome(
            signal_id=signal.id,
            created=created,
            status=signal.status,
            disposition=signal.disposition,
            score=signal.score,
            duplicate_of=signal.duplicate_of,
            account_name=account_name,
            message=message,
        )
