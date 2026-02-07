"""Agent settings (minimal env + code defaults)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ExaSearchType = Literal["auto", "fast"]
ExaLivecrawlMode = Literal["never", "fallback", "preferred", "always"]
PiThinkingLevel = Literal["off", "minimal", "low", "medium", "high", "xhigh"]
DEFAULT_RUN_REGISTRY_RETENTION_SECONDS = 24 * 60 * 60
DEFAULT_PI_MODEL = "gpt-5.3-codex"


class AgenticGatewaySettings(BaseSettings):
    """Settings for the agent service."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore", populate_by_name=True)

    exa_api_key: str | None = Field(default=None, validation_alias="EXA_API_KEY")
    exa_base_url: str = "https://api.exa.ai"
    exa_search_type: ExaSearchType = "auto"
    exa_num_results: int = 8
    exa_user_location: str | None = None
    exa_highlight_sentences: int = 3
    exa_highlights_per_url: int = 3
    exa_livecrawl: ExaLivecrawlMode = "always"
    exa_livecrawl_timeout_ms: int = 12000
    exa_timeout_seconds: float = 15.0
    exa_context_max_chars: int = 10000
    exa_text_max_chars: int = 8000
    exa_contents_subpages: int = 5
    exa_contents_subpage_target: list[str] = Field(
        default_factory=lambda: ["tickets", "event", "about", "program", "agenda"]
    )
    exa_contents_include_summary: bool = False
    exa_cost_per_search_unit: float = 1.0
    exa_cost_per_contents_unit: float = 1.0
    openrouter_local_agent_key: str | None = Field(
        default=None, validation_alias="OPENROUTER_LOCAL_AGENT_KEY"
    )
    codex_auth_path: str | None = Field(default="~/.codex", validation_alias="CODEX_AUTH_PATH")
    pi_provider: str = Field(default="openai-codex", validation_alias="PI_PROVIDER")
    pi_model: str = Field(default=DEFAULT_PI_MODEL, validation_alias="PI_MODEL")
    pi_thinking_level: PiThinkingLevel = Field(default="off", validation_alias="PI_THINKING_LEVEL")
    pi_agent_timeout_seconds: float = Field(
        default=300.0, validation_alias="PI_AGENT_TIMEOUT_SECONDS"
    )
    pi_agent_bin: str = Field(default="node", validation_alias="PI_AGENT_BIN")
    pi_agent_script: str = Field(
        default="apps/agent/runtime/dist/runner.js", validation_alias="PI_AGENT_SCRIPT"
    )
    ingest_rate_limit_per_minute: int = 12
    status_rate_limit_per_minute: int = 120
    run_registry_retention_seconds: int = Field(
        default=DEFAULT_RUN_REGISTRY_RETENTION_SECONDS,
        validation_alias="RUN_REGISTRY_RETENTION_SECONDS",
        ge=0,
        description="Retention window for in-memory terminal run records before purging.",
    )


@lru_cache
def get_agentic_settings() -> AgenticGatewaySettings:
    """Return cached agent settings."""

    return AgenticGatewaySettings()


__all__ = [
    "AgenticGatewaySettings",
    "ExaSearchType",
    "ExaLivecrawlMode",
    "PiThinkingLevel",
    "get_agentic_settings",
]
