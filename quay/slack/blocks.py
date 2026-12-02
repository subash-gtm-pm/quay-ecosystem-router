"""Block Kit for the request modal, the snooze modal, and the expansion card."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from quay.copy import capability_label, reason_label
from quay.slack.payloads import REQUEST_CALLBACK, SNOOZE_CALLBACK


def _option(label: str, value: str) -> dict[str, Any]:
    return {"text": {"type": "plain_text", "text": label}, "value": value}


def request_modal(
    *,
    channel_id: str | None,
    prefill: str = "",
    team_id: str | None = None,
) -> dict[str, Any]:
    metadata = {"channel_id": channel_id, "team_id": team_id}
    detail: dict[str, Any] = {
        "type": "plain_text_input",
        "action_id": "detail",
        "multiline": True,
        "placeholder": {"type": "plain_text", "text": "What is blocked, and who feels it?"},
    }
    if prefill:
        detail["initial_value"] = prefill[:3000]
    return {
        "type": "modal",
        "callback_id": REQUEST_CALLBACK,
        "title": {"type": "plain_text", "text": "Request a feature"},
        "submit": {"type": "plain_text", "text": "Submit"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "private_metadata": json.dumps(metadata),
        "blocks": [
            {
                "type": "input",
                "block_id": "category_block",
                "label": {"type": "plain_text", "text": "Category"},
                "element": {
                    "type": "static_select",
                    "action_id": "category",
                    "placeholder": {"type": "plain_text", "text": "What kind of ask is this?"},
                    "options": [
                        _option("Integration", "integration"),
                        _option("Feature", "feature"),
                        _option("Marketplace", "marketplace"),
                        _option("Upgrade", "upgrade"),
                    ],
                },
            },
            {
                "type": "input",
                "block_id": "urgency_block",
                "label": {"type": "plain_text", "text": "Urgency"},
                "element": {
                    "type": "static_select",
                    "action_id": "urgency",
                    "options": [
                        _option("Low", "low"),
                        _option("Medium", "medium"),
                        _option("High", "high"),
                        _option("Blocker", "blocker"),
                    ],
                },
            },
            {
                "type": "input",
                "block_id": "blocker_block",
                "optional": True,
                "label": {"type": "plain_text", "text": "Rollout"},
                "element": {
                    "type": "checkboxes",
                    "action_id": "blocker",
                    "options": [
                        _option("This blocks a rollout or expansion", "yes"),
                    ],
                },
            },
            {
                "type": "input",
                "block_id": "seats_block",
                "optional": True,
                "label": {"type": "plain_text", "text": "Seats affected"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "seats",
                    "placeholder": {"type": "plain_text", "text": "240"},
                },
            },
            {
                "type": "input",
                "block_id": "capability_block",
                "optional": True,
                "label": {"type": "plain_text", "text": "Capability"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "capability",
                    "placeholder": {"type": "plain_text", "text": "Okta SSO, Salesforce, public API"},
                },
            },
            {
                "type": "input",
                "block_id": "domain_block",
                "optional": True,
                "label": {"type": "plain_text", "text": "Customer domain"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "domain",
                    "placeholder": {"type": "plain_text", "text": "acme.example"},
                },
            },
            {
                "type": "input",
                "block_id": "detail_block",
                "label": {"type": "plain_text", "text": "What do they need?"},
                "element": detail,
            },
        ],
    }


def snooze_modal(signal_id: str) -> dict[str, Any]:
    options = [
        _option("4 hours", "4"),
        _option("24 hours", "24"),
        _option("72 hours", "72"),
    ]
    return {
        "type": "modal",
        "callback_id": SNOOZE_CALLBACK,
        "title": {"type": "plain_text", "text": "Snooze signal"},
        "submit": {"type": "plain_text", "text": "Snooze"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "private_metadata": json.dumps({"signal_id": signal_id}),
        "blocks": [
            {
                "type": "input",
                "block_id": "hours_block",
                "label": {"type": "plain_text", "text": "Snooze for"},
                "element": {
                    "type": "static_select",
                    "action_id": "hours",
                    "initial_option": options[1],
                    "options": options,
                },
            }
        ],
    }


def _money(amount: int | None) -> str:
    if amount is None:
        return "—"
    return f"${amount:,.0f}"


def _renewal(renewal: date | None, as_of: date) -> str:
    if renewal is None:
        return "No renewal on file"
    days = (renewal - as_of).days
    stamp = renewal.strftime("%d %b %Y").lstrip("0")
    if days < 0:
        return f"{abs(days)} days overdue · {stamp}"
    if days == 0:
        return "Renews today"
    return f"In {days} days · {stamp}"


def expansion_card(signal: Any, account: Any | None, *, as_of: date, synthetic: bool) -> dict[str, Any]:
    account_name = account.name if account is not None else (signal.domain or "Unmapped workspace")
    if signal.status == "escalated":
        header = f"Unclaimed · {account_name}"
    else:
        header = f"Expansion signal · {account_name}"
    ask = ", ".join(capability_label(code) for code in (signal.demand_keys or signal.capabilities or []))
    if not ask:
        ask = signal.category or "Request"
    reason_labels = [reason_label(item["code"]) for item in (signal.reasons or []) if item.get("points")]
    codes = " · ".join(item["code"] for item in (signal.reasons or []))
    seats = "—" if signal.seats_affected is None else str(signal.seats_affected)
    blocker = "Yes" if signal.blocker else "No"
    fields = [
        {"type": "mrkdwn", "text": f"*Score*\n{signal.score}"},
        {"type": "mrkdwn", "text": f"*ARR*\n{_money(signal.arr_at_capture)}"},
        {"type": "mrkdwn", "text": f"*Tier*\n{(signal.tier_at_capture or 'unmapped').title()}"},
        {"type": "mrkdwn", "text": f"*Renewal*\n{_renewal(signal.renewal_at_capture, as_of)}"},
        {"type": "mrkdwn", "text": f"*Ask*\n{ask}"},
        {"type": "mrkdwn", "text": f"*Blocker*\n{blocker} · {seats} seats"},
        {"type": "mrkdwn", "text": f"*Owner*\n{signal.route_owner or 'Unassigned'}"},
        {
            "type": "mrkdwn",
            "text": f"*Illustrative expansion*\n{_money(signal.illustrative_amount_usd)}",
        },
    ]
    blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": header[:150]}},
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": (signal.detail or signal.title)[:300]},
        },
        {"type": "section", "fields": fields},
    ]
    if signal.status == "escalated":
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "Escalated. Nobody claimed this before the unclaimed window elapsed.",
                },
            }
        )
    elif signal.disposition == "queued":
        blocks.append(
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": "Queued in the expansion channel. Score is under the owner-page threshold.",
                    }
                ],
            }
        )
    if signal.claimed_by:
        blocks.append(
            {
                "type": "context",
                "elements": [{"type": "mrkdwn", "text": f"Claimed by {signal.claimed_by}"}],
            }
        )
    if signal.crm_opportunity_id:
        blocks.append(
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"Opportunity {signal.crm_opportunity_id} ({signal.crm_provider})",
                    }
                ],
            }
        )
    if signal.snooze_until and signal.status == "snoozed":
        blocks.append(
            {
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": f"Snoozed until {signal.snooze_until.isoformat()} UTC"}
                ],
            }
        )
    blocks.append(
        {
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": " · ".join(reason_labels) or "No scoring factors"}],
        }
    )
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"Codes: {codes}"}]})
    if synthetic:
        blocks.append(
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": "Synthetic demo signal. Not a live customer.",
                    }
                ],
            }
        )
    blocks.append(
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "action_id": "claim_signal",
                    "style": "primary",
                    "text": {"type": "plain_text", "text": "Claim"},
                    "value": signal.id,
                },
                {
                    "type": "button",
                    "action_id": "create_opportunity",
                    "text": {"type": "plain_text", "text": "Create Opportunity"},
                    "value": signal.id,
                },
                {
                    "type": "button",
                    "action_id": "snooze_signal",
                    "text": {"type": "plain_text", "text": "Snooze"},
                    "value": signal.id,
                },
            ],
        }
    )
    text = f"Expansion signal {signal.score} · {account_name} · {signal.title}"
    return {"text": text[:300], "blocks": blocks}
