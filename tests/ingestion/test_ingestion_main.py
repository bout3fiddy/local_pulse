"""Tests for ingestion main module behavior."""

from __future__ import annotations

import importlib
import sys

import pytest


def test_ingestion_main_skips_dotenv_in_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoid loading .env when running under pytest."""
    import dotenv

    def _raise_if_called() -> None:
        raise RuntimeError("load_dotenv should not be called during tests")

    monkeypatch.setattr(dotenv, "load_dotenv", _raise_if_called)
    sys.modules.pop("local_pulse.ingestion.main", None)

    import local_pulse.ingestion.main  # noqa: F401

    importlib.reload(local_pulse.ingestion.main)
