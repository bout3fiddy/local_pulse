"""Unit tests for the free-entry tag normalizer."""

from local_pulse.shared.tag_normalizer import (
    MAX_TAGS,
    MAX_TAG_LENGTH,
    normalize_tag,
    normalize_tags,
)


def test_normalize_tag_strips_and_lowercases() -> None:
    assert normalize_tag("  Jazz  ") == "jazz"


def test_normalize_tag_hyphenates_whitespace() -> None:
    assert normalize_tag("Drum and Bass") == "drum-and-bass"


def test_normalize_tag_drops_punctuation() -> None:
    assert normalize_tag("Hip-Hop!!") == "hip-hop"


def test_normalize_tag_returns_none_for_empty() -> None:
    assert normalize_tag("") is None
    assert normalize_tag("   ") is None
    assert normalize_tag(None) is None


def test_normalize_tag_truncates_long_input() -> None:
    long_input = "x" * (MAX_TAG_LENGTH + 50)
    normalized = normalize_tag(long_input)
    assert normalized is not None
    assert len(normalized) == MAX_TAG_LENGTH


def test_normalize_tag_keeps_ampersand() -> None:
    assert normalize_tag("Drum & Bass") == "drum-&-bass"


def test_normalize_tag_strips_emoji() -> None:
    assert normalize_tag("Techno 🎉") == "techno"


def test_normalize_tags_dedupes_case_insensitive() -> None:
    assert normalize_tags(["Jazz", "jazz", "JAZZ", "Funk"]) == ["jazz", "funk"]


def test_normalize_tags_preserves_first_occurrence_order() -> None:
    assert normalize_tags(["Funk", "Jazz", "Funk"]) == ["funk", "jazz"]


def test_normalize_tags_caps_at_max() -> None:
    inputs = [f"tag{i}" for i in range(MAX_TAGS + 10)]
    assert len(normalize_tags(inputs)) == MAX_TAGS


def test_normalize_tags_handles_none_and_non_strings() -> None:
    assert normalize_tags(None) == []
    assert normalize_tags([None, "", "  ", "Pop"]) == ["pop"]


def test_normalize_tags_drops_empty_after_cleaning() -> None:
    # Pure punctuation collapses to empty.
    assert normalize_tags(["!!!", "???", "Rock"]) == ["rock"]
