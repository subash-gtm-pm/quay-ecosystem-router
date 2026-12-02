"""JSON shapes for the operator console. Bot tokens never leave the database."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from quay.copy import STATUS_LABELS, capability_label, reason_label
from quay.models import Account, AuditEvent, Signal, SlackOutbox


def _dt(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat() + "Z"


def _date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def signal_to_dict(signal: Signal, account: Account | None) -> dict[str, Any]:
    return {
        "id": signal.id,
        "external_event_id": signal.external_event_id,
        "source": signal.source,
        "disposition": signal.disposition,
        "status": signal.status,
        "status_label": STATUS_LABELS.get(signal.status, signal.status),
        "title": signal.title,
        "detail": signal.detail,
        "score": signal.score,
        "score_band": signal.score_band,
        "reasons": [
            {
                "code": item.get("code"),
                "points": item.get("points", 0),
                "label": reason_label(str(item.get("code"))),
                **({"uncapped": item["uncapped"]} if "uncapped" in item else {}),
            }
            for item in (signal.reasons or [])
        ],
        "capabilities": list(signal.capabilities or []),
        "demand_keys": [{"key": key, "label": capability_label(key)} for key in (signal.demand_keys or [])],
        "urgency": signal.urgency,
        "blocker": signal.blocker,
        "seats_affected": signal.seats_affected,
        "multi_team": signal.multi_team,
        "shared_channel": signal.shared_channel,
        "category": signal.category,
        "account_id": signal.account_id,
        "account_name": account.name if account is not None else None,
        "domain": signal.domain,
        "arr_at_capture": signal.arr_at_capture,
        "tier_at_capture": signal.tier_at_capture,
        "renewal_at_capture": _date(signal.renewal_at_capture),
        "route_owner": signal.route_owner,
        "route_csm": signal.route_csm,
        "route_channel": signal.route_channel,
        "page_owner": signal.page_owner,
        "duplicate_of": signal.duplicate_of,
        "claimed_by": signal.claimed_by,
        "claimed_at": _dt(signal.claimed_at),
        "snooze_until": _dt(signal.snooze_until),
        "crm_provider": signal.crm_provider,
        "crm_opportunity_id": signal.crm_opportunity_id,
        "illustrative_amount_usd": signal.illustrative_amount_usd,
        "card": signal.card_payload,
        "user_name": signal.user_name,
        "classifier_method": signal.classifier_method,
        "synthetic": signal.synthetic,
        "occurred_at": _dt(signal.occurred_at),
        "created_at": _dt(signal.created_at),
    }


def account_to_dict(account: Account) -> dict[str, Any]:
    return {
        "id": account.id,
        "name": account.name,
        "domain": account.domain,
        "slack_team_id": account.slack_team_id,
        "arr_usd": account.arr_usd,
        "tier": account.tier,
        "renewal_date": account.renewal_date.isoformat(),
        "ae_name": account.ae_name,
        "csm_name": account.csm_name,
        "seats": account.seats,
        "industry": account.industry,
        "region": account.region,
        "synthetic": account.synthetic,
    }


def audit_to_dict(row: AuditEvent) -> dict[str, Any]:
    return {
        "id": row.id,
        "signal_id": row.signal_id,
        "action": row.action,
        "actor": row.actor,
        "payload": row.payload,
        "created_at": _dt(row.created_at),
    }


def outbox_to_dict(row: SlackOutbox) -> dict[str, Any]:
    payload = row.payload or {}
    return {
        "id": row.id,
        "method": row.method,
        "destination": row.destination,
        "signal_id": row.signal_id,
        "mode": row.mode,
        "error": row.error,
        "text": payload.get("text"),
        "created_at": _dt(row.created_at),
    }
