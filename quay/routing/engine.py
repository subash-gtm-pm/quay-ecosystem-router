"""Pure routing decision: deduplicate, cool down, or page.

Dedup and cooldown are separate on purpose. Dedup is the same ask repeated inside a day and must not
inflate product demand. Cooldown is a later ask for a capability we already paged, so the owner is
not pinged again while product still records the demand.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from quay.scoring.engine import Rules


@dataclass
class PriorSignal:
    id: str
    dedup_key: str
    created_at: datetime
    disposition: str


@dataclass
class CooldownView:
    account_key: str
    capability: str
    last_routed_at: datetime


@dataclass
class Decision:
    disposition: str
    duplicate_of: str | None
    page_channel: bool
    page_owner: bool
    copy_csm: bool
    record_demand: bool
    set_cooldown: bool


def make_dedup_key(
    account_key: str | None,
    domain: str | None,
    capabilities: list[str],
    category: str | None,
) -> str:
    # Sort capabilities so "SSO and API" and "API and SSO" collapse to one key.
    who = account_key or (f"domain:{domain}" if domain else "unmapped")
    caps = ",".join(sorted(capabilities)) if capabilities else (category or "general")
    return f"{who}|{caps}|{category or 'none'}"


def cooldown_keys(capabilities: list[str], category: str | None) -> list[str]:
    return list(capabilities) or ([category] if category else [])


def decide(
    *,
    dedup_key: str,
    account_key: str | None,
    capabilities: list[str],
    category: str | None,
    band: str,
    renewal_days: int | None,
    priors: list[PriorSignal],
    cooldowns: list[CooldownView],
    now: datetime,
    rules: Rules,
) -> Decision:
    # Dedup is checked before cooldown. Inside 24 hours the repeat is the same request.
    # After that window, a hot capability still suppresses a new page for cooldown_hours.
    cutoff = now - timedelta(hours=rules.dedup_hours)
    for prior in priors:
        if (
            prior.dedup_key == dedup_key
            and prior.created_at >= cutoff
            and prior.disposition not in {"deduped", "noise"}
        ):
            return Decision(
                disposition="deduped",
                duplicate_of=prior.id,
                page_channel=False,
                page_owner=False,
                copy_csm=False,
                record_demand=False,
                set_cooldown=False,
            )

    keys = cooldown_keys(capabilities, category)
    if account_key and keys:
        cool_cutoff = now - timedelta(hours=rules.cooldown_hours)
        hot = {(row.account_key, row.capability) for row in cooldowns if row.last_routed_at >= cool_cutoff}
        if any((account_key, key) in hot for key in keys):
            return Decision(
                disposition="cooldown",
                duplicate_of=None,
                page_channel=False,
                page_owner=False,
                copy_csm=False,
                record_demand=True,
                set_cooldown=False,
            )

    if band == "route":
        copy_csm = renewal_days is not None and renewal_days <= rules.copy_csm_within_days
        return Decision("routed", None, True, True, copy_csm, True, True)
    if band == "queue":
        return Decision("queued", None, True, False, False, True, True)
    return Decision("logged", None, False, False, False, True, False)
