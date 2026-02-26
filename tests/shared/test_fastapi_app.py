"""Tests for shared FastAPI app helpers."""

from __future__ import annotations

import pytest

from local_pulse.shared.fastapi_app import run_lifecycle_registry


@pytest.mark.asyncio
async def test_run_lifecycle_registry_runs_steps_in_order() -> None:
    calls: list[str] = []

    async def step_one(value: int) -> int:
        calls.append("step_one")
        return value + 1

    async def step_two(value: int) -> int:
        calls.append("step_two")
        return value * 2

    result = await run_lifecycle_registry(3, steps=(step_one, step_two))

    assert result == 8
    assert calls == ["step_one", "step_two"]


@pytest.mark.asyncio
async def test_run_lifecycle_registry_returns_initial_state_without_steps() -> None:
    state = {"ready": True}

    result = await run_lifecycle_registry(state, steps=())

    assert result is state
