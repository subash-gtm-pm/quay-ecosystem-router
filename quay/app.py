"""HTTP surface: Slack endpoints, the operator API, and the console."""

from __future__ import annotations

import html
import logging
import secrets
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from quay import __version__
from quay.config import Settings, get_settings
from quay.db import get_db, session_scope
from quay.demo.run import simulate
from quay.domain import Draft
from quay.models import (
    Account,
    AppHomeSnapshot,
    AuditEvent,
    Installation,
    OAuthState,
    Signal,
    SlackOutbox,
)
from quay.runtime import Services, build_services
from quay.serialize import account_to_dict, audit_to_dict, outbox_to_dict, signal_to_dict
from quay.services.actions import ActionError
from quay.services.escalate import run_escalations
from quay.services.metrics import collect_metrics, demand_rollup
from quay.slack.blocks import request_modal, snooze_modal
from quay.slack.home import build_home_view
from quay.slack.payloads import (
    GLOBAL_SHORTCUT_CALLBACK,
    REQUEST_CALLBACK,
    ROUTE_MESSAGE_CALLBACK,
    SNOOZE_CALLBACK,
    ModalError,
    event_author_team,
    parse_block_action,
    parse_body,
    parse_request_modal,
    parse_snooze_modal,
    shared_channel,
)
from quay.slack.verify import SignatureError, verify_signature

log = logging.getLogger("quay")
CONSOLE = Path(__file__).resolve().parent / "console"
BOT_SCOPES = ",".join(
    [
        "commands",
        "chat:write",
        "users:read",
        "users:read.email",
        "app_mentions:read",
        "channels:history",
        "groups:history",
        "im:history",
        "mpim:history",
        "team:read",
    ]
)


class IntakeIn(BaseModel):
    text: str = ""
    source: str = "operator"
    team_id: str | None = None
    channel_id: str | None = None
    user_id: str | None = None
    user_name: str | None = None
    user_email: str | None = None
    shared_channel: bool = False
    category: str | None = None
    urgency: str | None = None
    blocker: bool | None = None
    seats_affected: int | None = Field(default=None, ge=0, le=1_000_000)
    capability_text: str | None = None
    domain_hint: str | None = None
    external_event_id: str | None = None


class ActorIn(BaseModel):
    actor: str = "Console operator"


class SnoozeIn(BaseModel):
    actor: str = "Console operator"
    hours: int = 24


def _services() -> Services:
    return build_services()


def _ensure(session: Session) -> None:
    try:
        session.query(Account).limit(1).all()
    except OperationalError as exc:
        session.rollback()
        raise HTTPException(
            status_code=503,
            detail="Database is not migrated. Run make demo or alembic upgrade head.",
        ) from exc


def _verified(request: Request, body: bytes, settings: Settings) -> dict:
    try:
        verify_signature(
            body,
            request.headers.get("x-slack-request-timestamp"),
            request.headers.get("x-slack-signature"),
            settings.slack_signing_secret,
            skew_seconds=settings.signature_skew_seconds,
        )
    except SignatureError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    try:
        return parse_body(body, request.headers.get("content-type", ""))
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(status_code=400, detail="Could not parse the Slack payload.") from exc


def _accounts(session: Session) -> dict[str, Account]:
    return {row.id: row for row in session.query(Account).all()}


def _signal_payload(session: Session, signal: Signal) -> dict:
    account = session.get(Account, signal.account_id) if signal.account_id else None
    return signal_to_dict(signal, account)


def _outcome_payload(session: Session, outcome) -> dict:  # type: ignore[no-untyped-def]
    signal = session.get(Signal, outcome.signal_id)
    return {
        "created": outcome.created,
        "message": outcome.message,
        "signal": _signal_payload(session, signal) if signal is not None else None,
    }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.quay_env == "production" and settings.slack_signing_secret == "demo-signing-secret":
        log.warning("SLACK_SIGNING_SECRET is still the demo default")
    try:
        services = build_services(settings)
        with session_scope() as session:
            run_escalations(session, settings, services.rules, services.slack)
    except OperationalError:
        log.warning("skipping startup escalation; database is not migrated")
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Quay",
        version=__version__,
        description=(
            "Route marketplace and Slack Connect integration demand to the account owner "
            "before the renewal window closes."
        ),
        lifespan=lifespan,
        # Built-in telemetry is off. FastAPI 0.165 passes positional arguments to
        # OpenTelemetry get_logger, which 1.46 rejects. The dependency pin is the
        # other half of that guard.
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )

    @app.get("/health")
    def health(session: Session = Depends(get_db)) -> dict:
        settings = get_settings()
        try:
            session.query(Account).limit(1).all()
            database = "ok"
        except OperationalError:
            session.rollback()
            database = "missing"
        return {
            "status": "ok" if database == "ok" else "degraded",
            "database": database,
            "version": __version__,
            "crm_mode": settings.crm_mode,
            "slack_mode": settings.slack_mode,
            "backlog_mode": settings.backlog_mode,
            "synthetic": settings.quay_synthetic_only,
        }

    @app.get("/api/bootstrap")
    def bootstrap(session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        settings = get_settings()
        rules = build_services(settings).rules
        return {
            "product": "Quay",
            "version": __version__,
            "synthetic": settings.quay_synthetic_only,
            "as_of": settings.as_of_date().isoformat(),
            "clock": settings.clock().isoformat() + "Z",
            "crm_mode": settings.crm_mode,
            "slack_mode": settings.slack_mode,
            "backlog_mode": settings.backlog_mode,
            "expansion_channel": settings.slack_expansion_channel,
            "slash_command": settings.slack_slash_command,
            "thresholds": {
                "route": rules.route_threshold,
                "queue": rules.queue_threshold,
                "dedup_hours": rules.dedup_hours,
                "cooldown_hours": rules.cooldown_hours,
                "escalation_minutes": rules.escalation_minutes,
            },
            "metrics": collect_metrics(session, settings),
        }

    @app.get("/api/signals")
    def list_signals(session: Session = Depends(get_db)) -> list[dict]:
        _ensure(session)
        accounts = _accounts(session)
        rows = session.query(Signal).order_by(Signal.score.desc(), Signal.occurred_at.desc()).all()
        return [signal_to_dict(row, accounts.get(row.account_id or "")) for row in rows]

    @app.get("/api/signals/{signal_id}")
    def get_signal(signal_id: str, session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        signal = session.get(Signal, signal_id)
        if signal is None:
            raise HTTPException(status_code=404, detail="Signal not found.")
        return _signal_payload(session, signal)

    @app.post("/api/signals/{signal_id}/claim")
    def claim_signal(signal_id: str, body: ActorIn, session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        services = _services()
        try:
            signal, idempotent = services.actions.claim(session, signal_id, body.actor)
        except ActionError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        message = f"Already claimed by {signal.claimed_by}." if idempotent else f"Claimed by {body.actor}."
        return {"idempotent": idempotent, "message": message, "signal": _signal_payload(session, signal)}

    @app.post("/api/signals/{signal_id}/opportunity")
    def open_opportunity(signal_id: str, body: ActorIn, session: Session = Depends(get_db)) -> Response:
        _ensure(session)
        services = _services()
        try:
            signal, idempotent, error = services.actions.create_opportunity(session, signal_id, body.actor)
        except ActionError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        if error:
            return JSONResponse({"detail": error}, status_code=502)
        message = (
            f"Opportunity {signal.crm_opportunity_id} already exists."
            if idempotent
            else f"Opportunity {signal.crm_opportunity_id} created in {signal.crm_provider}."
        )
        return JSONResponse(
            {"idempotent": idempotent, "message": message, "signal": _signal_payload(session, signal)}
        )

    @app.post("/api/signals/{signal_id}/snooze")
    def snooze_signal(signal_id: str, body: SnoozeIn, session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        services = _services()
        try:
            signal, idempotent = services.actions.snooze(session, signal_id, body.actor, body.hours)
        except ActionError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        message = (
            "Snooze left unchanged because an opportunity is already open."
            if idempotent
            else f"Snoozed for {body.hours} hours."
        )
        return {"idempotent": idempotent, "message": message, "signal": _signal_payload(session, signal)}

    @app.post("/api/intake")
    def intake(
        body: IntakeIn,
        session: Session = Depends(get_db),
        idempotency_key: str | None = Header(default=None),
    ) -> dict:
        _ensure(session)
        services = _services()
        draft = Draft(
            source=body.source,
            text=body.text,
            external_event_id=body.external_event_id or idempotency_key,
            team_id=body.team_id,
            channel_id=body.channel_id,
            user_id=body.user_id,
            user_name=body.user_name,
            user_email=body.user_email,
            shared_channel=body.shared_channel,
            category=body.category,
            urgency=body.urgency,
            blocker=body.blocker,
            seats_affected=body.seats_affected,
            capability_text=body.capability_text,
            domain_hint=body.domain_hint,
            actor=body.user_name or "operator",
        )
        outcome = services.intake.ingest(session, draft)
        return _outcome_payload(session, outcome)

    @app.post("/api/samples/slack-connect")
    def sample_connect(session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        services = _services()
        draft = Draft(
            source="message",
            text=(
                "Our broker desk needs the Salesforce connector before we add 220 seats. "
                "This is blocking the expansion."
            ),
            external_event_id=f"sample_{uuid4().hex[:10]}",
            team_id="T_REDCEDAR",
            channel_id="C_REDCEDAR_CONNECT",
            user_id="U_REDCEDAR",
            shared_channel=True,
            actor="console",
        )
        return _outcome_payload(session, services.intake.ingest(session, draft))

    @app.post("/api/demo/load")
    def load_demo(session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        if session.query(Account).count() == 0:
            simulate(build_services(), session)
        return collect_metrics(session, get_settings())

    @app.get("/api/demand")
    def demand(session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        rows = demand_rollup(session)
        return {
            "synthetic": True,
            "note": "ARR is counted once per account. A repeat request does not double the dollars.",
            "rows": rows,
        }

    @app.get("/api/accounts")
    def accounts(session: Session = Depends(get_db)) -> list[dict]:
        _ensure(session)
        rows = session.query(Account).order_by(Account.arr_usd.desc()).all()
        return [account_to_dict(row) for row in rows]

    @app.get("/api/audit")
    def audit_log(session: Session = Depends(get_db)) -> list[dict]:
        _ensure(session)
        rows = session.query(AuditEvent).order_by(AuditEvent.id.desc()).limit(200).all()
        return [audit_to_dict(row) for row in rows]

    @app.get("/api/outbox")
    def outbox(session: Session = Depends(get_db)) -> list[dict]:
        _ensure(session)
        rows = session.query(SlackOutbox).order_by(SlackOutbox.id.desc()).limit(120).all()
        return [outbox_to_dict(row) for row in rows]

    @app.get("/api/app-home")
    def app_home(session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        return {"view": build_home_view(session, get_settings())}

    @app.get("/api/metrics")
    def metrics(session: Session = Depends(get_db)) -> dict:
        _ensure(session)
        return collect_metrics(session, get_settings())

    @app.post("/slack/commands")
    async def slack_commands(request: Request, session: Session = Depends(get_db)) -> JSONResponse:
        body = await request.body()
        settings = get_settings()
        payload = _verified(request, body, settings)
        if payload.get("command") != settings.slack_slash_command:
            return JSONResponse(
                {
                    "response_type": "ephemeral",
                    "text": f"Unknown command. Try {settings.slack_slash_command}.",
                }
            )
        view = request_modal(
            channel_id=payload.get("channel_id"),
            prefill=str(payload.get("text") or ""),
            team_id=payload.get("team_id"),
        )
        build_services(settings).slack.views_open(
            session,
            str(payload.get("trigger_id") or "missing-trigger"),
            view,
            when=settings.clock(),
        )
        return JSONResponse({"response_type": "ephemeral", "text": "Opening the feature request form…"})

    @app.post("/slack/interactions")
    async def slack_interactions(request: Request, session: Session = Depends(get_db)) -> Response:
        body = await request.body()
        settings = get_settings()
        payload = _verified(request, body, settings)
        services = build_services(settings)
        kind = payload.get("type")
        callback = (payload.get("view") or {}).get("callback_id") or payload.get("callback_id")
        if kind == "view_submission" and callback == REQUEST_CALLBACK:
            try:
                parsed = parse_request_modal(payload)
            except ModalError as exc:
                return JSONResponse({"response_action": "errors", "errors": exc.errors})
            draft = Draft(
                source="modal",
                text=parsed["detail"],
                external_event_id=f"modal:{payload.get('trigger_id') or uuid4().hex[:12]}",
                team_id=parsed["team_id"],
                channel_id=parsed["channel_id"],
                user_id=parsed["user_id"],
                user_name=parsed["user_name"],
                category=parsed["category"],
                urgency=parsed["urgency"],
                blocker=parsed["blocker"],
                seats_affected=parsed["seats_affected"],
                capability_text=parsed["capability_text"],
                domain_hint=parsed["domain_hint"],
                actor=parsed["user_name"] or "slack",
            )
            services.intake.ingest(session, draft)
            return JSONResponse({"response_action": "clear"})
        if kind == "view_submission" and callback == SNOOZE_CALLBACK:
            try:
                parsed = parse_snooze_modal(payload)
            except ModalError as exc:
                return JSONResponse({"response_action": "errors", "errors": exc.errors})
            try:
                services.actions.snooze(session, parsed["signal_id"], parsed["user_name"], parsed["hours"])
            except ActionError:
                return Response(status_code=200)
            return JSONResponse({"response_action": "clear"})
        if kind == "message_action" or callback == ROUTE_MESSAGE_CALLBACK:
            message = payload.get("message") or {}
            user = payload.get("user") or {}
            channel = payload.get("channel") or {}
            team = payload.get("team") or {}
            services.intake.ingest(
                session,
                Draft(
                    source="shortcut",
                    text=str(message.get("text") or ""),
                    external_event_id=f"shortcut:{channel.get('id')}:{message.get('ts')}",
                    team_id=team.get("id"),
                    channel_id=channel.get("id"),
                    user_id=user.get("id"),
                    user_name=user.get("name") or user.get("username"),
                    shared_channel=shared_channel(payload),
                    actor=user.get("name") or "slack",
                ),
            )
            return Response(status_code=200)
        if kind == "shortcut" or callback == GLOBAL_SHORTCUT_CALLBACK:
            user = payload.get("user") or {}
            team = payload.get("team") or {}
            services.slack.views_open(
                session,
                str(payload.get("trigger_id") or "missing-trigger"),
                request_modal(channel_id=None, team_id=team.get("id")),
                when=settings.clock(),
            )
            return Response(status_code=200)
        if kind == "block_actions":
            action = parse_block_action(payload)
            action_id = action["action_id"]
            try:
                if action_id == "open_request_modal":
                    services.slack.views_open(
                        session,
                        str(action["trigger_id"] or "missing-trigger"),
                        request_modal(channel_id=None, team_id=(payload.get("team") or {}).get("id")),
                        when=settings.clock(),
                    )
                elif action_id == "snooze_signal" and action["signal_id"]:
                    services.slack.views_open(
                        session,
                        str(action["trigger_id"] or "missing-trigger"),
                        snooze_modal(str(action["signal_id"])),
                        when=settings.clock(),
                    )
                elif action_id == "claim_signal" and action["signal_id"]:
                    services.actions.claim(session, str(action["signal_id"]), str(action["user_name"]))
                elif action_id == "create_opportunity" and action["signal_id"]:
                    _signal, _idempotent, error = services.actions.create_opportunity(
                        session, str(action["signal_id"]), str(action["user_name"])
                    )
                    if error:
                        log.warning("opportunity create failed: %s", error)
            except ActionError as exc:
                log.info("slack action skipped: %s", exc.detail)
            return Response(status_code=200)
        return Response(status_code=200)

    @app.post("/slack/events")
    async def slack_events(request: Request, session: Session = Depends(get_db)) -> dict:
        body = await request.body()
        settings = get_settings()
        payload = _verified(request, body, settings)
        if payload.get("type") == "url_verification":
            return {"challenge": payload.get("challenge")}
        if payload.get("type") != "event_callback":
            return {"ok": True}
        event = payload.get("event") or {}
        services = build_services(settings)
        if event.get("type") == "app_home_opened":
            view = build_home_view(session, settings)
            session.add(
                AppHomeSnapshot(
                    user_id=event.get("user"),
                    view=view,
                    published_at=settings.clock(),
                )
            )
            if event.get("user"):
                services.slack.views_publish(session, str(event["user"]), view, when=settings.clock())
            return {"ok": True}
        if event.get("subtype") or event.get("bot_id") or event.get("type") not in {"app_mention", "message"}:
            return {"ok": True}
        text = str(event.get("text") or "")
        if not text.strip():
            return {"ok": True}
        external = str(payload.get("event_id") or f"msg:{event.get('channel')}:{event.get('ts')}")
        services.intake.ingest(
            session,
            Draft(
                source=str(event.get("type")),
                text=text,
                external_event_id=external,
                team_id=event_author_team(payload),
                channel_id=event.get("channel"),
                user_id=event.get("user"),
                shared_channel=shared_channel(payload),
                actor="slack",
            ),
        )
        return {"ok": True}

    @app.get("/slack/install")
    def install(session: Session = Depends(get_db)) -> Response:
        settings = get_settings()
        if not settings.slack_client_id:
            return HTMLResponse(_install_page(settings, connected=False))
        state = secrets.token_urlsafe(24)
        session.add(OAuthState(state=state, created_at=settings.clock()))
        query = urllib.parse.urlencode(
            {
                "client_id": settings.slack_client_id,
                "scope": BOT_SCOPES,
                "redirect_uri": settings.public_base_url.rstrip("/") + "/slack/oauth/callback",
                "state": state,
            }
        )
        return RedirectResponse(f"https://slack.com/oauth/v2/authorize?{query}")

    @app.get("/slack/oauth/callback")
    def oauth_callback(
        code: str = "",
        state: str = "",
        session: Session = Depends(get_db),
    ) -> HTMLResponse:
        settings = get_settings()
        saved = session.get(OAuthState, state)
        if saved is None:
            raise HTTPException(status_code=400, detail="Unknown or reused OAuth state.")
        session.delete(saved)
        if not code:
            raise HTTPException(status_code=400, detail="Slack did not return a code.")
        if not settings.slack_client_id or not settings.slack_client_secret:
            raise HTTPException(status_code=400, detail="Slack OAuth client credentials are not configured.")
        try:
            response = httpx.post(
                "https://slack.com/api/oauth.v2.access",
                data={
                    "client_id": settings.slack_client_id,
                    "client_secret": settings.slack_client_secret,
                    "code": code,
                    "redirect_uri": settings.public_base_url.rstrip("/") + "/slack/oauth/callback",
                },
                timeout=10.0,
            )
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="Slack OAuth exchange failed.") from exc
        if not data.get("ok"):
            raise HTTPException(status_code=400, detail="Slack rejected the OAuth code.")
        team = data.get("team") or {}
        team_id = str(team.get("id") or "")
        if not team_id:
            raise HTTPException(status_code=400, detail="Slack did not return a workspace id.")
        session.merge(
            Installation(
                team_id=team_id,
                team_name=str(team.get("name") or ""),
                bot_token=str(data.get("access_token") or ""),
                bot_user_id=str(data.get("bot_user_id") or "") or None,
                installer_user_id=str((data.get("authed_user") or {}).get("id") or "") or None,
                scope=str(data.get("scope") or ""),
                raw={
                    "team": {"id": team_id, "name": team.get("name")},
                    "app_id": data.get("app_id"),
                    "scope": data.get("scope"),
                    "bot_user_id": data.get("bot_user_id"),
                    "enterprise": data.get("enterprise"),
                },
                installed_at=settings.clock(),
            )
        )
        safe_name = html.escape(str(team.get("name") or team_id))
        return HTMLResponse(
            f"<html><body><p>Quay is installed for {safe_name}.</p>"
            "<p>The bot token stays on the server. Return to the <a href='/'>operator console</a>.</p>"
            "</body></html>"
        )

    @app.get("/")
    def console() -> FileResponse:
        return FileResponse(CONSOLE / "index.html")

    app.mount("/static", StaticFiles(directory=CONSOLE), name="static")
    return app


def _install_page(settings: Settings, *, connected: bool) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Install Quay</title>
<style>
  body {{ margin: 0; background: #f4f0e7; color: #17211f; font: 16px/1.5 Georgia, serif; }}
  main {{ max-width: 640px; margin: 48px auto; padding: 0 20px; }}
  h1 {{ font-weight: 500; letter-spacing: -0.03em; }}
  code {{ font-family: ui-monospace, monospace; }}
</style></head>
<body><main>
  <p>Quay</p>
  <h1>Slack installation is scaffolded. This process is in offline demo mode.</h1>
  <p>Set <code>SLACK_CLIENT_ID</code> and <code>SLACK_CLIENT_SECRET</code>, point the manifest
  request URLs at <code>{html.escape(settings.public_base_url)}</code>, and open this page again.
  The manifest lives at <code>slack/manifest.yaml</code>.</p>
  <p>The operator console already runs against the synthetic catalog. No workspace is required.</p>
  <p><a href="/">Open the console</a></p>
  <p>Connected: {str(connected).lower()}</p>
</main></body></html>"""


app = create_app()
