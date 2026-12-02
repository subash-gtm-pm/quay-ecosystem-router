"""Slack request signature verification. Rejects stale timestamps and bad HMACs."""

from __future__ import annotations

import hashlib
import hmac
import time


class SignatureError(Exception):
    pass


def verify_signature(
    body: bytes,
    timestamp: str | None,
    signature: str | None,
    secret: str,
    *,
    skew_seconds: int = 300,
    now: float | None = None,
) -> None:
    if not timestamp or not signature:
        raise SignatureError("missing signature headers")
    try:
        stamp = int(timestamp)
    except ValueError as exc:
        raise SignatureError("bad timestamp") from exc
    current = time.time() if now is None else now
    if abs(current - stamp) > skew_seconds:
        raise SignatureError("timestamp outside the allowed window")
    base = f"v0:{timestamp}:".encode() + body
    digest = hmac.new(secret.encode("utf-8"), base, hashlib.sha256).hexdigest()
    expected = f"v0={digest}"
    if not hmac.compare_digest(expected, signature):
        raise SignatureError("signature mismatch")
