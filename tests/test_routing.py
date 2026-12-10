"""Routing decisions without a database: dedup, cooldown, and who gets paged."""

from __future__ import annotations

from datetime import datetime, timedelta

from quay.routing.engine import CooldownView, PriorSignal, decide, make_dedup_key
from quay.scoring.engine import load_rules


def test_duplicate_inside_the_window_is_suppressed() -> None:
    rules = load_rules()
    now = datetime(2026, 12, 2, 15, 0, 0)
    key = make_dedup_key("acct_northline", "northline.example", ["sso"], "integration")
    decision = decide(
        dedup_key=key,
        account_key="acct_northline",
        capabilities=["sso"],
        category="integration",
        band="route",
        renewal_days=18,
        priors=[PriorSignal("sig_old", key, now - timedelta(hours=2), "routed")],
        cooldowns=[],
        now=now,
        rules=rules,
    )
    assert decision.disposition == "deduped"
    assert decision.duplicate_of == "sig_old"
    assert decision.record_demand is False


def test_cooldown_after_the_dedup_window() -> None:
    rules = load_rules()
    now = datetime(2026, 12, 2, 15, 0, 0)
    decision = decide(
        dedup_key="acct|sso|integration",
        account_key="acct",
        capabilities=["sso"],
        category="integration",
        band="route",
        renewal_days=10,
        priors=[PriorSignal("sig_old", "acct|sso|integration", now - timedelta(hours=30), "routed")],
        cooldowns=[CooldownView("acct", "sso", now - timedelta(hours=30))],
        now=now,
        rules=rules,
    )
    assert decision.disposition == "cooldown"
    assert decision.page_channel is False
    assert decision.record_demand is True


def test_route_band_pages_the_owner_and_copies_csm_near_renewal() -> None:
    rules = load_rules()
    now = datetime(2026, 12, 2, 15, 0, 0)
    decision = decide(
        dedup_key="fresh",
        account_key="acct",
        capabilities=["api"],
        category="integration",
        band="route",
        renewal_days=40,
        priors=[],
        cooldowns=[],
        now=now,
        rules=rules,
    )
    assert decision.disposition == "routed"
    assert decision.page_owner is True
    assert decision.copy_csm is True
    assert decision.set_cooldown is True
