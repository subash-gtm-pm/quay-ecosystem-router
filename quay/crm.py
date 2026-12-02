"""CRM projections. Offline mock is the default. Live calls need tokens and never run in the demo."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy.orm import Session

from quay.config import Settings
from quay.ids import new_id
from quay.models import Opportunity
from quay.scoring.engine import Rules, estimate_expansion_usd


@dataclass
class CRMWrite:
    ok: bool
    provider: str
    external_id: str
    mode: str
    amount_usd: int
    name: str
    stage: str
    payload: dict[str, Any]
    error: str | None = None


def salesforce_opportunity_payload(
    *,
    name: str,
    amount: int,
    close_date: str,
    owner: str | None,
    description: str,
) -> dict[str, Any]:
    return {
        "Name": name[:120],
        "StageName": "Qualification",
        "CloseDate": close_date,
        "Amount": amount,
        "LeadSource": "Quay",
        "Type": "Existing Business",
        "Description": description[:32000],
        "OwnerAlias": owner,
    }


def hubspot_deal_payload(
    *,
    name: str,
    amount: int,
    close_date: str,
    description: str,
) -> dict[str, Any]:
    return {
        "properties": {
            "dealname": name[:200],
            "amount": str(amount),
            "dealstage": "qualifiedtobuy",
            "pipeline": "default",
            "closedate": close_date,
            "description": description[:65000],
        }
    }


def _description(signal: Any) -> str:
    codes = ", ".join(item["code"] for item in (signal.reasons or []))
    return (
        f"Quay expansion signal {signal.id}. Score {signal.score}. "
        f"Reasons: {codes}. Request: {signal.raw_text}"
    )


def _close_date(signal: Any, settings: Settings) -> str:
    if signal.renewal_at_capture is not None:
        return signal.renewal_at_capture.isoformat()
    return (settings.as_of_date() + timedelta(days=30)).isoformat()


def _amount(signal: Any, rules: Rules) -> int:
    if signal.illustrative_amount_usd:
        return int(signal.illustrative_amount_usd)
    return estimate_expansion_usd(
        arr=signal.arr_at_capture,
        seats=signal.seats_affected,
        blocker=bool(signal.blocker),
        capabilities=list(signal.capabilities or []),
        rules=rules,
    )


class SalesforceAdapter:
    provider = "salesforce"

    def __init__(self, settings: Settings, *, force_mock: bool = False) -> None:
        self.settings = settings
        self.force_mock = force_mock

    def upsert(self, session: Session, signal: Any, account: Any | None, rules: Rules) -> CRMWrite:
        name = f"{account.name if account else signal.domain or 'Unmapped'} — {signal.title}"
        amount = _amount(signal, rules)
        close_date = _close_date(signal, self.settings)
        payload = salesforce_opportunity_payload(
            name=name,
            amount=amount,
            close_date=close_date,
            owner=account.ae_name if account else None,
            description=_description(signal),
        )
        provider = "mock" if self.force_mock else "salesforce"
        if self.force_mock or not (
            self.settings.salesforce_instance_url and self.settings.salesforce_access_token
        ):
            external = f"{'mock' if self.force_mock else 'offline_sf'}_{signal.id}"
            mode = "mock" if self.force_mock else "offline-mock"
            self._persist(session, signal, account, provider, external, mode, amount, name, payload)
            return CRMWrite(True, provider, external, mode, amount, name, "Qualification", payload)

        url = self.settings.salesforce_instance_url.rstrip("/") + "/services/data/v59.0/sobjects/Opportunity"
        try:
            response = httpx.post(
                url,
                headers={"Authorization": f"Bearer {self.settings.salesforce_access_token}"},
                json=payload,
                timeout=8.0,
            )
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            return CRMWrite(False, provider, "", "live", amount, name, "Qualification", payload, str(exc))
        if response.status_code >= 300 or not data.get("success", response.is_success):
            message = str(data.get("message") or data.get("errors") or response.status_code)
            return CRMWrite(False, provider, "", "live", amount, name, "Qualification", payload, message)
        external = str(data.get("id") or "")
        if not external:
            return CRMWrite(False, provider, "", "live", amount, name, "Qualification", payload, "missing id")
        self._persist(session, signal, account, provider, external, "live", amount, name, payload)
        return CRMWrite(True, provider, external, "live", amount, name, "Qualification", payload)

    def _persist(
        self,
        session: Session,
        signal: Any,
        account: Any | None,
        provider: str,
        external: str,
        mode: str,
        amount: int,
        name: str,
        payload: dict[str, Any],
    ) -> None:
        session.add(
            Opportunity(
                id=new_id("opp"),
                signal_id=signal.id,
                account_id=account.id if account else None,
                provider=provider,
                external_id=external,
                name=name[:200],
                amount_usd=amount,
                stage="Qualification",
                owner_name=account.ae_name if account else None,
                mode=mode,
                payload=payload,
                created_at=self.settings.clock(),
            )
        )


class HubSpotAdapter:
    provider = "hubspot"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def upsert(self, session: Session, signal: Any, account: Any | None, rules: Rules) -> CRMWrite:
        name = f"{account.name if account else signal.domain or 'Unmapped'} — {signal.title}"
        amount = _amount(signal, rules)
        close_date = _close_date(signal, self.settings)
        payload = hubspot_deal_payload(
            name=name, amount=amount, close_date=close_date, description=_description(signal)
        )
        if not self.settings.hubspot_access_token:
            external = f"offline_hs_{signal.id}"
            self._persist(session, signal, account, external, "offline-mock", amount, name, payload)
            return CRMWrite(
                True, "hubspot", external, "offline-mock", amount, name, "qualifiedtobuy", payload
            )
        try:
            response = httpx.post(
                "https://api.hubapi.com/crm/v3/objects/deals",
                headers={"Authorization": f"Bearer {self.settings.hubspot_access_token}"},
                json=payload,
                timeout=8.0,
            )
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            return CRMWrite(False, "hubspot", "", "live", amount, name, "qualifiedtobuy", payload, str(exc))
        if response.status_code >= 300 or not data.get("id"):
            message = str(data.get("message") or response.status_code)
            return CRMWrite(False, "hubspot", "", "live", amount, name, "qualifiedtobuy", payload, message)
        external = str(data["id"])
        self._persist(session, signal, account, external, "live", amount, name, payload)
        return CRMWrite(True, "hubspot", external, "live", amount, name, "qualifiedtobuy", payload)

    def _persist(
        self,
        session: Session,
        signal: Any,
        account: Any | None,
        external: str,
        mode: str,
        amount: int,
        name: str,
        payload: dict[str, Any],
    ) -> None:
        session.add(
            Opportunity(
                id=new_id("opp"),
                signal_id=signal.id,
                account_id=account.id if account else None,
                provider="hubspot",
                external_id=external,
                name=name[:200],
                amount_usd=amount,
                stage="qualifiedtobuy",
                owner_name=account.ae_name if account else None,
                mode=mode,
                payload=payload,
                created_at=self.settings.clock(),
            )
        )


def build_crm(settings: Settings) -> SalesforceAdapter | HubSpotAdapter:
    if settings.crm_provider == "hubspot":
        return HubSpotAdapter(settings)
    if settings.crm_provider == "salesforce":
        return SalesforceAdapter(settings)
    return SalesforceAdapter(settings, force_mock=True)
