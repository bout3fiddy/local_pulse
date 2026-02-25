"""Settings for the MCP service."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MCPSettings(BaseSettings):
    """Environment-driven settings for MCP behavior."""

    model_config = SettingsConfigDict(env_prefix="MCP_", extra="ignore")

    protocol_version: str = "2025-03-26"
    server_name: str = "local-pulse-mcp"
    server_version: str = "0.1.0"
    token_ttl_days: int = Field(default=30, ge=1)
    max_active_tokens_per_user: int = Field(default=1, ge=1)
    write_scope: str = "write"
    upload_session_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    max_search_limit: int = Field(default=25, ge=1, le=100)
    max_search_window: int = Field(default=200, ge=1, le=1000)
    max_detail_sections: int = Field(default=6, ge=1, le=12)
    max_detail_text_chars: int = Field(default=4_000, ge=500)


@lru_cache
def get_mcp_settings() -> MCPSettings:
    """Return cached MCP settings."""

    return MCPSettings()
