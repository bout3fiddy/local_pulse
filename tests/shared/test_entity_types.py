"""Tests for entity types normalization using TYPE_KEYWORD_MAPPINGS."""

import pytest

from apps.shared.entity_types import (
    UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL,
    UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS,
    EntityType,
    TYPE_KEYWORD_MAPPINGS,
    _UNKNOWN_ENTITY_TYPE_COUNTS,
    normalize_entity_type,
)


class TestTypeKeywordMappings:
    """Tests for the TYPE_KEYWORD_MAPPINGS data structure."""

    def test_all_entity_types_except_unknown_have_mappings(self):
        mapped_types = set(TYPE_KEYWORD_MAPPINGS.keys())
        expected_types = {EntityType.VENUE, EntityType.MUSICAL_PERFORMER,
                         EntityType.VISUAL_ARTIST, EntityType.ORGANIZATION, EntityType.EVENT}
        assert mapped_types == expected_types

    def test_all_keywords_are_lowercase(self):
        for entity_type, keywords in TYPE_KEYWORD_MAPPINGS.items():
            for keyword in keywords:
                assert keyword == keyword.lower(), f"Keyword '{keyword}' for {entity_type} should be lowercase"

    def test_no_duplicate_keywords_across_types(self):
        all_keywords = []
        for keywords in TYPE_KEYWORD_MAPPINGS.values():
            all_keywords.extend(keywords)

        duplicates = [k for k in all_keywords if all_keywords.count(k) > 1]
        assert not duplicates, f"Duplicate keywords found: {set(duplicates)}"


class TestEntityTypeNormalize:
    """Tests for EntityType.normalize() method."""

    @pytest.mark.parametrize("raw_type,expected", [
        ("venue", EntityType.VENUE),
        ("Venue", EntityType.VENUE),
        ("VENUE", EntityType.VENUE),
        ("venue/location", EntityType.VENUE),
        ("Location", EntityType.VENUE),
        ("club", EntityType.VENUE),
        ("bar", EntityType.VENUE),
        ("museum", EntityType.VENUE),
        ("gallery", EntityType.VENUE),
        ("theater", EntityType.VENUE),
        ("theatre", EntityType.VENUE),
        ("brewpub", EntityType.VENUE),
        ("pub", EntityType.VENUE),
        ("cafe", EntityType.VENUE),
    ])
    def test_venue_variations(self, raw_type: str, expected: EntityType):
        assert EntityType.normalize(raw_type) == expected

    @pytest.mark.parametrize("raw_type,expected", [
        ("band", EntityType.MUSICAL_PERFORMER),
        ("Band", EntityType.MUSICAL_PERFORMER),
        ("dj", EntityType.MUSICAL_PERFORMER),
        ("DJ", EntityType.MUSICAL_PERFORMER),
        ("musician", EntityType.MUSICAL_PERFORMER),
        ("Musician/Band", EntityType.MUSICAL_PERFORMER),
        ("musical performer", EntityType.MUSICAL_PERFORMER),
        ("ensemble", EntityType.MUSICAL_PERFORMER),
        ("rapper", EntityType.MUSICAL_PERFORMER),
        ("singer", EntityType.MUSICAL_PERFORMER),
        ("vocalist", EntityType.MUSICAL_PERFORMER),
        ("mc", EntityType.MUSICAL_PERFORMER),
    ])
    def test_musical_performer_variations(self, raw_type: str, expected: EntityType):
        assert EntityType.normalize(raw_type) == expected

    @pytest.mark.parametrize("raw_type,expected", [
        ("performer", EntityType.VISUAL_ARTIST),
        ("artist", EntityType.VISUAL_ARTIST),
        ("illustrator", EntityType.VISUAL_ARTIST),
        ("designer", EntityType.VISUAL_ARTIST),
        ("photographer", EntityType.VISUAL_ARTIST),
        ("visual artist", EntityType.VISUAL_ARTIST),
        ("creator", EntityType.VISUAL_ARTIST),
        ("act", EntityType.VISUAL_ARTIST),
    ])
    def test_visual_artist_variations(self, raw_type: str, expected: EntityType):
        assert EntityType.normalize(raw_type) == expected

    @pytest.mark.parametrize("raw_type,expected", [
        ("organization", EntityType.ORGANIZATION),
        ("collective", EntityType.ORGANIZATION),
        ("company", EntityType.ORGANIZATION),
        ("group", EntityType.ORGANIZATION),
        ("agency", EntityType.ORGANIZATION),
        ("foundation", EntityType.ORGANIZATION),
        ("studio", EntityType.ORGANIZATION),
        ("sponsor", EntityType.ORGANIZATION),
        ("funder", EntityType.ORGANIZATION),
        ("funding body", EntityType.ORGANIZATION),
        ("ngo", EntityType.ORGANIZATION),
    ])
    def test_organization_variations(self, raw_type: str, expected: EntityType):
        assert EntityType.normalize(raw_type) == expected

    @pytest.mark.parametrize("raw_type,expected", [
        ("event", EntityType.EVENT),
        ("festival", EntityType.EVENT),
        ("series", EntityType.EVENT),
        ("program", EntityType.EVENT),
        ("promoter", EntityType.EVENT),
        ("brand", EntityType.EVENT),
        ("presenter", EntityType.EVENT),
        ("organizer", EntityType.EVENT),
    ])
    def test_event_variations(self, raw_type: str, expected: EntityType):
        assert EntityType.normalize(raw_type) == expected

    def test_empty_string_returns_unknown(self):
        assert EntityType.normalize("") == EntityType.UNKNOWN

    def test_none_returns_unknown(self):
        assert EntityType.normalize(None) == EntityType.UNKNOWN  # type: ignore[arg-type]

    def test_unrecognized_type_returns_unknown(self):
        assert EntityType.normalize("xyz123") == EntityType.UNKNOWN
        assert EntityType.normalize("random string") == EntityType.UNKNOWN

    def test_whitespace_handling(self):
        assert EntityType.normalize("  venue  ") == EntityType.VENUE
        assert EntityType.normalize("\tband\n") == EntityType.MUSICAL_PERFORMER


class TestEntityTypeProperties:
    """Tests for EntityType property methods."""

    def test_is_venue(self):
        assert EntityType.VENUE.is_venue is True
        assert EntityType.MUSICAL_PERFORMER.is_venue is False
        assert EntityType.UNKNOWN.is_venue is False

    def test_is_musical(self):
        assert EntityType.MUSICAL_PERFORMER.is_musical is True
        assert EntityType.VENUE.is_musical is False
        assert EntityType.VISUAL_ARTIST.is_musical is False

    def test_is_performer(self):
        assert EntityType.MUSICAL_PERFORMER.is_performer is True
        assert EntityType.VISUAL_ARTIST.is_performer is True
        assert EntityType.VENUE.is_performer is False
        assert EntityType.ORGANIZATION.is_performer is False


class TestUnknownEntityTypeTracking:
    """Tests for bounded unknown-type tracking."""

    def test_tracking_caps_distinct_unknown_labels(self):
        _UNKNOWN_ENTITY_TYPE_COUNTS.clear()
        try:
            for index in range(UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS + 25):
                normalize_entity_type(f"unknown-type-{index}")

            assert len(_UNKNOWN_ENTITY_TYPE_COUNTS) == UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS
            assert _UNKNOWN_ENTITY_TYPE_COUNTS[UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL] == 26
        finally:
            _UNKNOWN_ENTITY_TYPE_COUNTS.clear()

    def test_tracking_increments_existing_label_without_overflow(self):
        _UNKNOWN_ENTITY_TYPE_COUNTS.clear()
        try:
            normalize_entity_type("unknown-type")
            normalize_entity_type("unknown-type")

            assert _UNKNOWN_ENTITY_TYPE_COUNTS["unknown-type"] == 2
            assert UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL not in _UNKNOWN_ENTITY_TYPE_COUNTS
        finally:
            _UNKNOWN_ENTITY_TYPE_COUNTS.clear()
