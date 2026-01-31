"""Application state for agent API."""

from __future__ import annotations

import asyncio

from asyncpg import Pool

from apps.agent.api.rate_limiter import RateLimiter
from apps.agent.api.run_registry import RunRegistry
from apps.agent.settings import AgenticGatewaySettings, get_agentic_settings
from apps.shared.database import DatabasePool

_run_registry = RunRegistry()
_settings: AgenticGatewaySettings | None = None
_ingest_rate_limiter: RateLimiter | None = None
_status_rate_limiter: RateLimiter | None = None
_db_pool: DatabasePool | None = None
_db_lock = asyncio.Lock()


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


async def get_db_pool() -> Pool:
    global _db_pool
    if _db_pool is None:
        async with _db_lock:
            if _db_pool is None:
                pool = DatabasePool(application_name="local_pulse_agent")
                await pool.initialize()
                _db_pool = pool
    return _db_pool.pool


async def close_db_pool() -> None:
    global _db_pool
    if _db_pool is None:
        return
    await _db_pool.close()
    _db_pool = None


def _reset_state_for_tests() -> None:
    global _settings, _ingest_rate_limiter, _status_rate_limiter, _db_pool
    _settings = None
    _ingest_rate_limiter = None
    _status_rate_limiter = None
    _db_pool = None


__all__ = [
    "close_db_pool",
    "get_db_pool",
    "get_ingest_rate_limiter",
    "get_run_registry",
    "get_status_rate_limiter",
]
