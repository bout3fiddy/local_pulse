"""Simple in-memory rate limiter for agent service endpoints."""

from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitConfig:
    limit: int
    window_seconds: int


class RateLimiter:
    def __init__(self, *, limit: int, window_seconds: int) -> None:
        self._config = RateLimitConfig(limit=limit, window_seconds=window_seconds)
        self._lock = asyncio.Lock()
        self._buckets: dict[str, deque[float]] = {}
        self._last_cleanup = 0.0

    def _cleanup_buckets(self, now: float) -> None:
        cutoff = now - self._config.window_seconds
        expired: list[str] = []
        for key, bucket in self._buckets.items():
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if not bucket:
                expired.append(key)
        for key in expired:
            self._buckets.pop(key, None)
        self._last_cleanup = now

    async def check(self, key: str) -> float | None:
        if not key or self._config.limit <= 0:
            return None
        now = time.monotonic()
        cutoff = now - self._config.window_seconds
        async with self._lock:
            if now - self._last_cleanup >= self._config.window_seconds:
                self._cleanup_buckets(now)
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self._config.limit:
                retry_after = self._config.window_seconds - (now - bucket[0])
                return max(1.0, retry_after)
            bucket.append(now)
        return None


__all__ = ["RateLimiter"]
