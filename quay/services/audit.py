"""Append-only audit writes. Updates and deletes are rejected by the model and the database."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from quay.models import AuditEvent


def audit(
    session: Session,
    *,
    signal_id: str | None,
    action: str,
    actor: str,
    payload: dict[str, Any],
    when: datetime,
) -> None:
    session.add(
        AuditEvent(
            signal_id=signal_id,
            action=action,
            actor=actor,
            payload=payload,
            created_at=when,
        )
    )
