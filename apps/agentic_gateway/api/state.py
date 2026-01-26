"""Application state for agentic gateway API."""

from __future__ import annotations

from apps.agentic_gateway.api.rate_limiter import RateLimiter
from apps.agentic_gateway.api.run_registry import RunRegistry
from apps.agentic_gateway.settings import get_agentic_settings

_run_registry = RunRegistry()
_settings = get_agentic_settings()
_ingest_rate_limiter = RateLimiter(
    limit=_settings.ingest_rate_limit_per_minute,
    window_seconds=60,
)
_status_rate_limiter = RateLimiter(
    limit=_settings.status_rate_limit_per_minute,
    window_seconds=60,
)


def get_run_registry() -> RunRegistry:
    return _run_registry


def get_ingest_rate_limiter() -> RateLimiter:
    return _ingest_rate_limiter


def get_status_rate_limiter() -> RateLimiter:
    return _status_rate_limiter


__all__ = ["get_ingest_rate_limiter", "get_run_registry", "get_status_rate_limiter"]
