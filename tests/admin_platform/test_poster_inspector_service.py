"""Tests for poster inspector service helpers."""

from local_pulse.admin_platform.analytics_platform.services.poster_inspector_service import (
    _build_poster_list_queries,
    _build_user_urls,
    _normalize_sort_params,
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


def test_normalize_sort_params_applies_whitelist_and_direction_defaults() -> None:
    sort_by, sort_order = _normalize_sort_params("status;DROP TABLE posters", "DESCENDING")

    assert sort_by == "created_at"
    assert sort_order == "desc"


def test_build_poster_list_queries_reuses_shared_filter_fragment() -> None:
    count_query, list_query = _build_poster_list_queries()

    assert "p.poster_id::text ILIKE $2" in count_query
    assert "p.poster_id::text ILIKE $2" in list_query
    assert "p.extracted_text ILIKE $2" in count_query
    assert "p.extracted_text ILIKE $2" in list_query


def test_build_user_urls_merges_single_and_list_inputs() -> None:
    row = {
        "user_provided_url": "https://example.com",
        "user_provided_urls": ["https://example.org", "https://example.net"],
    }

    assert _build_user_urls(row) == [
        "https://example.com",
        "https://example.org",
        "https://example.net",
    ]
