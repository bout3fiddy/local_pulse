"""Tests for slug_service."""

import pytest
from dataclasses import dataclass

from apps.frontend.services.slug_service import create_slug, compute_resolved_slugs


@dataclass
class MockEvent:
    """Mock event for testing compute_resolved_slugs."""

    poster_id: str
    title: str
    venue_city: str | None = None


class TestCreateSlug:
    """Tests for create_slug function."""

    def test_empty_string(self) -> None:
        """Empty string should return empty string."""
        assert create_slug("") == ""

    def test_basic_conversion(self) -> None:
        """Spaces should become hyphens, text should be lowercase."""
        assert create_slug("Hello World") == "hello-world"

    def test_uppercase_to_lowercase(self) -> None:
        """All uppercase should be converted to lowercase."""
        assert create_slug("HELLO WORLD") == "hello-world"

    def test_mixed_case_to_lowercase(self) -> None:
        """Mixed case should be converted to lowercase."""
        assert create_slug("HeLLo WoRLd") == "hello-world"

    def test_unicode_normalization_acute_e(self) -> None:
        """Unicode characters like é should be normalized to ASCII (e)."""
        assert create_slug("Café") == "cafe"

    def test_unicode_normalization_umlaut(self) -> None:
        """Unicode characters like ü should be normalized."""
        assert create_slug("Müller") == "muller"

    def test_unicode_normalization_cedilla(self) -> None:
        """Unicode characters like ç should be normalized."""
        assert create_slug("François") == "francois"

    def test_unicode_normalization_tilde_n(self) -> None:
        """Unicode characters like ñ should be normalized."""
        assert create_slug("Español") == "espanol"

    def test_special_characters_removed(self) -> None:
        """Special characters like !@#$% should be removed."""
        assert create_slug("Hello! World?") == "hello-world"

    def test_ampersand_removed(self) -> None:
        """Ampersand should be removed."""
        assert create_slug("Rock & Roll") == "rock-roll"

    def test_punctuation_removed(self) -> None:
        """Punctuation should be removed."""
        assert create_slug("Hello, World!") == "hello-world"

    def test_underscores_become_hyphens(self) -> None:
        """Underscores should be converted to hyphens."""
        assert create_slug("hello_world") == "hello-world"

    def test_multiple_spaces_collapsed(self) -> None:
        """Multiple consecutive spaces should become single hyphen."""
        assert create_slug("Hello   World") == "hello-world"

    def test_multiple_hyphens_collapsed(self) -> None:
        """Multiple consecutive hyphens should become single hyphen."""
        assert create_slug("Hello---World") == "hello-world"

    def test_mixed_separators_collapsed(self) -> None:
        """Mixed spaces, underscores, hyphens should collapse to single hyphen."""
        assert create_slug("Hello - _ World") == "hello-world"

    def test_leading_hyphens_stripped(self) -> None:
        """Leading hyphens should be stripped."""
        assert create_slug("---Hello") == "hello"

    def test_trailing_hyphens_stripped(self) -> None:
        """Trailing hyphens should be stripped."""
        assert create_slug("Hello---") == "hello"

    def test_leading_and_trailing_hyphens_stripped(self) -> None:
        """Both leading and trailing hyphens should be stripped."""
        assert create_slug("---Hello World---") == "hello-world"

    def test_leading_spaces_converted_and_stripped(self) -> None:
        """Leading spaces become hyphens then get stripped."""
        assert create_slug("   Hello") == "hello"

    def test_trailing_spaces_converted_and_stripped(self) -> None:
        """Trailing spaces become hyphens then get stripped."""
        assert create_slug("Hello   ") == "hello"

    def test_max_length_truncation(self) -> None:
        """Slug should be truncated to max_length."""
        long_text = "a" * 100
        result = create_slug(long_text, max_length=50)
        assert len(result) <= 50

    def test_max_length_default(self) -> None:
        """Default max_length should be 50."""
        long_text = "a" * 100
        result = create_slug(long_text)
        assert len(result) <= 50

    def test_max_length_truncation_no_trailing_hyphen(self) -> None:
        """Truncation should not leave trailing hyphen."""
        # Create text that when truncated at 10 chars would end with hyphen
        # "hello-world-test" truncated at 11 would be "hello-world" (with hyphen)
        # but we need to test at a boundary where truncation creates trailing hyphen
        text = "hello world a"  # becomes "hello-world-a" (13 chars)
        result = create_slug(text, max_length=12)
        # At 12 chars: "hello-world-" would have trailing hyphen that gets stripped
        assert not result.endswith("-")

    def test_max_length_exact_word_boundary(self) -> None:
        """Truncation at exact word boundary should work correctly."""
        text = "hello world test"  # "hello-world-test" = 16 chars
        result = create_slug(text, max_length=11)
        assert result == "hello-world"
        assert not result.endswith("-")

    def test_numbers_preserved(self) -> None:
        """Numbers should be preserved in slug."""
        assert create_slug("Event 2024") == "event-2024"

    def test_alphanumeric_mixed(self) -> None:
        """Mixed alphanumeric content should work."""
        assert create_slug("Event123 Test456") == "event123-test456"

    def test_only_special_characters(self) -> None:
        """String with only special characters should return empty string."""
        assert create_slug("!@#$%^&*()") == ""

    def test_only_spaces(self) -> None:
        """String with only spaces should return empty string."""
        assert create_slug("     ") == ""

    def test_single_word(self) -> None:
        """Single word should just be lowercased."""
        assert create_slug("Hello") == "hello"

    def test_custom_max_length(self) -> None:
        """Custom max_length parameter should be respected."""
        text = "hello world test example"
        result = create_slug(text, max_length=20)
        assert len(result) <= 20


class TestComputeResolvedSlugs:
    """Tests for compute_resolved_slugs function."""

    def test_empty_list(self) -> None:
        """Empty list should return empty dicts."""
        resolved, usage = compute_resolved_slugs([])
        assert resolved == {}
        assert usage == {}

    def test_single_event(self) -> None:
        """Single event should return slug without suffix."""
        events = [
            MockEvent(poster_id="abc12345-1234-1234-1234-123456789abc", title="Test Event")
        ]
        resolved, usage = compute_resolved_slugs(events)

        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "test-event"
        assert (None, "test-event") in usage
        assert len(usage[(None, "test-event")]) == 1

    def test_single_event_with_city(self) -> None:
        """Single event with city should have no suffix."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Test Event",
                venue_city="Amsterdam",
            )
        ]
        resolved, usage = compute_resolved_slugs(events)

        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "test-event"
        assert ("amsterdam", "test-event") in usage

    def test_two_events_same_title_same_city_get_unique_slugs(self) -> None:
        """Two events with same title and city should get unique slugs."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Test Event",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="def67890-1234-1234-1234-123456789def",
                title="Test Event",
                venue_city="Amsterdam",
            ),
        ]
        resolved, usage = compute_resolved_slugs(events)

        # First event keeps base slug
        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "test-event"

        # Second event gets poster_id suffix (first 8 chars)
        second_slug = resolved["def67890-1234-1234-1234-123456789def"]
        assert second_slug == "test-event-def67890"
        assert second_slug != "test-event"

    def test_two_events_same_title_different_cities_no_collision(self) -> None:
        """Events with same title but different cities should not collide."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Test Event",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="def67890-1234-1234-1234-123456789def",
                title="Test Event",
                venue_city="Rotterdam",
            ),
        ]
        resolved, usage = compute_resolved_slugs(events)

        # Both should keep base slug since cities are different
        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "test-event"
        assert resolved["def67890-1234-1234-1234-123456789def"] == "test-event"

        # Usage should have two different keys
        assert ("amsterdam", "test-event") in usage
        assert ("rotterdam", "test-event") in usage

    def test_events_with_no_city_same_title_collide(self) -> None:
        """Events with no city (venue_city=None) and same title should collide."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Test Event",
                venue_city=None,
            ),
            MockEvent(
                poster_id="def67890-1234-1234-1234-123456789def",
                title="Test Event",
                venue_city=None,
            ),
        ]
        resolved, usage = compute_resolved_slugs(events)

        # First event keeps base slug
        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "test-event"

        # Second event gets poster_id suffix
        assert resolved["def67890-1234-1234-1234-123456789def"] == "test-event-def67890"

    def test_event_with_city_does_not_collide_with_no_city(self) -> None:
        """Event with city should not collide with event without city."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Test Event",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="def67890-1234-1234-1234-123456789def",
                title="Test Event",
                venue_city=None,
            ),
        ]
        resolved, usage = compute_resolved_slugs(events)

        # Both should keep base slug - different city keys (None vs "amsterdam")
        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "test-event"
        assert resolved["def67890-1234-1234-1234-123456789def"] == "test-event"

    def test_three_events_same_title_same_city(self) -> None:
        """Three events with same title and city should all be unique."""
        events = [
            MockEvent(
                poster_id="aaa11111-1234-1234-1234-123456789aaa",
                title="Test Event",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="bbb22222-1234-1234-1234-123456789bbb",
                title="Test Event",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="ccc33333-1234-1234-1234-123456789ccc",
                title="Test Event",
                venue_city="Amsterdam",
            ),
        ]
        resolved, usage = compute_resolved_slugs(events)

        # First event keeps base slug
        assert resolved["aaa11111-1234-1234-1234-123456789aaa"] == "test-event"

        # Second and third get poster_id suffixes
        assert resolved["bbb22222-1234-1234-1234-123456789bbb"] == "test-event-bbb22222"
        assert resolved["ccc33333-1234-1234-1234-123456789ccc"] == "test-event-ccc33333"

        # All three should be unique
        slugs = list(resolved.values())
        assert len(slugs) == len(set(slugs))

    def test_slug_with_unicode_title(self) -> None:
        """Event with unicode title should have normalized slug."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Café Concert",
                venue_city="Paris",
            )
        ]
        resolved, usage = compute_resolved_slugs(events)

        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "cafe-concert"

    def test_multiple_different_events(self) -> None:
        """Multiple events with different titles should not collide."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Event One",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="def67890-1234-1234-1234-123456789def",
                title="Event Two",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="ghi11111-1234-1234-1234-123456789ghi",
                title="Event Three",
                venue_city="Amsterdam",
            ),
        ]
        resolved, usage = compute_resolved_slugs(events)

        assert resolved["abc12345-1234-1234-1234-123456789abc"] == "event-one"
        assert resolved["def67890-1234-1234-1234-123456789def"] == "event-two"
        assert resolved["ghi11111-1234-1234-1234-123456789ghi"] == "event-three"

    def test_usage_dict_structure(self) -> None:
        """Usage dict should map (city_slug, event_slug) -> list of poster_ids."""
        events = [
            MockEvent(
                poster_id="abc12345-1234-1234-1234-123456789abc",
                title="Test Event",
                venue_city="Amsterdam",
            ),
            MockEvent(
                poster_id="def67890-1234-1234-1234-123456789def",
                title="Test Event",
                venue_city="Amsterdam",
            ),
        ]
        resolved, usage = compute_resolved_slugs(events)

        # First event should be in base slug usage
        assert "abc12345-1234-1234-1234-123456789abc" in usage[("amsterdam", "test-event")]

        # Second event should have its own unique slug entry
        assert ("amsterdam", "test-event-def67890") in usage
        assert "def67890-1234-1234-1234-123456789def" in usage[("amsterdam", "test-event-def67890")]
