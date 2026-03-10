"""Tests for frontend build target compatibility."""


from pathlib import Path

VITE_CONFIG_PATH = (
    Path(__file__).resolve().parents[2] / "services" / "public-runtime" / "vite.config.ts"
)
FRONTEND_TARGET_DECLARATION = "export const FRONTEND_BUILD_TARGET = 'es2022';"
FRONTEND_TARGET_USAGE = "target: FRONTEND_BUILD_TARGET"


def test_vite_build_target_matches_expected_modern_target() -> None:
    """Ensure the build target stays pinned to the repo's current browser baseline."""
    config_text = VITE_CONFIG_PATH.read_text(encoding="utf-8")

    assert FRONTEND_TARGET_DECLARATION in config_text
    assert FRONTEND_TARGET_USAGE in config_text
