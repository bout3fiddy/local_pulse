"""Application state for agentic gateway API."""

from __future__ import annotations

from apps.agentic_gateway.api.run_registry import RunRegistry

_run_registry = RunRegistry()


def get_run_registry() -> RunRegistry:
    return _run_registry


__all__ = ["get_run_registry"]
