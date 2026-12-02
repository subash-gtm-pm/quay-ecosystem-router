"""Runtime settings. Environment variables override the defaults."""

from __future__ import annotations

from datetime import UTC, date, datetime
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration loaded from the process environment and an optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./var/quay.db"
    slack_signing_secret: str = "demo-signing-secret"
    slack_client_id: str = ""
    slack_client_secret: str = ""
    slack_bot_token: str = ""
    slack_expansion_channel: str = "#expansion-signals"
    slack_slash_command: str = "/request-feature"
    public_base_url: str = "http://127.0.0.1:8741"
    crm_provider: str = "mock"
    salesforce_instance_url: str = ""
    salesforce_access_token: str = ""
    hubspot_access_token: str = ""
    backlog_provider: str = "mock"
    linear_webhook_url: str = ""
    jira_base_url: str = ""
    jira_email: str = ""
    jira_api_token: str = ""
    jira_project_key: str = "PROD"
    quay_as_of: str = ""
    quay_rules_path: str = ""
    quay_llm_base_url: str = ""
    quay_llm_api_key: str = ""
    quay_llm_model: str = "gpt-4o-mini"
    quay_env: str = "development"
    quay_synthetic_only: bool = True
    signature_skew_seconds: int = 300

    @property
    def slack_mode(self) -> str:
        return "live" if self.slack_bot_token else "offline"

    @property
    def crm_mode(self) -> str:
        if self.crm_provider == "salesforce":
            if self.salesforce_instance_url and self.salesforce_access_token:
                return "salesforce-live"
            return "salesforce-offline"
        if self.crm_provider == "hubspot":
            if self.hubspot_access_token:
                return "hubspot-live"
            return "hubspot-offline"
        return "mock"

    @property
    def backlog_mode(self) -> str:
        if self.backlog_provider == "linear":
            return "linear-live" if self.linear_webhook_url else "linear-offline"
        if self.backlog_provider == "jira":
            live = bool(self.jira_base_url and self.jira_api_token and self.jira_email)
            return "jira-live" if live else "jira-offline"
        return "mock"

    def as_of_date(self) -> date:
        raw = self.quay_as_of.strip()
        if not raw:
            return date.today()
        return date.fromisoformat(raw)

    def clock(self) -> datetime:
        """Business clock. A pinned QUAY_AS_OF keeps the demo renewal math stable."""
        raw = self.quay_as_of.strip()
        if raw:
            return datetime.fromisoformat(f"{raw}T15:00:00")
        return datetime.now(UTC).replace(tzinfo=None)


@lru_cache
def get_settings() -> Settings:
    return Settings()
