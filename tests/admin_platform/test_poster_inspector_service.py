"""Tests for poster inspector service helpers."""

from apps.admin_platform.analytics_platform.services.poster_inspector_service import (
    _select_value_with_source,
)


def test_select_value_with_source_prefers_non_empty_preferred_value() -> None:
    value, source = _select_value_with_source(
        "vision-model",
        "poster-model",
        preferred_source="vision_analysis",
        fallback_source="posters",
    )

    assert value == "vision-model"
    assert source == "vision_analysis"


def test_select_value_with_source_uses_fallback_when_preferred_is_empty_string() -> None:
    value, source = _select_value_with_source(
        "",
        "poster-model",
        preferred_source="vision_analysis",
        fallback_source="posters",
    )

    assert value == "poster-model"
    assert source == "posters"


def test_select_value_with_source_uses_none_for_blank_values() -> None:
    value, source = _select_value_with_source(
        "   ",
        None,
        preferred_source="vision_analysis",
        fallback_source="posters",
    )

    assert value is None
    assert source == "none"
