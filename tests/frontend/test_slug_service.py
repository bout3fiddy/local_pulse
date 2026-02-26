"""Tests for slug_service - URL slug generation utilities."""

from local_pulse.public_runtime.services.slug_service import (
    create_slug,
    is_slug_match,
    normalize_slug_candidate,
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


class TestSlugMatching:
    def test_normalize_slug_candidate(self) -> None:
        assert normalize_slug_candidate("  Cool Show  ") == "cool-show"

    def test_is_slug_match_uses_shared_normalization(self) -> None:
        assert is_slug_match("Cool Show", "cool-show") is True
        assert is_slug_match("Cool Show", "other-show") is False
