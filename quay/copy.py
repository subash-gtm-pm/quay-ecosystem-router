"""Labels shared by the API, the Slack card, and the demand rollup."""

from __future__ import annotations

CAPABILITY_LABELS: dict[str, str] = {
    "sso": "SSO / SAML",
    "scim": "SCIM provisioning",
    "api": "API access",
    "enterprise_connector": "Enterprise connector",
    "marketplace": "Marketplace listing",
    "audit_log": "Audit log / SIEM",
    "data_residency": "Data residency",
    "product_request": "Product request",
    "integration_general": "Integration",
    "plan_upgrade": "Plan upgrade",
    "salesforce_connector": "Salesforce connector",
    "hubspot_connector": "HubSpot connector",
    "snowflake_connector": "Snowflake connector",
    "workday_connector": "Workday connector",
    "netsuite_connector": "NetSuite connector",
}

REASON_LABELS: dict[str, str] = {
    "tier_enterprise": "Enterprise plan",
    "tier_growth": "Growth plan",
    "tier_starter": "Starter plan",
    "renewal_overdue": "Renewal date has passed",
    "renewal_within_30": "Renewal inside 30 days",
    "renewal_within_60": "Renewal inside 60 days",
    "renewal_within_90": "Renewal inside 90 days",
    "rollout_blocker": "Blocks a rollout or expansion",
    "urgency_blocker": "Urgency is a blocker",
    "urgency_high": "High urgency",
    "urgency_medium": "Medium urgency",
    "seats_50": "At least 50 seats affected",
    "seats_200": "At least 200 seats affected",
    "seats_500": "At least 500 seats affected",
    "capability_sso": "Asks for SSO / SAML",
    "capability_scim": "Asks for SCIM provisioning",
    "capability_api": "Asks for API access",
    "capability_enterprise_connector": "Asks for an enterprise connector",
    "capability_marketplace": "Marketplace or listing motion",
    "capability_audit_log": "Asks for audit logs / SIEM",
    "capability_data_residency": "Asks for data residency",
    "arr_100k": "Account ARR at least $100k",
    "arr_250k": "Account ARR at least $250k",
    "arr_500k": "Account ARR at least $500k",
    "multi_team": "Multi-team or org-wide rollout",
    "shared_channel": "Arrived on a Slack Connect channel",
    "account_unmapped": "No account matched this workspace",
    "score_capped": "Score capped at 100",
}

STATUS_LABELS: dict[str, str] = {
    "routed": "Routed to owner",
    "queued": "In the channel queue",
    "logged": "Backlog only",
    "noise": "No commercial intent",
    "deduped": "Duplicate",
    "cooldown": "Cooldown",
    "claimed": "Claimed",
    "opportunity_created": "Opportunity created",
    "snoozed": "Snoozed",
    "escalated": "Escalated",
}

ALLOWED_LLM_CAPABILITIES = (
    "sso",
    "scim",
    "api",
    "enterprise_connector",
    "marketplace",
    "audit_log",
    "data_residency",
)


def capability_label(code: str) -> str:
    return CAPABILITY_LABELS.get(code, code.replace("_", " "))


def reason_label(code: str) -> str:
    return REASON_LABELS.get(code, code.replace("_", " "))
