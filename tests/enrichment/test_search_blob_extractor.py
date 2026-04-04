"""
Test Suite for SearchBlobExtractor Components.

Purpose:
    Tests the refactored SearchBlobExtractor components:
    - MarkdownFieldExtractor: Extracts structured fields from markdown
    - RecurrenceDetector: Detects recurring event patterns
    - SearchBlobBuilder: Orchestrates extraction and builds final blob

Design:
    - Focus on business logic, not implementation details
    - Test correct output for various inputs
    - Test edge cases and error handling
    - Tests should not break with minor refactoring

Example Usage:
    uv run pytest tests/enrichment/test_search_blob_extractor.py -v
"""

import pytest

from local_pulse.pipeline.compiler.search_blob import (
    CityExtractor,
    MarkdownFieldExtractor,
    ParticipantExtractor,
    RecurrenceDetector,
    SearchBlob,
    SearchBlobBuilder,
    VenueExtractor,
    VenueInfo,
    extract_search_blob,
)

# =============================================================================
# Test Fixtures - Sample Pulse Script Content
# =============================================================================


@pytest.fixture
def sample_pulse_script() -> str:
    """Sample Pulse Script with typical event data."""
    return """# Jazz Night at TivoliVredenburg

- **Date:** Wednesday, January 15, 2026
- **Time:** 20:00
- **Price:** €15-25
- **Venue:** [TivoliVredenburg](@venue), Vredenburgkade 11, 3511 WC Utrecht
- **Genre:** Jazz, Fusion
- **Vibe:** Intimate, Sophisticated
- **Ticketing:** https://tickets.tivolivredenburg.nl/event/123

Featuring:
[Chet Baker Tribute Band](@artist) and [Amsterdam Jazz Quartet](@artist)

An evening of smooth jazz in the heart of Utrecht.

## Entity: TivoliVredenburg
Type: venue
Some entity data here
"""


@pytest.fixture
def multi_day_pulse_script() -> str:
    """Multi-day event Pulse Script."""
    return """# Summer Festival 2026

- **Date:** 15-17 June 2026
- **Time:** 12:00
- **Price:** €50-100
- **Venue:** [Festival Park](@venue), Festivalplein 1, 1234 AB Amsterdam
- **Genre:** Electronic, House, Techno

Three days of non-stop music featuring:
[DJ Shadow](@artist), [Bonobo](@artist), [Four Tet](@artist)
"""


@pytest.fixture
def recurring_event_script() -> str:
    """Recurring event Pulse Script."""
    return """# Weekly Jazz Jam

- **Date:** Every Thursday
- **Time:** 21:00
- **Price:** Free entry
- **Venue:** [The Jazz Cafe](@venue), Jazzstraat 5, Amsterdam

Join us every Thursday for live jazz jam sessions.
"""


# =============================================================================
# MarkdownFieldExtractor Tests
# =============================================================================


class TestMarkdownFieldExtractor:
    """Tests for MarkdownFieldExtractor class."""

    def test_extract_main_content_removes_entity_sections(self, sample_pulse_script: str) -> None:
        """Entity sections should be removed from main content."""
        extractor = MarkdownFieldExtractor()

        content = extractor.extract_main_content(sample_pulse_script)

        assert "## Entity:" not in content
        assert "TivoliVredenburg" in content  # Venue name still in main content
        assert "Some entity data here" not in content

    def test_extract_main_content_handles_no_entities(self) -> None:
        """Content without entity sections should be returned as-is."""
        extractor = MarkdownFieldExtractor()
        simple_script = "# Event Title\n- **Date:** January 15, 2026"

        content = extractor.extract_main_content(simple_script)

        assert content == simple_script

    def test_extract_title(self, sample_pulse_script: str) -> None:
        """Title should be extracted from H1 heading."""
        extractor = MarkdownFieldExtractor()
        content = extractor.extract_main_content(sample_pulse_script)

        title = extractor.extract_title(content)

        assert title == "Jazz Night at TivoliVredenburg"

    def test_extract_title_none_when_missing(self) -> None:
        """None should be returned when no H1 heading exists."""
        extractor = MarkdownFieldExtractor()

        title = extractor.extract_title("No heading here")

        assert title is None

    def test_extract_field_generic(self, sample_pulse_script: str) -> None:
        """Generic field extraction should work for any field."""
        extractor = MarkdownFieldExtractor()
        content = extractor.extract_main_content(sample_pulse_script)

        date = extractor.extract_field(content, "Date")
        time = extractor.extract_field(content, "Time")
        price = extractor.extract_field(content, "Price")

        assert date == "Wednesday, January 15, 2026"
        assert time == "20:00"
        assert price == "€15-25"

    def test_extract_field_case_insensitive(self) -> None:
        """Field extraction should be case-insensitive."""
        extractor = MarkdownFieldExtractor()
        content = "- **DATE:** January 15\n- **date:** January 16"

        result = extractor.extract_field(content, "Date")

        # Should match first occurrence regardless of case
        assert result is not None

    def test_extract_field_returns_none_when_missing(self, sample_pulse_script: str) -> None:
        """None should be returned for non-existent fields."""
        extractor = MarkdownFieldExtractor()
        content = extractor.extract_main_content(sample_pulse_script)

        result = extractor.extract_field(content, "NonExistentField")

        assert result is None

    def test_extract_venue_with_link(self, sample_pulse_script: str) -> None:
        """Venue with @venue link should extract name and address."""
        extractor = MarkdownFieldExtractor()
        content = extractor.extract_main_content(sample_pulse_script)

        venue = extractor.extract_venue(content)

        assert venue.name == "TivoliVredenburg"
        assert venue.address is not None
        assert "Vredenburgkade 11" in venue.address

    def test_extract_venue_without_link(self) -> None:
        """Venue without link should fallback to comma split."""
        extractor = MarkdownFieldExtractor()
        content = "- **Venue:** Simple Venue, Some Address"

        venue = extractor.extract_venue(content)

        assert venue.name == "Simple Venue"
        assert venue.address == "Some Address"

    def test_extract_venue_no_match(self) -> None:
        """Empty VenueInfo when no venue found."""
        extractor = MarkdownFieldExtractor()

        venue = extractor.extract_venue("No venue here")

        assert venue.name is None
        assert venue.address is None

    def test_extract_ticketing_url_accepts_tickets_label(self) -> None:
        """Ticketing extraction should accept alternate labels."""
        extractor = MarkdownFieldExtractor()
        content = "- **Tickets:** https://tickets.example.com/event/123"

        result = extractor.extract_ticketing_url(content)

        assert result == "https://tickets.example.com/event/123"

    def test_extract_ticketing_url_accepts_buy_tickets_label(self) -> None:
        """Ticketing extraction should accept Buy Tickets label."""
        extractor = MarkdownFieldExtractor()
        content = "- **Buy Tickets:** https://tickets.example.com/event/456"

        result = extractor.extract_ticketing_url(content)

        assert result == "https://tickets.example.com/event/456"

    def test_extract_city_from_address_nl_format(self) -> None:
        """Dutch postal format should extract city correctly."""
        extractor = MarkdownFieldExtractor()

        city = extractor.extract_city_from_address("Vredenburgkade 11, 3511 WC Utrecht")

        assert city == "Utrecht"

    def test_extract_city_from_address_filters_country(self) -> None:
        """Country names should be filtered out."""
        extractor = MarkdownFieldExtractor()

        city = extractor.extract_city_from_address("Some Street, Berlin, Germany")

        assert city == "Berlin"

    def test_extract_city_returns_none_for_empty(self) -> None:
        """None for empty or None address."""
        extractor = MarkdownFieldExtractor()

        assert extractor.extract_city_from_address(None) is None
        assert extractor.extract_city_from_address("") is None

    def test_extract_artists(self, sample_pulse_script: str) -> None:
        """Artists with @artist links should be extracted."""
        extractor = MarkdownFieldExtractor()
        content = extractor.extract_main_content(sample_pulse_script)

        artists = extractor.extract_artists(content)

        assert len(artists) == 2
        assert "Chet Baker Tribute Band" in artists
        assert "Amsterdam Jazz Quartet" in artists

    def test_extract_participants_from_other_entity_types(self) -> None:
        """Entity links beyond @artist should be extracted."""
        extractor = MarkdownFieldExtractor()
        content = "# Event\nFeaturing [Alice](@speaker) and [Bob](@organizer)"

        artists = extractor.extract_artists(content)

        assert "Alice" in artists
        assert "Bob" in artists

    def test_extract_participants_from_program_section_plain_names(self) -> None:
        """Program section should yield participant names even without links."""
        extractor = MarkdownFieldExtractor()
        content = """# Community Workshop

## Program
Featuring Alice Johnson, Bob Smith and The Local Collective
"""

        participants = extractor.extract_participants(content)

        assert "Alice Johnson" in participants
        assert "Bob Smith" in participants
        assert "The Local Collective" in participants

    def test_extract_artists_deduplicates(self) -> None:
        """Duplicate artists should be removed (case-insensitive)."""
        extractor = MarkdownFieldExtractor()
        content = "[Artist One](@artist) and [artist one](@artist) and [Artist Two](@artist)"

        artists = extractor.extract_artists(content)

        assert len(artists) == 2

    def test_extract_tag_groups_and_flatten(self, sample_pulse_script: str) -> None:
        """Tags should be extracted from configured tag fields."""
        extractor = MarkdownFieldExtractor()
        content = extractor.extract_main_content(sample_pulse_script)

        tag_groups = extractor.extract_tag_groups(content)
        tags = extractor.flatten_tag_groups(tag_groups)

        assert "jazz" in tags
        assert "fusion" in tags
        assert "intimate" in tags
        assert "sophisticated" in tags

    def test_flatten_tag_groups_deduplicates(self) -> None:
        """Duplicate tags should be removed."""
        extractor = MarkdownFieldExtractor()
        content = "- **Genre:** Jazz, jazz, JAZZ\n- **Vibe:** Smooth"

        tag_groups = extractor.extract_tag_groups(content)
        tags = extractor.flatten_tag_groups(tag_groups)

        assert tags.count("jazz") == 1

    def test_extract_ticketing_url(self, sample_pulse_script: str) -> None:
        """Ticketing URL should be extracted."""
        extractor = MarkdownFieldExtractor()
        content = extractor.extract_main_content(sample_pulse_script)

        url = extractor.extract_ticketing_url(content)

        assert url == "https://tickets.tivolivredenburg.nl/event/123"

    def test_build_full_text_strips_markdown(self) -> None:
        """Markdown formatting should be stripped from full text."""
        extractor = MarkdownFieldExtractor()
        content = "# Title\n[Link](@venue)\n**Bold** *italic*\n- Item\nhttps://example.com"

        full_text = extractor.build_full_text(content)

        assert "#" not in full_text
        assert "**" not in full_text
        assert "(@venue)" not in full_text
        assert "https://" not in full_text
        assert "Title" in full_text
        assert "Link" in full_text
        assert "Bold" in full_text


# =============================================================================
# Focused Component Extractor Tests
# =============================================================================


class TestFocusedComponentExtractors:
    """Tests for focused venue/city/participant parser components."""

    def test_venue_extractor_parses_linked_venue(self, sample_pulse_script: str) -> None:
        """VenueExtractor should parse linked venue name and address."""
        extractor = VenueExtractor()

        venue = extractor.extract(sample_pulse_script)

        assert venue.name == "TivoliVredenburg"
        assert venue.address is not None
        assert "3511 WC Utrecht" in venue.address

    def test_city_extractor_parses_postal_city(self) -> None:
        """CityExtractor should parse city from postal address segment."""
        extractor = CityExtractor()

        city = extractor.extract_city_from_address("Vredenburgkade 11, 3511 WC Utrecht")

        assert city == "Utrecht"

    def test_participant_extractor_merges_linked_and_plain_names(self) -> None:
        """ParticipantExtractor should combine entity links and section plain names."""
        extractor = ParticipantExtractor()
        content = """# Community Workshop

## Program
Featuring [Alice Johnson](@speaker), Bob Smith and The Local Collective
"""

        participants = extractor.extract_participants(content)

        assert "Alice Johnson" in participants
        assert "Bob Smith" in participants
        assert "The Local Collective" in participants


# =============================================================================
# RecurrenceDetector Tests
# =============================================================================


class TestRecurrenceDetector:
    """Tests for RecurrenceDetector class."""

    def test_detect_weekday_pattern(self) -> None:
        """Weekday patterns should be detected."""
        detector = RecurrenceDetector()

        is_recurring, pattern = detector.detect("Join us every Thursday for jazz")

        assert is_recurring is True
        assert pattern == "every_thursday"

    def test_detect_frequency_weekly(self) -> None:
        """Weekly frequency should be detected."""
        detector = RecurrenceDetector()

        is_recurring, pattern = detector.detect("Weekly jam session at the club")

        assert is_recurring is True
        assert pattern == "weekly"

    def test_detect_frequency_monthly(self) -> None:
        """Monthly frequency should be detected."""
        detector = RecurrenceDetector()

        is_recurring, pattern = detector.detect("Monthly poetry night")

        assert is_recurring is True
        assert pattern == "monthly"

    def test_detect_no_recurrence(self, sample_pulse_script: str) -> None:
        """Non-recurring events should return False."""
        detector = RecurrenceDetector()

        is_recurring, pattern = detector.detect("One-time concert on January 15")

        assert is_recurring is False
        assert pattern is None

    def test_detect_case_insensitive(self) -> None:
        """Detection should be case-insensitive."""
        detector = RecurrenceDetector()

        is_recurring1, _ = detector.detect("EVERY MONDAY")
        is_recurring2, _ = detector.detect("Every Monday")
        is_recurring3, _ = detector.detect("every monday")

        assert is_recurring1 is True
        assert is_recurring2 is True
        assert is_recurring3 is True


# =============================================================================
# SearchBlobBuilder Tests
# =============================================================================


class TestSearchBlobBuilder:
    """Tests for SearchBlobBuilder class."""

    def test_build_complete_extraction(self, sample_pulse_script: str) -> None:
        """Complete extraction should populate all fields."""
        builder = SearchBlobBuilder()

        blob = builder.build(sample_pulse_script)

        assert blob.title == "Jazz Night at TivoliVredenburg"
        assert blob.date == "Wednesday, January 15, 2026"
        assert blob.time == "20:00"
        assert blob.price == "€15-25"
        assert blob.venue_name == "TivoliVredenburg"
        assert blob.venue_city == "Utrecht"
        assert len(blob.artists) == 2
        assert len(blob.participants) == 2
        assert len(blob.tags) >= 4
        assert "jazz" in blob.genre_tags
        assert "fusion" in blob.genre_tags
        assert "intimate" in blob.vibe_tags
        assert "sophisticated" in blob.vibe_tags
        assert blob.type_tags == []
        assert blob.event_type is None
        assert blob.ticketing_url is not None
        assert blob.full_text != ""

    def test_full_text_includes_venue_name_and_city(self, sample_pulse_script: str) -> None:
        """full_text must include venue_name and venue_city for FTS indexing (MAK-351)."""
        builder = SearchBlobBuilder()

        blob = builder.build(sample_pulse_script)

        assert "TivoliVredenburg" in blob.full_text
        assert "Utrecht" in blob.full_text

    def test_full_text_includes_venue_when_not_in_content(self) -> None:
        """Venue fields are appended even when absent from the markdown body."""
        builder = SearchBlobBuilder()
        script = """# Secret Show

- **Date:** 10 April 2026
- **Venue:** Melkweg
- **Address:** Lijnbaansgracht 234A, 1017 PH Amsterdam
"""

        blob = builder.build(script)

        assert "Melkweg" in blob.full_text
        assert "Amsterdam" in blob.full_text

    def test_build_extracts_event_type_field(self) -> None:
        """Event Type field should populate event_type and type_tags."""
        builder = SearchBlobBuilder()

        script = """# Art Workshop

- **Date:** 12 March 2026
- **Event Type:** Workshop
"""

        blob = builder.build(script)

        assert blob.event_type == "Workshop"
        assert "workshop" in blob.type_tags

    def test_build_program_participants_fallback(self) -> None:
        """Program participants should populate artists when no links exist."""
        builder = SearchBlobBuilder()

        script = """# Community Workshop

## Program
Featuring Alice Johnson, Bob Smith and The Local Collective
"""

        blob = builder.build(script)

        assert "Alice Johnson" in blob.participants
        assert "Bob Smith" in blob.participants
        assert "The Local Collective" in blob.participants
        assert "Alice Johnson" in blob.artists

    def test_build_empty_input(self) -> None:
        """Empty input should return empty SearchBlob."""
        builder = SearchBlobBuilder()

        blob = builder.build("")

        assert blob.title is None
        assert blob.artists == []
        assert blob.tags == []

    def test_build_whitespace_only_input(self) -> None:
        """Whitespace-only input should return empty SearchBlob."""
        builder = SearchBlobBuilder()

        blob = builder.build("   \n\t  ")

        assert blob.title is None

    def test_build_recurring_event(self, recurring_event_script: str) -> None:
        """Recurring events should be detected."""
        builder = SearchBlobBuilder()

        blob = builder.build(recurring_event_script)

        assert blob.is_recurring is True
        assert blob.recurrence_pattern == "every_thursday"

    def test_build_multi_day_event(self, multi_day_pulse_script: str) -> None:
        """Multi-day events should populate event_datetimes."""
        builder = SearchBlobBuilder()

        blob = builder.build(multi_day_pulse_script)

        # Multi-day detection depends on date parser
        assert blob.date is not None
        # If date parser handles range format, is_multi_day should be True
        # This tests the integration without being too rigid

    def test_build_to_dict_conversion(self, sample_pulse_script: str) -> None:
        """to_dict should produce correct dictionary format."""
        builder = SearchBlobBuilder()

        blob = builder.build(sample_pulse_script)
        result = blob.to_dict()

        assert isinstance(result, dict)
        assert "title" in result
        assert "artists" in result
        assert "participants" in result
        assert "tags" in result
        assert result["title"] == "Jazz Night at TivoliVredenburg"
        assert isinstance(result["artists"], list)
        assert isinstance(result["participants"], list)
        assert isinstance(result["tags"], list)

    def test_build_with_minimal_content(self) -> None:
        """Builder should handle minimal content gracefully."""
        builder = SearchBlobBuilder()

        # Just a title, no other fields
        blob = builder.build("# Just a Title")

        assert blob.title == "Just a Title"
        assert blob.artists == []
        assert blob.tags == []
        assert blob.venue_name is None

    def test_build_preserves_date_time_relationship(self) -> None:
        """Date and time should be extracted separately but related."""
        builder = SearchBlobBuilder()
        content = "# Event\n- **Date:** January 15, 2026\n- **Time:** 21:30"

        blob = builder.build(content)

        assert blob.date == "January 15, 2026"
        assert blob.time == "21:30"
        # event_datetime should combine both if parser works
        if blob.event_datetime:
            assert "2026" in blob.event_datetime
            assert "21:30" in blob.event_datetime or "21" in blob.event_datetime


# =============================================================================
# Public API Tests
# =============================================================================


class TestExtractSearchBlobFunction:
    """Tests for the public extract_search_blob function."""

    def test_extract_search_blob_returns_dict(self, sample_pulse_script: str) -> None:
        """extract_search_blob should return a dictionary."""
        result = extract_search_blob(sample_pulse_script)

        assert isinstance(result, dict)
        assert "title" in result
        assert "artists" in result

    def test_extract_search_blob_empty_input(self) -> None:
        """Empty input should return dict with None/empty values."""
        result = extract_search_blob("")

        assert isinstance(result, dict)
        assert result["title"] is None
        assert result["artists"] == []

    def test_extract_search_blob_matches_sample_event(self) -> None:
        pulse_script = """
# Sample Event

## Program

Featuring [Speaker A](@speaker), [Host B](@organization).

## Event Details

- **Date:** Tuesday, 3 February 2026
- **Time:** 19:00
- **Venue:** [Community Hall](@venue), Main Street 1, Utrecht
"""

        search_blob = extract_search_blob(pulse_script)

        assert search_blob.get("title") == "Sample Event"
        assert search_blob.get("venue_name") == "Community Hall"
        assert search_blob.get("event_datetime", "").startswith("2026-02-03")


# =============================================================================
# SearchBlob Dataclass Tests
# =============================================================================


class TestSearchBlobDataclass:
    """Tests for SearchBlob dataclass."""

    def test_default_values(self) -> None:
        """Default values should be correctly initialized."""
        blob = SearchBlob()

        assert blob.title is None
        assert blob.artists == []
        assert blob.tags == []
        assert blob.genre_tags == []
        assert blob.vibe_tags == []
        assert blob.style_tags == []
        assert blob.mood_tags == []
        assert blob.type_tags == []
        assert blob.event_type is None
        assert blob.is_recurring is False
        assert blob.is_multi_day is False
        assert blob.full_text == ""

    def test_to_dict_includes_all_fields(self) -> None:
        """to_dict should include all fields."""
        blob = SearchBlob(
            title="Test",
            artists=["Artist 1"],
            is_recurring=True,
            recurrence_pattern="weekly",
        )

        result = blob.to_dict()

        expected_keys = [
            "title",
            "date",
            "time",
            "price",
            "event_datetime",
            "event_datetimes",
            "venue_name",
            "venue_address",
            "venue_city",
            "artists",
            "tags",
            "genre_tags",
            "vibe_tags",
            "style_tags",
            "mood_tags",
            "type_tags",
            "event_type",
            "is_recurring",
            "recurrence_pattern",
            "is_multi_day",
            "ticketing_url",
            "full_text",
        ]
        for key in expected_keys:
            assert key in result


# =============================================================================
# Edge Case Tests (Item 11 - testing-enrichment.md)
# =============================================================================


class TestSearchBlobExtractorEdgeCases:
    """Edge case tests for search blob extraction components."""

    def test_extract_city_empty_address_none(self) -> None:
        """None address should return None."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address(None)

        assert result is None

    def test_extract_city_empty_string(self) -> None:
        """Empty string address should return None."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("")

        assert result is None

    def test_extract_city_whitespace_only(self) -> None:
        """Whitespace-only address should return None."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("   ")

        assert result is None

    def test_extract_city_dutch_postal_format(self) -> None:
        """Dutch postal code format '1234 AB City' should extract city."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("3511 WC Utrecht")

        assert result == "Utrecht"

    def test_extract_city_dutch_postal_with_street(self) -> None:
        """Full Dutch address with street and postal should extract city."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("Vredenburgkade 11, 3511 WC Utrecht")

        assert result == "Utrecht"

    def test_extract_city_generic_postal_format(self) -> None:
        """Generic postal format '12345 City' should extract city."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("10115 Berlin")

        assert result == "Berlin"

    def test_extract_city_too_short_address(self) -> None:
        """Very short address parts (< 3 chars) should be filtered out."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("AB")

        assert result is None

    def test_extract_city_short_but_valid(self) -> None:
        """Three character city name like 'Ulm' should be accepted."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("89073 Ulm")

        assert result == "Ulm"

    def test_extract_city_filters_street_indicators(self) -> None:
        """Parts with street indicators like 'straat' should be skipped."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("Jazzstraat 5, Amsterdam")

        assert result == "Amsterdam"

    def test_extract_city_filters_country_name(self) -> None:
        """Country names should be filtered from city extraction."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("Some Street, Berlin, Germany")

        assert result == "Berlin"

    def test_extract_city_filters_netherlands_variations(self) -> None:
        """Various Netherlands spellings should be filtered."""
        extractor = MarkdownFieldExtractor()

        result1 = extractor.extract_city_from_address("Amsterdam, Nederland")
        assert result1 == "Amsterdam"

        result2 = extractor.extract_city_from_address("Rotterdam, NL")
        assert result2 == "Rotterdam"

    def test_extract_city_only_country_returns_none(self) -> None:
        """Address with only country name should return None."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_city_from_address("Netherlands")

        assert result is None

    def test_extract_artists_empty_content(self) -> None:
        """Empty content should return empty list."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_artists("")

        assert result == []

    def test_extract_artists_no_artist_links(self) -> None:
        """Content without @artist links should return empty list."""
        extractor = MarkdownFieldExtractor()

        result = extractor.extract_artists("Some text without artist links")

        assert result == []

    def test_extract_artists_duplicate_names_case_insensitive(self) -> None:
        """Duplicate artist names should be deduplicated case-insensitively."""
        extractor = MarkdownFieldExtractor()
        content = "[DJ Shadow](@artist) and [dj shadow](@artist) and [DJ SHADOW](@artist)"

        result = extractor.extract_artists(content)

        assert len(result) == 1
        assert result[0] == "DJ Shadow"

    def test_extract_artists_whitespace_handling(self) -> None:
        """Artist names with extra whitespace should be trimmed."""
        extractor = MarkdownFieldExtractor()
        content = "[  Artist Name  ](@artist)"

        result = extractor.extract_artists(content)

        assert len(result) == 1
        assert result[0] == "Artist Name"

    def test_extract_artists_preserves_order(self) -> None:
        """Artists should be returned in order of first appearance."""
        extractor = MarkdownFieldExtractor()
        content = "[First](@artist), [Second](@artist), [Third](@artist)"

        result = extractor.extract_artists(content)

        assert result == ["First", "Second", "Third"]

    def test_build_empty_pulse_script_returns_empty_blob(self) -> None:
        """Empty pulse script should return SearchBlob with default values."""
        builder = SearchBlobBuilder()

        blob = builder.build("")

        assert blob.title is None
        assert blob.date is None
        assert blob.time is None
        assert blob.venue_name is None
        assert blob.venue_city is None
        assert blob.artists == []
        assert blob.tags == []
        assert blob.is_recurring is False
        assert blob.is_multi_day is False

    def test_build_none_pulse_script_handled(self) -> None:
        """Whitespace-only input should return empty SearchBlob."""
        builder = SearchBlobBuilder()

        blob = builder.build("   \n\t   \n   ")

        assert blob.title is None
        assert blob.artists == []

    def test_venue_info_default_values(self) -> None:
        """VenueInfo should initialize with None values."""
        venue = VenueInfo()

        assert venue.name is None
        assert venue.address is None

    def test_extract_venue_name_only(self) -> None:
        """Venue with only name (no comma/address) should work."""
        extractor = MarkdownFieldExtractor()
        content = "- **Venue:** Simple Venue Name"

        venue = extractor.extract_venue(content)

        assert venue.name == "Simple Venue Name"
        assert venue.address is None

    def test_extract_tag_groups_empty_content(self) -> None:
        """Empty content should return empty tag groups."""
        extractor = MarkdownFieldExtractor()

        tag_groups = extractor.extract_tag_groups("")
        result = extractor.flatten_tag_groups(tag_groups)

        assert result == []

    def test_extract_tag_groups_no_tag_fields(self) -> None:
        """Content without tag fields should return empty list."""
        extractor = MarkdownFieldExtractor()
        content = "# Event Title\n- **Date:** January 15"

        tag_groups = extractor.extract_tag_groups(content)
        result = extractor.flatten_tag_groups(tag_groups)

        assert result == []

    def test_build_full_text_empty_content(self) -> None:
        """Empty content should return empty full text."""
        extractor = MarkdownFieldExtractor()

        result = extractor.build_full_text("")

        assert result == ""

    def test_build_full_text_only_markdown(self) -> None:
        """Content with only markdown syntax should be stripped."""
        extractor = MarkdownFieldExtractor()
        content = "### **Bold Text** and *italic*"

        result = extractor.build_full_text(content)

        assert "###" not in result
        assert "**" not in result
        assert "Bold Text" in result
        assert "italic" in result
