"""Namespace tests for post-MAK-236 hard cutover."""

from __future__ import annotations

import importlib
from pathlib import Path
import pytest


def test_local_pulse_imports_resolve_canonical_modules() -> None:
    module = importlib.import_module("local_pulse.shared.constants")

    assert module.UNKNOWN_REGION


def test_local_pulse_namespace_does_not_include_apps_path() -> None:
    import local_pulse

    apps_path = str(Path(__file__).resolve().parents[2] / "apps")
    assert apps_path not in list(local_pulse.__path__)


def test_apps_namespace_no_longer_provides_shared_modules() -> None:
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("apps")
