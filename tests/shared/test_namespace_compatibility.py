"""Compatibility tests for MAK-236 namespace migration shims."""

from __future__ import annotations

import importlib
from pathlib import Path


def test_local_pulse_imports_resolve_legacy_apps_modules() -> None:
    local_module = importlib.import_module("local_pulse.shared.constants")
    legacy_module = importlib.import_module("apps.shared.constants")

    assert local_module.__file__ == legacy_module.__file__
    assert local_module.UNKNOWN_REGION == legacy_module.UNKNOWN_REGION


def test_local_pulse_namespace_includes_apps_path() -> None:
    import local_pulse

    expected_apps_path = str(Path(__file__).resolve().parents[2] / "apps")
    assert expected_apps_path in list(local_pulse.__path__)


def test_apps_namespace_includes_src_local_pulse_path() -> None:
    import apps

    expected_src_path = str(Path(__file__).resolve().parents[2] / "src" / "local_pulse")
    assert expected_src_path in list(apps.__path__)
