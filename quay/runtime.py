"""Wire settings, rules, Slack, and the intake service together."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from quay.classifier.engine import LLMEnricher, build_enricher
from quay.config import Settings, get_settings
from quay.scoring.engine import Rules, load_rules
from quay.services.actions import ActionService
from quay.services.intake import IntakeService
from quay.slack.client import SlackClient


@dataclass
class Services:
    settings: Settings
    rules: Rules
    slack: SlackClient
    intake: IntakeService
    actions: ActionService


def build_services(settings: Settings | None = None) -> Services:
    settings = settings or get_settings()
    rules_path = Path(settings.quay_rules_path) if settings.quay_rules_path else None
    rules = load_rules(rules_path)
    slack = SlackClient(settings)
    enricher: LLMEnricher | None = build_enricher(
        settings.quay_llm_base_url,
        settings.quay_llm_api_key,
        settings.quay_llm_model,
    )
    return Services(
        settings=settings,
        rules=rules,
        slack=slack,
        intake=IntakeService(settings, rules, slack, enricher),
        actions=ActionService(settings, rules, slack),
    )
