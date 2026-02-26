"""Tests for language-agnostic search intent extraction (SearchPlan)."""

from __future__ import annotations

from local_pulse.public_runtime.services.search_dictionary_service import build_search_dictionary_from_rows
from local_pulse.public_runtime.services.search_plan_service import extract_search_plan


def test_extract_search_plan_venue_takes_precedence_over_city() -> None:
    rows = [
        {"search_blob": {"venue_city": "Amsterdam"}},
        {"search_blob": {"venue_name": "BRET Amsterdam"}},
    ]
    dictionary = build_search_dictionary_from_rows(rows)

    plan = extract_search_plan("bret amsterdam", dictionary)

    assert plan.filters.venue == "BRET Amsterdam"
    assert plan.filters.city is None
    assert plan.residual_query == ""


def test_extract_search_plan_prefers_longest_phrase_match() -> None:
    rows = [
        {"search_blob": {"venue_name": "Filmhuis Cavia"}},
        {"search_blob": {"venue_name": "Cavia"}},
    ]
    dictionary = build_search_dictionary_from_rows(rows)

    plan = extract_search_plan("filmhuis cavia workshop", dictionary)

    assert plan.filters.venue == "Filmhuis Cavia"
    assert plan.residual_query.lower() == "workshop"


def test_extract_search_plan_extracts_multiple_genres_and_city() -> None:
    rows = [
        {"search_blob": {"venue_city": "Amsterdam"}},
        {"search_blob": {"genre_tags": ["Drum and Bass", "Jazz"]}},
    ]
    dictionary = build_search_dictionary_from_rows(rows)

    plan = extract_search_plan("amsterdam drum and bass jazz", dictionary)

    assert plan.filters.city == "Amsterdam"
    assert set(plan.filters.genre_tags) == {"Drum and Bass", "Jazz"}
    assert plan.residual_query == ""


def test_extract_search_plan_matches_html_entity_dictionary_values() -> None:
    rows = [
        {"search_blob": {"venue_city": "Amsterdam"}},
        {"search_blob": {"venue_name": "R&amp;B Hall"}},
    ]
    dictionary = build_search_dictionary_from_rows(rows)

    plan = extract_search_plan("amsterdam r&b hall", dictionary)

    assert plan.filters.venue == "R&amp;B Hall"
    assert plan.filters.city == "Amsterdam"
    assert plan.residual_query == ""


def test_extract_search_plan_keeps_residual_token_alignment() -> None:
    rows = [
        {"search_blob": {"venue_city": "Amsterdam"}},
        {"search_blob": {"genre_tags": ["Jazz"]}},
    ]
    dictionary = build_search_dictionary_from_rows(rows)

    plan = extract_search_plan("best amsterdam jazz tonight", dictionary)

    assert plan.filters.city == "Amsterdam"
    assert plan.filters.genre_tags == ("Jazz",)
    assert plan.residual_query == "best tonight"
    assert plan.residual_query_normalized == "best tonight"
