"""Shared fixtures. Each test gets its own SQLite file and the pinned demo clock."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def sign(body: bytes, secret: str = "test-secret", timestamp: str | None = None) -> dict[str, str]:
    import time

    stamp = timestamp or str(int(time.time()))
    digest = hmac.new(secret.encode(), f"v0:{stamp}:".encode() + body, hashlib.sha256).hexdigest()
    return {
        "X-Slack-Request-Timestamp": stamp,
        "X-Slack-Signature": f"v0={digest}",
    }


@pytest.fixture
def database_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    url = f"sqlite:///{tmp_path / 'quay.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SLACK_SIGNING_SECRET", "test-secret")
    monkeypatch.setenv("QUAY_AS_OF", "2026-12-02")
    monkeypatch.setenv("QUAY_SYNTHETIC_ONLY", "true")
    monkeypatch.setenv("CRM_PROVIDER", "mock")
    monkeypatch.setenv("BACKLOG_PROVIDER", "mock")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "")
    from quay.config import get_settings
    from quay.db import reset_engine

    get_settings.cache_clear()
    reset_engine()
    from quay.demo.run import migrate

    migrate(url)
    reset_engine()
    get_settings.cache_clear()
    return url


@pytest.fixture
def client(database_url: str) -> Iterator[TestClient]:
    from quay.app import create_app
    from quay.config import get_settings
    from quay.db import reset_engine

    application = create_app()
    with TestClient(application) as test_client:
        yield test_client
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture
def seeded(client: TestClient) -> TestClient:
    from quay.catalog.seed import seed_catalog
    from quay.config import get_settings
    from quay.db import session_scope

    with session_scope() as session:
        seed_catalog(session, when=get_settings().clock())
    return client
