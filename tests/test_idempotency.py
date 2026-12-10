"""Same event id, dedup inside a day, cooldown after that, and one opportunity per signal."""

from __future__ import annotations

from datetime import timedelta

from quay.catalog.seed import seed_catalog
from quay.db import session_scope
from quay.domain import Draft
from quay.models import AuditEvent, Opportunity, Signal
from quay.runtime import build_services

SSO = (
    "We need Okta SSO before we can roll this out to 240 seats across multiple teams. "
    "It's a blocker for the renewal expansion."
)


def test_same_event_id_is_stored_once(database_url) -> None:
    services = build_services()
    with session_scope() as session:
        seed_catalog(session, when=services.settings.clock())
        draft = Draft(
            source="app_mention",
            text=SSO,
            external_event_id="Ev-same",
            team_id="T_NORTH",
            user_id="U_NORTH",
            actor="slack",
        )
        first = services.intake.ingest(session, draft)
        second = services.intake.ingest(session, draft)
        count = session.query(Signal).filter_by(external_event_id="Ev-same").count()
        replays = session.query(AuditEvent).filter_by(action="replay_ignored").count()
    assert first.created is True
    assert second.created is False
    assert second.signal_id == first.signal_id
    assert count == 1
    assert replays == 1


def test_second_request_inside_a_day_is_deduped(database_url) -> None:
    services = build_services()
    with session_scope() as session:
        seed_catalog(session, when=services.settings.clock())
        services.intake.ingest(
            session,
            Draft(source="message", text=SSO, external_event_id="Ev-a", team_id="T_NORTH", user_id="U_NORTH"),
        )
        second = services.intake.ingest(
            session,
            Draft(
                source="message",
                text="Following up on Okta SSO. Still a blocker for 240 seats across multiple teams.",
                external_event_id="Ev-b",
                team_id="T_NORTH",
                user_id="U_NORTH",
            ),
        )
    assert second.disposition == "deduped"
    assert second.duplicate_of


def test_cooldown_suppresses_a_repeat_outside_the_dedup_window(database_url) -> None:
    services = build_services()
    earlier = services.settings.clock() - timedelta(hours=30)
    with session_scope() as session:
        seed_catalog(session, when=services.settings.clock())
        first = services.intake.ingest(
            session,
            Draft(
                source="message",
                text="We need EU data residency before legal will approve the broader rollout. GDPR review is open.",
                external_event_id="Ev-old",
                team_id="T_HALCYON",
                user_id="U_HALCYON",
                occurred_at=earlier,
            ),
        )
        second = services.intake.ingest(
            session,
            Draft(
                source="message",
                text="Following up: GDPR data residency is now a blocker for the EU clinics.",
                external_event_id="Ev-new",
                team_id="T_HALCYON",
                user_id="U_HALCYON",
                shared_channel=True,
            ),
        )
    assert first.disposition in {"queued", "routed"}
    assert second.disposition == "cooldown"


def test_claim_and_opportunity_are_idempotent(database_url) -> None:
    services = build_services()
    with session_scope() as session:
        seed_catalog(session, when=services.settings.clock())
        created = services.intake.ingest(
            session,
            Draft(
                source="message", text=SSO, external_event_id="Ev-opp", team_id="T_NORTH", user_id="U_NORTH"
            ),
        )
        _, first_claim = services.actions.claim(session, created.signal_id, "Priya Shah")
        _, second_claim = services.actions.claim(session, created.signal_id, "Priya Shah")
        signal, first_opp, error = services.actions.create_opportunity(
            session, created.signal_id, "Priya Shah"
        )
        _signal_2, second_opp, error_2 = services.actions.create_opportunity(
            session, created.signal_id, "Priya Shah"
        )
        opportunities = session.query(Opportunity).filter_by(signal_id=created.signal_id).count()
        claims = session.query(AuditEvent).filter_by(action="claimed").count()
        payload = dict(session.query(Opportunity).filter_by(signal_id=created.signal_id).one().payload)
        external_id = signal.crm_opportunity_id
        provider = signal.crm_provider
    assert first_claim is False
    assert second_claim is True
    assert error is None and error_2 is None
    assert first_opp is False
    assert second_opp is True
    assert opportunities == 1
    assert provider == "mock"
    assert external_id
    assert claims == 1
    assert payload["LeadSource"] == "Quay"
    assert payload["Amount"] == 86400
