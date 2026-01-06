"""Tests for slug_service - URL slug generation utilities."""

from dataclasses import dataclass

import pytest

from apps.frontend.services.slug_service import (
    compute_resolved_slugs,
    create_slug,
    parse_event_slug,
)


class TestCreateSlug:
    """Tests for create_slug function."""

    def test_empty_string_returns_empty(self):
        assert create_slug("") == ""

    def test_simple_text(self):
        assert create_slug("Hello World") == "hello-world"

    def test_removes_special_characters(self):
        assert create_slug("Event @ The Club!") == "event-the-club"
        assert create_slug("DJ's Night Out") == "djs-night-out"

    def test_normalizes_unicode(self):
        assert create_slug("Café München") == "cafe-munchen"
        assert create_slug("Björk Concert") == "bjork-concert"
        assert create_slug("Niño Español") == "nino-espanol"

    def test_handles_multiple_spaces(self):
        assert create_slug("Hello    World") == "hello-world"

    def test_handles_underscores(self):
        assert create_slug("hello_world_event") == "hello-world-event"

    def test_removes_multiple_hyphens(self):
        assert create_slug("Hello---World") == "hello-world"

    def test_strips_leading_trailing_hyphens(self):
        assert create_slug("---Hello---") == "hello"
        assert create_slug("-Event-") == "event"

    def test_max_length_truncation(self):
        long_text = "This is a very long event title that should be truncated"
        result = create_slug(long_text, max_length=20)
        assert len(result) <= 20

    def test_max_length_doesnt_leave_trailing_hyphen(self):
        result = create_slug("Hello World Test", max_length=11)
        assert not result.endswith("-")

    def test_preserves_numbers(self):
        assert create_slug("Event 2024") == "event-2024"
        assert create_slug("80s Night") == "80s-night"


@dataclass
class MockEvent:
    """Mock event for testing compute_resolved_slugs."""

    poster_id: str
    title: str
    venue_city: str | None = None


class TestComputeResolvedSlugs:
    """Tests for compute_resolved_slugs function."""

    def test_single_event_no_collision(self):
        events = [MockEvent(poster_id="abc123", title="Summer Festival", venue_city="Amsterdam")]

        slugs, usage = compute_resolved_slugs(events)

        assert slugs["abc123"] == "summer-festival"
        assert len(usage) == 1

    def test_different_titles_no_collision(self):
        events = [
            MockEvent(poster_id="abc123", title="Summer Festival", venue_city="Amsterdam"),
            MockEvent(poster_id="def456", title="Winter Concert", venue_city="Amsterdam"),
        ]

        slugs, usage = compute_resolved_slugs(events)

        assert slugs["abc123"] == "summer-festival"
        assert slugs["def456"] == "winter-concert"

    def test_same_title_different_city_no_collision(self):
        events = [
            MockEvent(poster_id="abc123", title="Summer Festival", venue_city="Amsterdam"),
            MockEvent(poster_id="def456", title="Summer Festival", venue_city="Rotterdam"),
        ]

        slugs, usage = compute_resolved_slugs(events)

        assert slugs["abc123"] == "summer-festival"
        assert slugs["def456"] == "summer-festival"

    def test_collision_appends_poster_id(self):
        events = [
            MockEvent(poster_id="abc12345-full-id", title="Summer Festival", venue_city="Amsterdam"),
            MockEvent(poster_id="def45678-full-id", title="Summer Festival", venue_city="Amsterdam"),
        ]

        slugs, usage = compute_resolved_slugs(events)

        assert slugs["abc12345-full-id"] == "summer-festival"
        assert slugs["def45678-full-id"] == "summer-festival-def45678"

    def test_multiple_collisions(self):
        events = [
            MockEvent(poster_id="aaa11111", title="Event", venue_city="City"),
            MockEvent(poster_id="bbb22222", title="Event", venue_city="City"),
            MockEvent(poster_id="ccc33333", title="Event", venue_city="City"),
        ]

        slugs, usage = compute_resolved_slugs(events)

        assert slugs["aaa11111"] == "event"
        assert "aaa11111" not in slugs["bbb22222"]
        assert "bbb22222" in slugs["bbb22222"]
        assert "ccc33333" in slugs["ccc33333"]

    def test_no_city_still_works(self):
        events = [
            MockEvent(poster_id="abc123", title="Festival", venue_city=None),
        ]

        slugs, usage = compute_resolved_slugs(events)

        assert slugs["abc123"] == "festival"

    def test_collision_without_city(self):
        events = [
            MockEvent(poster_id="abc12345", title="Festival", venue_city=None),
            MockEvent(poster_id="def67890", title="Festival", venue_city=None),
        ]

        slugs, usage = compute_resolved_slugs(events)

        assert slugs["abc12345"] == "festival"
        assert "def67890" in slugs["def67890"]


class TestParseEventSlug:
    """Tests for parse_event_slug function."""

    def test_no_suffix_returns_base(self) -> None:
        base, suffix = parse_event_slug("summer-fest")

        assert base == "summer-fest"
        assert suffix is None

    def test_hex_suffix_parsed(self) -> None:
        base, suffix = parse_event_slug("summer-fest-deadbeef")

        assert base == "summer-fest"
        assert suffix == "deadbeef"

    def test_hex_suffix_with_counter_parsed(self) -> None:
        base, suffix = parse_event_slug("summer-fest-deadbeef-2")

        assert base == "summer-fest"
        assert suffix == "deadbeef"

    def test_non_hex_suffix_ignored(self) -> None:
        base, suffix = parse_event_slug("summer-fest-zzzzzzzz")

        assert base == "summer-fest-zzzzzzzz"
        assert suffix is None

    def test_short_suffix_ignored(self) -> None:
        base, suffix = parse_event_slug("summer-fest-deadbee")

        assert base == "summer-fest-deadbee"
        assert suffix is None

    def test_uuid_suffix_with_double_dash_parsed(self) -> None:
        base, suffix = parse_event_slug(
            "amsterdam-night--00000000-0000-0000-0000-000000000001"
        )

        assert base == "amsterdam-night"
        assert suffix == "00000000-0000-0000-0000-000000000001"
