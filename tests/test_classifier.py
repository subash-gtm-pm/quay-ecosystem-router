"""Classifier behavior: noise, features, blockers, and the LLM allow-list."""

from __future__ import annotations

from quay.classifier.engine import classify


class _ListLLM:
    def __init__(self, codes: list[str]) -> None:
        self.codes = codes

    def extra_capabilities(self, text: str) -> list[str]:
        return list(self.codes)


def test_polite_praise_is_noise() -> None:
    result = classify("Love the product, the team is really happy with it.")
    assert result.is_noise is True
    assert result.category is None


def test_dark_mode_is_a_low_urgency_feature() -> None:
    result = classify("Can you add dark mode to the admin console? Not urgent.")
    assert result.category == "feature"
    assert result.urgency == "low"
    assert result.is_noise is False
    assert "product_request" in result.demand_keys


def test_okta_sso_blocker_extracts_seats_and_scope() -> None:
    result = classify(
        "We need Okta SSO before we can roll this out to 240 seats across multiple teams. It's a blocker."
    )
    assert result.category == "integration"
    assert "sso" in result.capabilities
    assert result.blocker is True
    assert result.urgency == "blocker"
    assert result.multi_team is True
    assert result.seats_mentioned == 240


def test_salesforce_demand_key_is_the_product() -> None:
    result = classify("The Salesforce connector is a blocker for the rollout.")
    assert "salesforce_connector" in result.demand_keys
    assert "enterprise_connector" not in result.demand_keys
    assert "enterprise_connector" in result.capabilities


def test_explicit_modal_fields_win() -> None:
    result = classify(
        "A short note",
        category="upgrade",
        urgency="high",
        blocker=True,
        capability_text="SAML SSO",
    )
    assert result.category == "upgrade"
    assert result.urgency == "high"
    assert result.blocker is True
    assert "sso" in result.capabilities


def test_llm_can_add_an_allow_listed_capability_only() -> None:
    result = classify(
        "We need a way to sync joiner and leaver accounts.", llm=_ListLLM(["scim", "drop_database"])
    )
    assert "scim" in result.capabilities
    assert "drop_database" not in result.capabilities
    assert result.method == "deterministic+llm"
    assert result.urgency != "low"
