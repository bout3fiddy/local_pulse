"""Tests for DB-derived search dictionary building."""

from __future__ import annotations

from apps.frontend.services.search_dictionary_service import build_search_dictionary_from_rows


def test_build_search_dictionary_dedupes_by_normalized_term() -> None:
    rows = [
        {"search_blob": {"venue_city": "Amsterdam"}},
        {"search_blob": {"venue_city": " Amsterdam "}},
        {"search_blob": {"venue_city": "AMSTERDAM"}},
    ]

    dictionary = build_search_dictionary_from_rows(rows)

    canonical_cities = {phrase.canonical for phrase in dictionary.cities}
    assert "Amsterdam" in canonical_cities
    assert "AMSTERDAM" not in canonical_cities


def test_build_search_dictionary_normalizes_html_entities_for_matching() -> None:
    rows = [
        {"search_blob": {"venue_name": "R&amp;B Hall"}},
    ]

    dictionary = build_search_dictionary_from_rows(rows)

    # Normalized key should treat "&amp;" as "&" so queries like "r&b" can match.
    assert any(phrase.tokens == ("r", "b", "hall") for phrase in dictionary.venues)
    assert any(phrase.canonical == "R&amp;B Hall" for phrase in dictionary.venues)


def test_build_search_dictionary_collects_genre_tags() -> None:
    rows = [
        {"search_blob": {"genre_tags": ["Drum and Bass", "Techno"]}},
        {"search_blob": {"genre_tags": ["Techno"]}},
    ]

    dictionary = build_search_dictionary_from_rows(rows)

    canonical_genres = {phrase.canonical for phrase in dictionary.genres}
    assert "Techno" in canonical_genres
    assert "Drum and Bass" in canonical_genres
