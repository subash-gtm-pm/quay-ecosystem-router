"""Measured funnel numbers shared by the demo report and the console."""

from __future__ import annotations

import math

from sqlalchemy.orm import Session

from quay.config import Settings
from quay.copy import capability_label
from quay.models import (
    Account,
    AuditEvent,
    DemandLink,
    Opportunity,
    Signal,
    SlackOutbox,
    WebhookDelivery,
)


def demand_rollup(session: Session) -> list[dict[str, object]]:
    """ARR-weighted demand. Sum distinct accounts, not demand-link rows.

    Two requests from one account must not double that account's ARR. Request count still
    rises, which is why SSO can have more requests than Snowflake and less ARR.
    """
    links = session.query(DemandLink).all()
    accounts = {row.id: row for row in session.query(Account).all()}
    grouped: dict[str, list[DemandLink]] = {}
    for link in links:
        grouped.setdefault(link.demand_key, []).append(link)
    rows: list[dict[str, object]] = []
    for key, items in grouped.items():
        account_ids = {item.account_id for item in items if item.account_id}
        arr = sum(accounts[item].arr_usd for item in account_ids if item in accounts)
        rows.append(
            {
                "key": key,
                "label": capability_label(key),
                "requests": len({item.signal_id for item in items}),
                "accounts": len(account_ids),
                "arr_usd": arr,
            }
        )
    rows.sort(key=lambda row: (-int(row["arr_usd"]), -int(row["requests"]), str(row["label"])))
    return rows


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    rank = (len(ordered) - 1) * (pct / 100)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(ordered[low], 3)
    weight = rank - low
    return round(ordered[low] + (ordered[high] - ordered[low]) * weight, 3)


def _median(values: list[int]) -> float:
    if not values:
        return 0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2


def collect_metrics(session: Session, settings: Settings) -> dict[str, object]:
    signals = session.query(Signal).all()
    accounts = session.query(Account).all()

    def disposition_count(name: str) -> int:
        return sum(1 for row in signals if row.disposition == name)

    routed_accounts = {row.account_id for row in signals if row.disposition == "routed" and row.account_id}
    catalog = {row.id: row for row in accounts}
    arr_routed = sum(catalog[item].arr_usd for item in routed_accounts if item in catalog)
    opportunities = session.query(Opportunity).all()
    demand = demand_rollup(session)
    top = demand[0] if demand else None
    commercial = [row.score for row in signals if row.disposition not in {"noise", "deduped"}]
    timings = [float(row.processing_ms) for row in signals if row.processing_ms is not None]
    return {
        "as_of": settings.as_of_date().isoformat(),
        "clock": settings.clock().replace(microsecond=0).isoformat() + "Z",
        "synthetic": bool(settings.quay_synthetic_only and all(row.synthetic for row in accounts)),
        "non_synthetic_accounts": sum(1 for row in accounts if not row.synthetic),
        "accounts": len(accounts),
        "requests_captured": len(signals),
        "noise_ignored": disposition_count("noise"),
        "deduped": disposition_count("deduped"),
        "cooldown_suppressed": disposition_count("cooldown"),
        "logged_only": disposition_count("logged"),
        "queued": disposition_count("queued"),
        "routed": disposition_count("routed"),
        "escalated": sum(1 for row in signals if row.status == "escalated"),
        "claimed": sum(1 for row in signals if row.status == "claimed"),
        "opportunities_created": len(opportunities),
        "snoozed": sum(1 for row in signals if row.status == "snoozed"),
        "arr_routed_usd": arr_routed,
        "opportunity_amount_usd": sum(row.amount_usd for row in opportunities),
        "replays_ignored": session.query(AuditEvent).filter_by(action="replay_ignored").count(),
        "backlog_capabilities": len(demand),
        "top_capability": None if top is None else top["label"],
        "top_capability_key": None if top is None else top["key"],
        "top_capability_arr_usd": 0 if top is None else top["arr_usd"],
        "top_capability_requests": 0 if top is None else top["requests"],
        "slack_cards_queued": session.query(SlackOutbox).filter_by(method="chat.postMessage").count(),
        "webhook_deliveries": session.query(WebhookDelivery).count(),
        "demand": demand,
        "median_commercial_score": _median(commercial),
        "processing_p50_ms": _percentile(timings, 50),
        "processing_p95_ms": _percentile(timings, 95),
    }


def format_report(metrics: dict[str, object]) -> str:
    """Plain-text report. Every figure is computed from the run, not hard-coded."""

    def line(label: str, value: object) -> str:
        return f"{label:<32} {value}"

    rows = [
        "Quay demo · synthetic fictional accounts · not customer data",
        f"Business clock                   {metrics['clock']}",
        line("accounts", metrics["accounts"]),
        line("non_synthetic_accounts", metrics["non_synthetic_accounts"]),
        line("requests_captured", metrics["requests_captured"]),
        line("noise_ignored", metrics["noise_ignored"]),
        line("deduped", metrics["deduped"]),
        line("cooldown_suppressed", metrics["cooldown_suppressed"]),
        line("logged_only", metrics["logged_only"]),
        line("queued", metrics["queued"]),
        line("routed", metrics["routed"]),
        line("arr_routed_usd", f"{int(metrics['arr_routed_usd']):,}"),
        line("escalated", metrics["escalated"]),
        line("claimed", metrics["claimed"]),
        line("opportunities_created", metrics["opportunities_created"]),
        line("opportunity_amount_usd", f"{int(metrics['opportunity_amount_usd']):,}"),
        line("snoozed", metrics["snoozed"]),
        line("replays_ignored", metrics["replays_ignored"]),
        line("backlog_capabilities", metrics["backlog_capabilities"]),
        line("top_capability", metrics["top_capability"]),
        line("top_capability_arr_usd", f"{int(metrics['top_capability_arr_usd']):,}"),
        line("top_capability_requests", metrics["top_capability_requests"]),
        line("median_commercial_score", metrics["median_commercial_score"]),
        line("slack_cards_queued", metrics["slack_cards_queued"]),
        line("webhook_deliveries", metrics["webhook_deliveries"]),
        line("processing_p50_ms", metrics["processing_p50_ms"]),
        line("processing_p95_ms", metrics["processing_p95_ms"]),
        "Dataset label: synthetic. Do not describe these companies, people, or dollars as real.",
    ]
    return "\n".join(rows)
