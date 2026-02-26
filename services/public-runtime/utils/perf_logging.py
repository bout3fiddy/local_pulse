"""Lightweight timing helpers for API instrumentation."""

from __future__ import annotations

import logging
import time
from typing import Final

from local_pulse.public_runtime.api.route_constants import PERF_LOG_ALWAYS_MS, PERF_LOG_SLOW_MS

MILLISECONDS_PER_SECOND: Final = 1000.0


def start_timer() -> float:
    """Return a monotonic start time for timing measurements."""
    return time.perf_counter()


def elapsed_ms(start: float, end: float | None = None) -> float:
    """Return elapsed time in milliseconds since start."""
    end_time = time.perf_counter() if end is None else end
    return (end_time - start) * MILLISECONDS_PER_SECOND


def log_timing(
    *,
    logger: logging.Logger,
    label: str,
    start: float,
    threshold_ms: float = PERF_LOG_SLOW_MS,
) -> float:
    """Log timing if duration exceeds threshold and return elapsed ms."""
    duration_ms = elapsed_ms(start)
    if duration_ms >= threshold_ms:
        logger.info("⏱️ %s %.1fms", label, duration_ms)
    return duration_ms


def log_timing_always(*, logger: logging.Logger, label: str, start: float) -> float:
    """Log timing regardless of threshold and return elapsed ms."""
    return log_timing(logger=logger, label=label, start=start, threshold_ms=PERF_LOG_ALWAYS_MS)
