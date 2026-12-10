"""Deterministic intent classifier, with an optional allow-listed LLM assist."""

from __future__ import annotations

import json
import logging
import re
from typing import Protocol

import httpx

from quay.copy import ALLOWED_LLM_CAPABILITIES, capability_label
from quay.domain import Classification

log = logging.getLogger("quay.classifier")

_CAPABILITY_PATTERNS: list[tuple[str, list[str]]] = [
    ("sso", [r"\bsso\b", r"\bsaml\b", r"\bokta\b", r"\bazure ad\b", r"\bonelogin\b"]),
    ("scim", [r"\bscim\b", r"\buser provisioning\b", r"\bdeprovision", r"\bprovisioning\b"]),
    (
        "enterprise_connector",
        [
            r"\bsalesforce\b",
            r"\bhubspot\b",
            r"\bworkday\b",
            r"\bnetsuite\b",
            r"\bsnowflake\b",
            r"\bconnector\b",
        ],
    ),
    ("api", [r"\bapis?\b", r"\bwebhook\b", r"\brest api\b"]),
    ("marketplace", [r"\bmarketplace\b", r"\bapp directory\b", r"\blisting\b"]),
    ("audit_log", [r"\baudit logs?\b", r"\bsiem\b", r"\bsplunk\b", r"\bcompliance export\b"]),
    ("data_residency", [r"\bdata residency\b", r"\beu residency\b", r"\bgdpr\b", r"\bregion pinning\b"]),
]

_PRODUCT_KEYS: list[tuple[str, str]] = [
    ("snowflake_connector", r"\bsnowflake\b"),
    ("salesforce_connector", r"\bsalesforce\b"),
    ("hubspot_connector", r"\bhubspot\b"),
    ("workday_connector", r"\bworkday\b"),
    ("netsuite_connector", r"\bnetsuite\b"),
]

_INTEGRATION = [r"\bintegrat", r"\bconnect to\b", r"\bsync\b"]
_UPGRADE = [r"\bupgrade\b", r"\benterprise plan\b", r"\bexpand\b", r"\bmore seats\b", r"\bprocurement\b"]
_FEATURE = [r"\bfeature\b", r"\bcan you add\b", r"\bcould we get\b", r"\bwe need\b", r"\brequest\b"]
_SOFT = [r"\bcan you add\b", r"\bcould we get\b", r"\bfeature request\b"]
_BLOCKER = [
    r"\bblocker\b",
    r"\bblocking\b",
    r"\bblocked\b",
    r"\bcan(?:not|'t) roll ?out\b",
    r"\bholding up\b",
    r"\bwon'?t sign off\b",
    r"\bwill not sign off\b",
]
_HIGH = [r"\basap\b", r"(?<!\bnot )(?<!\bno )\burgent\b", r"\bimmediately\b", r"\bthis week\b"]
_MULTI = [
    r"\bmulti-?team\b",
    r"\borg-wide\b",
    r"\bcompany-wide\b",
    r"\ball teams\b",
    r"\bevery team\b",
    r"\bmultiple teams\b",
]
_SEATS = re.compile(r"\b(\d{1,6})\s+seats?\b", re.IGNORECASE)

LLM_PROMPT = (
    "You label B2B software requests. Reply with JSON only: "
    '{"capabilities": string[]}. '
    f"capabilities must be chosen from {list(ALLOWED_LLM_CAPABILITIES)}. "
    "Do not invent labels. If nothing fits, return an empty list."
)


class LLMEnricher(Protocol):
    def extra_capabilities(self, text: str) -> list[str]:
        """Return allow-listed capability codes. Empty on any uncertainty."""


class HTTPEnricher:
    """Optional OpenAI-compatible adapter. Failures degrade to the deterministic result."""

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def extra_capabilities(self, text: str) -> list[str]:
        if not self.base_url or not text.strip():
            return []
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0,
                    "messages": [
                        {"role": "system", "content": LLM_PROMPT},
                        {"role": "user", "content": text[:4000]},
                    ],
                },
                timeout=8.0,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            raw = parsed.get("capabilities") or []
        except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
            log.warning("llm classifier skipped: %s", exc.__class__.__name__)
            return []
        allowed = set(ALLOWED_LLM_CAPABILITIES)
        return [code for code in raw if isinstance(code, str) and code in allowed]


def build_enricher(base_url: str, api_key: str, model: str) -> LLMEnricher | None:
    if not base_url.strip():
        return None
    return HTTPEnricher(base_url, api_key, model)


def clean_slack_text(text: str) -> str:
    cleaned = re.sub(r"<@[A-Z0-9]+>", " ", text or "")
    cleaned = re.sub(r"<#[A-Z0-9]+\|([^>]+)>", r"\1", cleaned)
    cleaned = re.sub(r"<[^|>]+\|([^>]+)>", r"\1", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _hit(patterns: list[str], text: str) -> bool:
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def _unique(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def demand_keys_for(text: str, capabilities: list[str], category: str | None) -> list[str]:
    products = [key for key, pattern in _PRODUCT_KEYS if re.search(pattern, text, flags=re.IGNORECASE)]
    keys: list[str] = list(products)
    for capability in capabilities:
        if capability == "enterprise_connector" and products:
            continue
        keys.append(capability)
    if not keys:
        fallback = {
            "feature": "product_request",
            "marketplace": "marketplace",
            "upgrade": "plan_upgrade",
            "integration": "integration_general",
        }.get(category or "")
        if fallback:
            keys.append(fallback)
    return _unique(keys)


def _title_hint(text: str, capabilities: list[str], keys: list[str]) -> str | None:
    for key, _pattern in _PRODUCT_KEYS:
        if key in keys:
            return capability_label(key)
    if capabilities:
        return " + ".join(capability_label(code) for code in capabilities[:3])
    if keys:
        return capability_label(keys[0])
    return None


def classify(
    text: str,
    *,
    category: str | None = None,
    urgency: str | None = None,
    blocker: bool | None = None,
    capability_text: str | None = None,
    llm: LLMEnricher | None = None,
) -> Classification:
    """Classify a request. An LLM may add capabilities. It cannot lower urgency or drop a blocker.

    Urgency stays with the rules because a model that downgrades a rollout blocker would hide
    the expansion signal the router exists to catch. Unknown model labels are ignored.
    """
    cleaned = clean_slack_text(text)
    haystack = f"{cleaned} {capability_text or ''}".strip()
    folded = haystack.lower()

    capabilities = [code for code, patterns in _CAPABILITY_PATTERNS if _hit(patterns, folded)]
    intents: list[str] = []
    if _hit(_INTEGRATION, folded) or capabilities:
        intents.append("integration")
    if _hit(_UPGRADE, folded):
        intents.append("upgrade")
    if _hit(_FEATURE, folded):
        intents.append("feature")
    if _hit(_BLOCKER, folded):
        intents.append("blocker")
    if _hit(_CAPABILITY_PATTERNS[4][1], folded):
        if "marketplace" not in intents:
            intents.append("marketplace")

    inferred_category: str | None
    if (
        "marketplace" in capabilities
        and "enterprise_connector" not in capabilities
        and "sso" not in capabilities
    ):
        inferred_category = "marketplace"
    elif capabilities or "integration" in intents:
        inferred_category = "integration"
    elif "upgrade" in intents and "feature" not in intents:
        inferred_category = "upgrade"
    elif "feature" in intents or "upgrade" in intents:
        inferred_category = "feature" if "feature" in intents and not capabilities else "upgrade"
    else:
        inferred_category = None

    blocker_language = "blocker" in intents
    soft = _hit(_SOFT, folded)
    hard_need = bool(re.search(r"\b(we need|needs)\b", folded))
    if blocker_language:
        inferred_urgency = "blocker"
    elif _hit(_HIGH, folded):
        inferred_urgency = "high"
    elif soft and not hard_need:
        inferred_urgency = "low"
    elif capabilities or intents:
        inferred_urgency = "medium"
    else:
        inferred_urgency = "low"

    seats = [int(match) for match in _SEATS.findall(haystack)]
    result = Classification(
        category=inferred_category,
        capabilities=capabilities,
        urgency=inferred_urgency,
        blocker=blocker_language,
        multi_team=_hit(_MULTI, folded),
        intent_labels=intents,
        seats_mentioned=max(seats) if seats else None,
        method="deterministic",
        is_noise=inferred_category is None,
    )

    if category:
        result.category = category
        result.is_noise = False
    if urgency:
        result.urgency = urgency
    if blocker is True:
        result.blocker = True
        if urgency is None and result.urgency in {"low", "medium"}:
            result.urgency = "blocker"
    elif blocker is False:
        result.blocker = False

    if llm is not None and haystack:
        allowed = set(ALLOWED_LLM_CAPABILITIES)
        extra = [
            code
            for code in llm.extra_capabilities(haystack)
            if code in allowed and code not in result.capabilities
        ]
        if extra:
            result.capabilities.extend(extra)
            result.method = "deterministic+llm"
            if result.category is None:
                result.category = "integration"
                result.is_noise = False

    result.demand_keys = demand_keys_for(haystack, result.capabilities, result.category)
    result.title_hint = _title_hint(haystack, result.capabilities, result.demand_keys)
    if result.category is None:
        result.is_noise = True
        result.demand_keys = []
    return result
