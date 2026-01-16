"""
Lightweight in-process metrics for enrichment pipeline diagnostics.

Purpose:
    Track high-signal counters without external dependencies.
    Metrics are intended for logs/health endpoints, not long-term storage.
"""

from __future__ import annotations

import logging
from threading import Lock
from typing import Final

logger = logging.getLogger(__name__)

METRIC_KEYS: Final[set[str]] = {
    "invalid_json",
    "compile_failures",
    "duplicate_pubsub",
    "duplicate_spotify_embed",
}

_metrics: dict[str, int] = dict.fromkeys(METRIC_KEYS, 0)
_lock = Lock()


def increment_metric(name: str, value: int = 1) -> None:
    """Increment a metric counter if it is recognized."""
    if name not in METRIC_KEYS:
        logger.warning("Unknown metric key: %s", name)
        return
    if value <= 0:
        return
    with _lock:
        _metrics[name] = _metrics.get(name, 0) + value


def get_metrics_snapshot() -> dict[str, int]:
    """Return a copy of current metrics."""
    with _lock:
        return dict(_metrics)
