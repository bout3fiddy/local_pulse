"""Tests for entity types normalization using TYPE_KEYWORD_MAPPINGS."""

import pytest

from local_pulse.shared.entity_types import (
    PERFORMER_ENTITY_TYPE_LABELS,
    UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL,
    UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS,
    VENUE_ENTITY_TYPE_LABELS,
    EntityType,
    TYPE_KEYWORD_MAPPINGS,
    get_unknown_entity_type_counts,
    normalize_entity_type,
    reset_unknown_entity_type_counts,
)


class TestTypeKeywordMappings:
    """Tests for the TYPE_KEYWORD_MAPPINGS data structure."""

    def test_all_entity_types_except_unknown_have_mappings(self):
        mapped_types = set(TYPE_KEYWORD_MAPPINGS.keys())
        expected_types = {EntityType.VENUE, EntityType.MUSICAL_PERFORMER,
                         EntityType.PERFORMER, EntityType.ORGANIZATION, EntityType.EVENT}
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

    def test_legacy_labels_derive_from_canonical_keywords(self):
        venue_keywords = TYPE_KEYWORD_MAPPINGS[EntityType.VENUE]
        performer_keywords = (
            set(TYPE_KEYWORD_MAPPINGS[EntityType.MUSICAL_PERFORMER])
            | set(TYPE_KEYWORD_MAPPINGS[EntityType.PERFORMER])
        )

        assert VENUE_ENTITY_TYPE_LABELS == ("Venue", venue_keywords[0], venue_keywords[0].upper())
        assert PERFORMER_ENTITY_TYPE_LABELS == ("Performer", "Musician", "DJ", "Band")
        assert "performer" in performer_keywords
        assert "musician" in performer_keywords
        assert "dj" in performer_keywords
        assert "band" in performer_keywords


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
        ("performer", EntityType.PERFORMER),
        ("artist", EntityType.PERFORMER),
        ("visual_artist", EntityType.PERFORMER),
        ("illustrator", EntityType.PERFORMER),
        ("designer", EntityType.PERFORMER),
        ("photographer", EntityType.PERFORMER),
        ("visual artist", EntityType.PERFORMER),
        ("creator", EntityType.PERFORMER),
        ("act", EntityType.PERFORMER),
        ("speaker", EntityType.PERFORMER),
        ("author", EntityType.PERFORMER),
        ("writer", EntityType.PERFORMER),
        ("host", EntityType.PERFORMER),
        ("instructor", EntityType.PERFORMER),
        ("teacher", EntityType.PERFORMER),
        ("lecturer", EntityType.PERFORMER),
        ("panelist", EntityType.PERFORMER),
        ("curator", EntityType.PERFORMER),
    ])
    def test_performer_variations(self, raw_type: str, expected: EntityType):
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
        assert EntityType.PERFORMER.is_musical is False

    def test_is_performer(self):
        assert EntityType.MUSICAL_PERFORMER.is_performer is True
        assert EntityType.PERFORMER.is_performer is True
        assert EntityType.VENUE.is_performer is False
        assert EntityType.ORGANIZATION.is_performer is False


class TestUnknownEntityTypeTracking:
    """Tests for bounded unknown-type tracking."""

    def test_tracking_caps_distinct_unknown_labels(self):
        reset_unknown_entity_type_counts()
        try:
            for index in range(UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS + 25):
                normalize_entity_type(f"unknown-type-{index}")

            counts = get_unknown_entity_type_counts()
            assert len(counts) == UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS
            assert counts[UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL] == 26
        finally:
            reset_unknown_entity_type_counts()

    def test_tracking_increments_existing_label_without_overflow(self):
        reset_unknown_entity_type_counts()
        try:
            normalize_entity_type("unknown-type")
            normalize_entity_type("unknown-type")

            counts = get_unknown_entity_type_counts()
            assert counts["unknown-type"] == 2
            assert UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL not in counts
        finally:
            reset_unknown_entity_type_counts()
