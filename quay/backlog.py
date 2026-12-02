"""Product-backlog projection. The local demand table is the shared record. Webhooks fan out."""

from __future__ import annotations

import base64
import logging
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy.orm import Session

from quay.config import Settings
from quay.copy import capability_label
from quay.models import DemandLink, WebhookDelivery

log = logging.getLogger("quay.backlog")


def linear_issue_payload(
    *,
    signal: Any,
    account: Any | None,
    demand_key: str,
) -> dict[str, Any]:
    label = capability_label(demand_key)
    account_name = account.name if account is not None else "Unmapped"
    return {
        "title": f"{label}: {account_name}",
        "description": signal.raw_text,
        "team": "Product",
        "priority": 2 if signal.blocker else 3,
        "labels": ["quay", demand_key, "synthetic" if signal.synthetic else "customer"],
        "metadata": {
            "source": "quay",
            "signal_id": signal.id,
            "account": account_name,
            "arr_usd": signal.arr_at_capture,
            "tier": signal.tier_at_capture,
            "score": signal.score,
            "synthetic": bool(signal.synthetic),
        },
    }


def jira_issue_payload(
    *,
    signal: Any,
    account: Any | None,
    demand_key: str,
    project_key: str,
) -> dict[str, Any]:
    label = capability_label(demand_key)
    account_name = account.name if account is not None else "Unmapped"
    return {
        "fields": {
            "project": {"key": project_key},
            "summary": f"{label}: {account_name}"[:255],
            "description": signal.raw_text,
            "issuetype": {"name": "Story"},
            "labels": ["quay", "synthetic" if signal.synthetic else "customer", demand_key.replace("_", "-")],
        }
    }


def _deliver(
    session: Session,
    *,
    provider: str,
    url: str,
    payload: dict[str, Any],
    signal_id: str,
    when: datetime,
    live: bool,
    headers: dict[str, str] | None = None,
) -> None:
    status = "mock" if not live else "sent"
    error: str | None = None
    if provider != "mock" and not live:
        status = "offline-mock"
    if live:
        try:
            response = httpx.post(url, json=payload, headers=headers, timeout=8.0)
            if response.status_code >= 300:
                status = "error"
                error = f"HTTP {response.status_code}"
            else:
                status = "sent"
        except httpx.HTTPError as exc:
            status = "error"
            error = exc.__class__.__name__
            log.warning("backlog webhook failed: %s", error)
    session.add(
        WebhookDelivery(
            provider=provider,
            target_url=url,
            signal_id=signal_id,
            payload=payload,
            status=status,
            error=error,
            created_at=when,
        )
    )


def record_demand(
    session: Session,
    signal: Any,
    account: Any | None,
    settings: Settings,
    when: datetime,
) -> None:
    for key in signal.demand_keys or []:
        existing = session.query(DemandLink).filter_by(signal_id=signal.id, demand_key=key).one_or_none()
        if existing is not None:
            continue
        session.add(
            DemandLink(
                signal_id=signal.id,
                demand_key=key,
                account_id=account.id if account is not None else None,
                arr_usd=int(account.arr_usd) if account is not None else 0,
                created_at=when,
            )
        )
        provider = settings.backlog_provider
        if provider == "jira":
            payload = jira_issue_payload(
                signal=signal,
                account=account,
                demand_key=key,
                project_key=settings.jira_project_key,
            )
            live = settings.backlog_mode == "jira-live"
            url = settings.jira_base_url.rstrip("/") + "/rest/api/3/issue" if live else "offline://jira/issue"
            headers = None
            if live:
                token = base64.b64encode(f"{settings.jira_email}:{settings.jira_api_token}".encode()).decode()
                headers = {"Authorization": f"Basic {token}", "Accept": "application/json"}
            _deliver(
                session,
                provider="jira",
                url=url,
                payload=payload,
                signal_id=signal.id,
                when=when,
                live=live,
                headers=headers,
            )
        else:
            payload = linear_issue_payload(signal=signal, account=account, demand_key=key)
            if provider == "linear":
                live = settings.backlog_mode == "linear-live"
                url = settings.linear_webhook_url or "offline://linear/issues"
                name = "linear"
            else:
                live = False
                url = "mock://linear/issues"
                name = "mock"
            _deliver(
                session,
                provider=name,
                url=url,
                payload=payload,
                signal_id=signal.id,
                when=when,
                live=live,
            )
