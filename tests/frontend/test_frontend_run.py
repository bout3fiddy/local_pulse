"""Tests for frontend run script."""

from __future__ import annotations

import runpy
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

RUN_PORT = 8080
RUN_HOST = "0.0.0.0"


def test_run_invokes_uvicorn(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_uvicorn = SimpleNamespace(run=MagicMock())
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)

    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "resolve_host", lambda _host: RUN_HOST)
    monkeypatch.setattr(settings, "resolve_port", lambda _port: RUN_PORT)

    runpy.run_module("local_pulse.public_runtime.run", run_name="__main__")

    fake_uvicorn.run.assert_called_once_with(
        "local_pulse.public_runtime.main:app",
        host=RUN_HOST,
        port=RUN_PORT,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
