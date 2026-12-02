"""Persistence model. The audit table is append-only at the ORM and the database."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from quay.db import Base


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    domain: Mapped[str] = mapped_column(String(255), unique=True)
    slack_team_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    arr_usd: Mapped[int] = mapped_column(Integer)
    tier: Mapped[str] = mapped_column(String(32))
    renewal_date: Mapped[date] = mapped_column(Date)
    ae_name: Mapped[str] = mapped_column(String(120))
    ae_slack_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    csm_name: Mapped[str] = mapped_column(String(120))
    csm_slack_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    seats: Mapped[int] = mapped_column(Integer, default=0)
    industry: Mapped[str] = mapped_column(String(80))
    region: Mapped[str] = mapped_column(String(40))
    synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class WorkspaceContact(Base):
    __tablename__ = "workspace_contacts"
    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_contact_team_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[str] = mapped_column(String(64))
    email: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120))


class Signal(Base):
    __tablename__ = "signals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    external_event_id: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True)
    source: Mapped[str] = mapped_column(String(40))
    disposition: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    workspace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    channel_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    user_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shared_channel: Mapped[bool] = mapped_column(Boolean, default=False)
    account_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str] = mapped_column(Text, default="")
    raw_text: Mapped[str] = mapped_column(Text, default="")
    urgency: Mapped[str] = mapped_column(String(20), default="low")
    blocker: Mapped[bool] = mapped_column(Boolean, default=False)
    seats_affected: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    demand_keys: Mapped[list] = mapped_column(JSON, default=list)
    intent_labels: Mapped[list] = mapped_column(JSON, default=list)
    multi_team: Mapped[bool] = mapped_column(Boolean, default=False)
    classifier_method: Mapped[str] = mapped_column(String(40), default="deterministic")
    score: Mapped[int] = mapped_column(Integer, default=0)
    score_band: Mapped[str] = mapped_column(String(16), default="log")
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    arr_at_capture: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tier_at_capture: Mapped[str | None] = mapped_column(String(32), nullable=True)
    renewal_at_capture: Mapped[date | None] = mapped_column(Date, nullable=True)
    route_owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    route_csm: Mapped[str | None] = mapped_column(String(120), nullable=True)
    route_channel: Mapped[str | None] = mapped_column(String(80), nullable=True)
    page_owner: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    card_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    claimed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    snooze_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    routed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    crm_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    crm_opportunity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    illustrative_amount_usd: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signal_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str] = mapped_column(String(120))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Cooldown(Base):
    __tablename__ = "cooldowns"
    __table_args__ = (UniqueConstraint("account_key", "capability", name="uq_cooldown_account_cap"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_key: Mapped[str] = mapped_column(String(128), index=True)
    capability: Mapped[str] = mapped_column(String(64))
    last_routed_at: Mapped[datetime] = mapped_column(DateTime)
    signal_id: Mapped[str] = mapped_column(String(64))


class Opportunity(Base):
    __tablename__ = "opportunities"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.id"), unique=True)
    account_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    amount_usd: Mapped[int] = mapped_column(Integer, default=0)
    stage: Mapped[str] = mapped_column(String(64))
    owner_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    mode: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class DemandLink(Base):
    __tablename__ = "demand_links"
    __table_args__ = (UniqueConstraint("signal_id", "demand_key", name="uq_demand_signal_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.id"), index=True)
    demand_key: Mapped[str] = mapped_column(String(64), index=True)
    account_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    arr_usd: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(32))
    target_url: Mapped[str] = mapped_column(String(400))
    signal_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class SlackOutbox(Base):
    __tablename__ = "slack_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    method: Mapped[str] = mapped_column(String(64))
    destination: Mapped[str | None] = mapped_column(String(80), nullable=True)
    signal_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    mode: Mapped[str] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Installation(Base):
    __tablename__ = "installations"

    team_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    team_name: Mapped[str] = mapped_column(String(200), default="")
    bot_token: Mapped[str] = mapped_column(Text, default="")
    bot_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    installer_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scope: Mapped[str] = mapped_column(Text, default="")
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    installed_at: Mapped[datetime] = mapped_column(DateTime)


class OAuthState(Base):
    __tablename__ = "oauth_states"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class AppHomeSnapshot(Base):
    __tablename__ = "app_home_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    view: Mapped[dict] = mapped_column(JSON, default=dict)
    published_at: Mapped[datetime] = mapped_column(DateTime)


@event.listens_for(AuditEvent, "before_update")
def _audit_no_update(_mapper, _connection, _target) -> None:  # type: ignore[no-untyped-def]
    raise RuntimeError("audit_events is append-only")


@event.listens_for(AuditEvent, "before_delete")
def _audit_no_delete(_mapper, _connection, _target) -> None:  # type: ignore[no-untyped-def]
    raise RuntimeError("audit_events is append-only")
