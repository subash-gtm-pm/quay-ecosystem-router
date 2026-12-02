"""Inbound request shape, shared by Slack handlers, the console, and the simulator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Draft:
    source: str
    text: str
    external_event_id: str | None = None
    team_id: str | None = None
    channel_id: str | None = None
    user_id: str | None = None
    user_name: str | None = None
    user_email: str | None = None
    shared_channel: bool = False
    category: str | None = None
    urgency: str | None = None
    blocker: bool | None = None
    seats_affected: int | None = None
    capability_text: str | None = None
    domain_hint: str | None = None
    occurred_at: datetime | None = None
    actor: str = "system"


@dataclass
class Classification:
    category: str | None
    capabilities: list[str] = field(default_factory=list)
    demand_keys: list[str] = field(default_factory=list)
    urgency: str = "low"
    blocker: bool = False
    multi_team: bool = False
    intent_labels: list[str] = field(default_factory=list)
    seats_mentioned: int | None = None
    method: str = "deterministic"
    is_noise: bool = False
    title_hint: str | None = None
