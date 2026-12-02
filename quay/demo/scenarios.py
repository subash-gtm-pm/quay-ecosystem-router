"""Hand-authored Slack Connect and internal requests. All of them are fictional."""

from __future__ import annotations

SCENARIOS: list[dict[str, object]] = [
    {
        "external_event_id": "demo_hist_halcyon_gdpr",
        "source": "message",
        "team_id": "T_HALCYON",
        "channel_id": "C_HALCYON_LEGAL",
        "user_id": "U_HALCYON",
        "hours_ago": 30,
        "text": (
            "We need EU data residency before legal will approve the broader rollout. GDPR review is open."
        ),
    },
    {
        "external_event_id": "demo_hist_copperline_sso",
        "source": "app_mention",
        "team_id": "T_COPPER",
        "channel_id": "C_COPPER_OPS",
        "user_id": "U_COPPER",
        "minutes_ago": 45,
        "text": ("<@UQUAY> Okta SSO is blocking the rollout to the operations org. About 150 seats."),
    },
    {
        "external_event_id": "demo_evt_northline_sso",
        "source": "app_mention",
        "team_id": "T_NORTH",
        "channel_id": "C_NORTH_PRODUCT",
        "user_id": "U_NORTH",
        "text": (
            "<@UQUAY> We need Okta SSO before we can roll this out to 240 seats across "
            "multiple teams. It's a blocker for the renewal expansion."
        ),
    },
    {
        "external_event_id": "demo_evt_northline_sso_dup",
        "source": "message",
        "team_id": "T_NORTH",
        "channel_id": "C_NORTH_PRODUCT",
        "user_id": "U_NORTH",
        "text": ("Following up on Okta SSO. Still a blocker for 240 seats across multiple teams."),
    },
    {
        "external_event_id": "demo_evt_lumenfield_sfdc",
        "source": "message",
        "team_id": "T_LUMEN",
        "channel_id": "C_LUMEN_CONNECT",
        "user_id": "U_LUMEN",
        "shared_channel": True,
        "text": (
            "The Salesforce connector is a blocker for rolling this out org-wide. "
            "Security will not sign off until it is in place."
        ),
    },
    {
        "external_event_id": "demo_modal_marlow_scim",
        "source": "modal",
        "team_id": "T_MARLOW",
        "channel_id": "C_MARLOW_IT",
        "user_id": "U_MARLOW",
        "category": "integration",
        "urgency": "blocker",
        "blocker": True,
        "seats_affected": 190,
        "capability_text": "SCIM provisioning",
        "text": "SCIM provisioning is required before IT will expand the rollout past the pilot yard.",
    },
    {
        "external_event_id": "demo_evt_westferry_snowflake",
        "source": "message",
        "team_id": "T_WEST",
        "channel_id": "C_WEST_RESEARCH",
        "user_id": "U_WEST",
        "text": (
            "Procurement asked for the Snowflake connector before we expand the research desk. "
            "About 120 seats."
        ),
    },
    {
        "external_event_id": "demo_evt_copperline_hubspot",
        "source": "app_mention",
        "team_id": "T_COPPER",
        "channel_id": "C_COPPER_MOPS",
        "user_id": "U_COPPER",
        "text": (
            "<@UQUAY> HubSpot sync is becoming urgent. Marketing ops is stuck ahead of the "
            "renewal conversation."
        ),
    },
    {
        "external_event_id": "demo_evt_vesper_siem",
        "source": "message",
        "team_id": "T_VESPER",
        "channel_id": "C_VESPER_SEC",
        "user_id": "U_VESPER",
        "text": (
            "We need the audit log exported to our SIEM. This is blocking the security review for 220 seats."
        ),
    },
    {
        "external_event_id": "demo_evt_kiln_sso",
        "source": "app_mention",
        "team_id": "T_KILN",
        "channel_id": "C_KILN_ADMIN",
        "user_id": "U_KILN",
        "text": (
            "<@UQUAY> Okta SSO is blocking our security questionnaire and we are inside the "
            "renewal window. 35 seats."
        ),
    },
    {
        "external_event_id": "demo_modal_bramble_market",
        "source": "modal",
        "channel_id": "C_INTERNAL_SE",
        "user_name": "Solutions desk",
        "domain_hint": "bramble.example",
        "category": "marketplace",
        "urgency": "high",
        "blocker": True,
        "seats_affected": 40,
        "capability_text": "Slack marketplace listing",
        "text": "Their partner launch is waiting on a Slack marketplace listing.",
    },
    {
        "external_event_id": "demo_evt_halcyon_gdpr_again",
        "source": "message",
        "team_id": "T_HALCYON",
        "channel_id": "C_HALCYON_CONNECT",
        "user_id": "U_HALCYON",
        "shared_channel": True,
        "text": (
            "Following up from the shared channel: GDPR data residency is now a blocker for the EU clinics."
        ),
    },
    {
        "external_event_id": "demo_evt_redcedar_api",
        "source": "message",
        "team_id": "T_REDCEDAR",
        "channel_id": "C_REDCEDAR_IT",
        "user_id": "U_REDCEDAR",
        "text": "We would like API access for our security tooling sometime this year.",
    },
    {
        "external_event_id": "demo_evt_orchard_darkmode",
        "source": "message",
        "team_id": "T_ORCHARD",
        "channel_id": "C_ORCHARD_ADMIN",
        "user_id": "U_ORCHARD",
        "text": "Can you add dark mode to the admin console? Not urgent.",
    },
    {
        "external_event_id": "demo_evt_kindling_csv",
        "source": "message",
        "team_id": "T_KINDLING",
        "channel_id": "C_KINDLING_FEEDBACK",
        "user_id": "U_KINDLING",
        "text": "Could we get a csv export of usage?",
    },
    {
        "external_event_id": "demo_evt_tinwhistle_love",
        "source": "message",
        "team_id": "T_TIN",
        "channel_id": "C_TIN_GENERAL",
        "user_id": "U_TIN",
        "text": "Love the product, the team is really happy with it.",
    },
    {
        "external_event_id": "demo_modal_paperlane_saml",
        "source": "modal",
        "user_name": "Solutions desk",
        "domain_hint": "paperlane.example",
        "category": "upgrade",
        "urgency": "high",
        "blocker": True,
        "seats_affected": 45,
        "capability_text": "SAML SSO",
        "text": "Procurement will not expand the seat count until SAML SSO is on the order form.",
    },
    {
        "external_event_id": "demo_evt_sable_webhook",
        "source": "message",
        "team_id": "T_SABLE",
        "channel_id": "C_SABLE_BILLING",
        "user_id": "U_SABLE",
        "text": "We need webhook API access for our billing sync.",
    },
    {
        "external_event_id": "demo_evt_oakmont_workday",
        "source": "message",
        "team_id": "T_OAK",
        "channel_id": "C_OAK_CLINICAL",
        "user_id": "U_OAK",
        "text": (
            "The Workday connector is a blocker for rolling out to clinical ops. 400 seats are waiting."
        ),
    },
    {
        "external_event_id": "demo_evt_plover_report",
        "source": "message",
        "team_id": "T_PLOVER",
        "channel_id": "C_PLOVER_ADMIN",
        "user_id": "U_PLOVER",
        "text": "Feature request: a weekly seats report for HR admins.",
    },
    {
        "external_event_id": "demo_evt_glass_slack",
        "source": "message",
        "team_id": "T_GLASS",
        "channel_id": "C_GLASS_PLANT",
        "user_id": "U_GLASS",
        "text": "Do you have a Slack integration we could turn on for our plant channel?",
    },
    {
        "external_event_id": "demo_evt_northline_api",
        "source": "app_mention",
        "team_id": "T_NORTH",
        "channel_id": "C_NORTH_DATA",
        "user_id": "U_NORTH",
        "text": "The data team also needs public API access, about 80 seats, before the renewal.",
    },
    {
        "external_event_id": "demo_evt_northline_sso",
        "source": "app_mention",
        "team_id": "T_NORTH",
        "channel_id": "C_NORTH_PRODUCT",
        "user_id": "U_NORTH",
        "replay": True,
        "text": (
            "<@UQUAY> We need Okta SSO before we can roll this out to 240 seats across "
            "multiple teams. It's a blocker for the renewal expansion."
        ),
    },
]

# Operator follow-through on the seeded queue. Idempotent if the demo is applied twice.
FOLLOW_UPS: list[dict[str, object]] = [
    {"external_event_id": "demo_evt_northline_sso", "action": "opportunity", "actor": "Priya Shah"},
    {"external_event_id": "demo_evt_lumenfield_sfdc", "action": "opportunity", "actor": "Priya Shah"},
    {"external_event_id": "demo_evt_oakmont_workday", "action": "opportunity", "actor": "Jonah Adler"},
    {"external_event_id": "demo_evt_westferry_snowflake", "action": "claim", "actor": "Priya Shah"},
    {"external_event_id": "demo_evt_vesper_siem", "action": "snooze", "actor": "Maya Chen", "hours": 24},
]
