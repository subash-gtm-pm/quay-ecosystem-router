"""Load YAML scoring rules and turn a request plus an account into a capped score.

Point values live only in rules.yaml so a seller can change a weight without a code change.
ARR, seats, and renewal each contribute one band. Stacking every band would count the same fact twice.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Rules:
    version: int
    max_score: int
    route_threshold: int
    queue_threshold: int
    dedup_hours: int
    cooldown_hours: int
    escalation_minutes: int
    copy_csm_within_days: int
    points: dict[str, int]
    seat_minimums: dict[str, int]
    arr_minimums: dict[str, int]
    renewal_bands: list[tuple[str, int]]
    expansion: dict[str, float]
    enterprise_capabilities: set[str] = field(default_factory=set)


@dataclass
class ScoreResult:
    score: int
    band: str
    reasons: list[dict[str, Any]]
    uncapped: int


def default_rules_path() -> Path:
    return Path(__file__).with_name("rules.yaml")


def load_rules(path: Path | None = None) -> Rules:
    source = path or default_rules_path()
    raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    bands = [(item["code"], int(item["max_days"])) for item in raw["renewal_bands"]]
    bands.sort(key=lambda item: item[1])
    return Rules(
        version=int(raw["version"]),
        max_score=int(raw["max_score"]),
        route_threshold=int(raw["thresholds"]["route"]),
        queue_threshold=int(raw["thresholds"]["queue"]),
        dedup_hours=int(raw["dedup_hours"]),
        cooldown_hours=int(raw["cooldown_hours"]),
        escalation_minutes=int(raw["escalation_minutes"]),
        copy_csm_within_days=int(raw["copy_csm_within_days"]),
        points={key: int(value) for key, value in raw["points"].items()},
        seat_minimums={key: int(value) for key, value in raw["seat_minimums"].items()},
        arr_minimums={key: int(value) for key, value in raw["arr_minimums"].items()},
        renewal_bands=bands,
        expansion={key: float(value) for key, value in raw["expansion_estimate"].items()},
        enterprise_capabilities=set(raw["enterprise_capabilities"]),
    )


def _band_code(value: int, minimums: dict[str, int]) -> str | None:
    # Highest matching minimum wins. A $480k account must not also collect the $100k points.
    for code, minimum in sorted(minimums.items(), key=lambda item: item[1], reverse=True):
        if value >= minimum:
            return code
    return None


def _renewal_code(days: int, rules: Rules) -> str | None:
    if days < 0:
        return "renewal_overdue"
    for code, max_days in rules.renewal_bands:
        if days <= max_days:
            return code
    return None


def score_request(
    *,
    account: Any | None,
    capabilities: list[str],
    urgency: str,
    blocker: bool,
    seats: int | None,
    multi_team: bool,
    shared_channel: bool,
    as_of: date,
    rules: Rules,
) -> ScoreResult:
    """Score one request from the YAML points only.

    The total is capped so a large enterprise ask cannot outrun the scale the thresholds were written for.
    The uncapped total is kept as score_capped, with zero points, so the card can show the cut.
    """
    reasons: list[dict[str, Any]] = []
    total = 0

    def add(code: str | None, *, force: bool = False) -> None:
        nonlocal total
        if not code:
            return
        points = int(rules.points.get(code, 0))
        if points or force:
            reasons.append({"code": code, "points": points})
            total += points

    if account is None:
        add("account_unmapped", force=True)
    else:
        add(f"tier_{account.tier}")
        renewal = getattr(account, "renewal_date", None)
        if renewal is not None:
            add(_renewal_code((renewal - as_of).days, rules))
        arr = getattr(account, "arr_usd", None)
        if arr:
            add(_band_code(int(arr), rules.arr_minimums))
    if blocker:
        add("rollout_blocker")
    add(f"urgency_{urgency}")
    if seats is not None:
        add(_band_code(int(seats), rules.seat_minimums))
    for capability in capabilities:
        add(f"capability_{capability}")
    if multi_team:
        add("multi_team")
    if shared_channel:
        add("shared_channel")

    uncapped = total
    score = min(total, rules.max_score)
    if uncapped > rules.max_score:
        reasons.append({"code": "score_capped", "points": 0, "uncapped": uncapped})
    if score >= rules.route_threshold:
        band = "route"
    elif score >= rules.queue_threshold:
        band = "queue"
    else:
        band = "log"
    return ScoreResult(score=score, band=band, reasons=reasons, uncapped=uncapped)


def estimate_expansion_usd(
    *,
    arr: int | None,
    seats: int | None,
    blocker: bool,
    capabilities: list[str],
    rules: Rules,
) -> int:
    """Illustrative expansion dollars. A planning fraction of ARR, not a forecast or a quote.

    The highest matching fraction wins. A blocker on an enterprise capability uses the top fraction
    so the card does not add the blocker fraction on top of the capability fraction.
    """
    enterprise = bool(set(capabilities) & rules.enterprise_capabilities)
    if arr:
        fraction = float(rules.expansion["base_fraction"])
        if enterprise:
            fraction = max(fraction, float(rules.expansion["capability_fraction"]))
        if blocker:
            fraction = max(fraction, float(rules.expansion["blocker_fraction"]))
        if blocker and enterprise:
            fraction = max(fraction, float(rules.expansion["blocker_and_capability_fraction"]))
        return int(round(arr * fraction))
    if seats:
        return int(seats) * int(rules.expansion["seat_fallback_usd"])
    return 0
