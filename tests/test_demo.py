"""The offline demo funnel. Business counts are locked. Latency is only bounded."""

from __future__ import annotations

import json

from quay.config import get_settings
from quay.db import reset_engine
from quay.demo.run import main


def test_unpinned_clock_uses_the_wall_clock(monkeypatch) -> None:
    monkeypatch.setenv("QUAY_AS_OF", "")
    get_settings.cache_clear()
    clock = get_settings().clock()
    get_settings.cache_clear()
    assert clock.tzinfo is None
    assert clock.year >= 2026


def test_demo_prints_a_synthetic_funnel(database_url, tmp_path, capsys) -> None:
    metrics_path = tmp_path / "metrics.json"
    get_settings.cache_clear()
    reset_engine()
    main(["--no-reset", "--metrics", str(metrics_path)])
    captured = capsys.readouterr().out
    assert "synthetic" in captured.lower()
    assert "not customer data" in captured.lower()
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert metrics["synthetic"] is True
    assert metrics["non_synthetic_accounts"] == 0
    assert metrics["accounts"] == 18
    assert metrics["deduped"] >= 1
    assert metrics["cooldown_suppressed"] >= 1
    assert metrics["replays_ignored"] >= 1
    assert metrics["opportunities_created"] >= 1
    assert metrics["escalated"] >= 1
    assert metrics["arr_routed_usd"] > 0
    assert metrics["processing_p95_ms"] < 2000
    stable = {
        "as_of": "2026-12-02",
        "synthetic": True,
        "non_synthetic_accounts": 0,
        "accounts": 18,
        "requests_captured": 22,
        "noise_ignored": 1,
        "deduped": 1,
        "cooldown_suppressed": 1,
        "logged_only": 4,
        "queued": 4,
        "routed": 11,
        "arr_routed_usd": 4_704_000,
        "escalated": 1,
        "claimed": 1,
        "opportunities_created": 3,
        "opportunity_amount_usd": 383_400,
        "snoozed": 1,
        "replays_ignored": 1,
        "backlog_capabilities": 12,
        "top_capability": "Snowflake connector",
        "top_capability_key": "snowflake_connector",
        "top_capability_arr_usd": 1_200_000,
        "top_capability_requests": 1,
        "median_commercial_score": 75.0,
        "slack_cards_queued": 39,
        "webhook_deliveries": 20,
    }
    for key, value in stable.items():
        assert metrics[key] == value, key
