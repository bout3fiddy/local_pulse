"""Tests for frontend build target compatibility."""

from __future__ import annotations

from pathlib import Path

VITE_CONFIG_PATH = (
    Path(__file__).resolve().parents[2] / "services" / "public-runtime" / "vite.config.ts"
)
LEGACY_TARGET_DECLARATION = "export const LEGACY_BUILD_TARGET = 'es2018';"
LEGACY_TARGET_USAGE = "target: LEGACY_BUILD_TARGET"


def test_vite_build_target_is_legacy() -> None:
    """Ensure the build target remains pinned for in-app browser compatibility."""
    config_text = VITE_CONFIG_PATH.read_text(encoding="utf-8")

    assert LEGACY_TARGET_DECLARATION in config_text
    assert LEGACY_TARGET_USAGE in config_text
