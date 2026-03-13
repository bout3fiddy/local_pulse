"""Settings for Local Pulse CLI token issuance and validation."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class CliTokenSettings(BaseSettings):
    """Environment-driven settings for CLI token behavior."""

    model_config = SettingsConfigDict(env_prefix="LP_CLI_", extra="ignore")

    token_ttl_days: int = Field(default=30, ge=1)
    max_active_tokens_per_user: int = Field(default=1, ge=1)
    write_scope: str = "write"


@lru_cache
def get_cli_token_settings() -> CliTokenSettings:
    """Return cached CLI token settings."""

    return CliTokenSettings()
