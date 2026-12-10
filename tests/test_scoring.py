"""Scoring bands, the 100-point cap, and the illustrative expansion fraction."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from quay.scoring.engine import estimate_expansion_usd, load_rules, score_request


def test_enterprise_blocker_near_renewal_caps_at_100() -> None:
    rules = load_rules()
    account = SimpleNamespace(tier="enterprise", arr_usd=480_000, renewal_date=date(2026, 12, 20))
    result = score_request(
        account=account,
        capabilities=["sso"],
        urgency="blocker",
        blocker=True,
        seats=240,
        multi_team=True,
        shared_channel=False,
        as_of=date(2026, 12, 2),
        rules=rules,
    )
    assert result.score == 100
    assert result.band == "route"
    codes = [item["code"] for item in result.reasons]
    for expected in (
        "tier_enterprise",
        "renewal_within_30",
        "rollout_blocker",
        "urgency_blocker",
        "seats_200",
        "capability_sso",
        "arr_250k",
        "multi_team",
        "score_capped",
    ):
        assert expected in codes
    assert result.uncapped == 121


def test_starter_feature_stays_in_the_log_band() -> None:
    rules = load_rules()
    account = SimpleNamespace(tier="starter", arr_usd=18_000, renewal_date=date(2027, 9, 15))
    result = score_request(
        account=account,
        capabilities=[],
        urgency="low",
        blocker=False,
        seats=None,
        multi_team=False,
        shared_channel=False,
        as_of=date(2026, 12, 2),
        rules=rules,
    )
    assert result.score == 4
    assert result.band == "log"


def test_unmapped_account_is_a_reason() -> None:
    result = score_request(
        account=None,
        capabilities=["api"],
        urgency="medium",
        blocker=False,
        seats=None,
        multi_team=False,
        shared_channel=False,
        as_of=date(2026, 12, 2),
        rules=load_rules(),
    )
    assert result.reasons[0]["code"] == "account_unmapped"


def test_yaml_override_changes_the_score(tmp_path) -> None:
    path = tmp_path / "rules.yaml"
    from quay.scoring.engine import default_rules_path

    source = default_rules_path()
    raw = source.read_text(encoding="utf-8").replace("tier_enterprise: 25", "tier_enterprise: 1")
    path.write_text(raw, encoding="utf-8")
    rules = load_rules(path)
    account = SimpleNamespace(tier="enterprise", arr_usd=10_000, renewal_date=date(2027, 12, 1))
    result = score_request(
        account=account,
        capabilities=[],
        urgency="low",
        blocker=False,
        seats=None,
        multi_team=False,
        shared_channel=False,
        as_of=date(2026, 12, 2),
        rules=rules,
    )
    assert result.score == 1


def test_expansion_estimate_uses_the_blocker_and_capability_fraction() -> None:
    amount = estimate_expansion_usd(
        arr=480_000,
        seats=None,
        blocker=True,
        capabilities=["sso"],
        rules=load_rules(),
    )
    assert amount == 86_400
