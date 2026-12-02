"""Offline demo. Resets the local database, replays the fictional queue, prints measured metrics."""

from __future__ import annotations

import argparse
import json
import os
from datetime import timedelta
from pathlib import Path

from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from alembic import command
from quay.catalog.seed import seed_catalog
from quay.config import get_settings
from quay.db import Base, make_engine, reset_engine, session_scope
from quay.demo.scenarios import FOLLOW_UPS, SCENARIOS
from quay.domain import Draft
from quay.models import Account, Signal
from quay.runtime import Services, build_services
from quay.services.escalate import run_escalations
from quay.services.metrics import collect_metrics, format_report

ROOT = Path(__file__).resolve().parents[2]


def migrate(url: str) -> None:
    from quay.db import ensure_sqlite_parent

    ensure_sqlite_parent(url)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def reset_database(url: str) -> None:
    if url.startswith("sqlite"):
        raw = url.removeprefix("sqlite:///")
        if raw and raw != ":memory:" and not raw.startswith("file:"):
            path = Path(raw)
            if path.exists():
                path.unlink()
        return
    import quay.models  # noqa: F401

    engine = make_engine(url)
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
        if engine.dialect.name == "postgresql":
            connection.execute(text("DROP FUNCTION IF EXISTS quay_audit_append_only() CASCADE"))
    engine.dispose()


def _draft(row: dict[str, object], index: int, services: Services) -> Draft:
    now = services.settings.clock()
    occurred = now + timedelta(seconds=index)
    if row.get("hours_ago"):
        occurred = now - timedelta(hours=float(row["hours_ago"]))  # type: ignore[arg-type]
    elif row.get("minutes_ago"):
        occurred = now - timedelta(minutes=float(row["minutes_ago"]))  # type: ignore[arg-type]
    seats = row.get("seats_affected")
    return Draft(
        source=str(row["source"]),
        text=str(row["text"]),
        external_event_id=str(row["external_event_id"]),
        team_id=row.get("team_id") if isinstance(row.get("team_id"), str) else None,
        channel_id=row.get("channel_id") if isinstance(row.get("channel_id"), str) else None,
        user_id=row.get("user_id") if isinstance(row.get("user_id"), str) else None,
        user_name=row.get("user_name") if isinstance(row.get("user_name"), str) else None,
        shared_channel=bool(row.get("shared_channel", False)),
        category=row.get("category") if isinstance(row.get("category"), str) else None,
        urgency=row.get("urgency") if isinstance(row.get("urgency"), str) else None,
        blocker=row["blocker"] if "blocker" in row else None,  # type: ignore[arg-type]
        seats_affected=int(seats) if isinstance(seats, int) else None,
        capability_text=row.get("capability_text") if isinstance(row.get("capability_text"), str) else None,
        domain_hint=row.get("domain_hint") if isinstance(row.get("domain_hint"), str) else None,
        occurred_at=occurred,
        actor="simulator",
    )


def simulate(services: Services | None = None, session=None) -> None:  # type: ignore[no-untyped-def]
    """Replay the fictional queue. A passed session is left for the caller to commit."""
    services = services or build_services()
    if session is not None:
        _simulate(session, services)
        return
    from quay.db import get_sessionmaker

    owned = get_sessionmaker()()
    try:
        _simulate(owned, services)
        owned.commit()
    except Exception:
        owned.rollback()
        raise
    finally:
        owned.close()


def _simulate(session, services: Services) -> None:  # type: ignore[no-untyped-def]
    seed_catalog(session, when=services.settings.clock())
    for index, row in enumerate(SCENARIOS):
        services.intake.ingest(session, _draft(row, index, services))
    for item in FOLLOW_UPS:
        signal = session.query(Signal).filter_by(external_event_id=str(item["external_event_id"])).one()
        actor = str(item["actor"])
        action = str(item["action"])
        if action == "claim" and not signal.claimed_by:
            services.actions.claim(session, signal.id, actor)
        elif action == "opportunity":
            services.actions.create_opportunity(session, signal.id, actor)
        elif action == "snooze" and signal.status not in {"snoozed", "opportunity_created"}:
            services.actions.snooze(session, signal.id, actor, int(item["hours"]))
    run_escalations(session, services.settings, services.rules, services.slack)


def database_ready() -> bool:
    try:
        with session_scope() as session:
            session.query(Account).limit(1).all()
        return True
    except OperationalError:
        return False


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="quay-demo")
    parser.add_argument("--if-empty", action="store_true", help="Seed only when the catalog is empty.")
    parser.add_argument("--no-reset", action="store_true", help="Keep the current database file.")
    parser.add_argument("--metrics", default="docs/demo-metrics.json")
    args = parser.parse_args(argv)

    os.environ.setdefault("QUAY_AS_OF", "2026-12-02")
    os.environ.setdefault("QUAY_SYNTHETIC_ONLY", "true")
    get_settings.cache_clear()
    reset_engine()
    settings = get_settings()
    if not args.if_empty and not args.no_reset:
        reset_database(settings.database_url)
        reset_engine()
    migrate(settings.database_url)
    reset_engine()
    services = build_services()
    with session_scope() as session:
        populated = session.query(Account).count() > 0
    if args.if_empty and populated:
        pass
    else:
        simulate(services)
    with session_scope() as session:
        metrics = collect_metrics(session, services.settings)
    path = Path(args.metrics)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(format_report(metrics))
    print(f"metrics_file                     {path}")


if __name__ == "__main__":
    main()
