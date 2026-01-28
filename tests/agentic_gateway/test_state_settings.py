from __future__ import annotations

import importlib


def test_rate_limiter_reads_env_after_import(monkeypatch) -> None:
    state = importlib.import_module("apps.agentic_gateway.api.state")

    monkeypatch.setenv("INGEST_RATE_LIMIT_PER_MINUTE", "7")

    limiter = state.get_ingest_rate_limiter()

    assert limiter._config.limit == 7
