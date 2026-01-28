"""Application state for agentic gateway API."""

from __future__ import annotations

from apps.agentic_gateway.api.rate_limiter import RateLimiter
from apps.agentic_gateway.api.run_registry import RunRegistry
from apps.agentic_gateway.settings import AgenticGatewaySettings, get_agentic_settings

_run_registry = RunRegistry()
_settings: AgenticGatewaySettings | None = None
_ingest_rate_limiter: RateLimiter | None = None
_status_rate_limiter: RateLimiter | None = None


def _resolve_settings() -> AgenticGatewaySettings:
    global _settings
    if _settings is None:
        _settings = get_agentic_settings()
    return _settings


def get_run_registry() -> RunRegistry:
    return _run_registry


def get_ingest_rate_limiter() -> RateLimiter:
    global _ingest_rate_limiter
    if _ingest_rate_limiter is None:
        settings = _resolve_settings()
        _ingest_rate_limiter = RateLimiter(
            limit=settings.ingest_rate_limit_per_minute,
            window_seconds=60,
        )
    return _ingest_rate_limiter


def get_status_rate_limiter() -> RateLimiter:
    global _status_rate_limiter
    if _status_rate_limiter is None:
        settings = _resolve_settings()
        _status_rate_limiter = RateLimiter(
            limit=settings.status_rate_limit_per_minute,
            window_seconds=60,
        )
    return _status_rate_limiter


def _reset_state_for_tests() -> None:
    global _settings, _ingest_rate_limiter, _status_rate_limiter
    _settings = None
    _ingest_rate_limiter = None
    _status_rate_limiter = None


__all__ = [
    "get_ingest_rate_limiter",
    "get_run_registry",
    "get_status_rate_limiter",
]
