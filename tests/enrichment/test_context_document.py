"""
Tests for context document building functionality.

Tests the context document building that creates
the single source of truth for enrichment operations.
"""

from local_pulse.pipeline.enrichment.context.context_document import (
    build_context_document,
)
from local_pulse.pipeline.enrichment.context.formatters import format_pricing


class TestBuildContextDocument:
    """Tests for build_context_document function."""

    def test_build_includes_all_sections(self) -> None:
        """All sections present when data is provided."""
        result = build_context_document(
            poster_text="Join us for a night of music!",
            vision_context={
                "event_type": "concert",
                "overall_theme": "Live Music Night",
                "atmosphere_tags": ["energetic", "vibrant"],
                "genre_hints": ["jazz", "blues"],
                "notable_clues": ["21+", "Cash only"],
            },
            events=[
                {
                    "title": "Jazz Night",
                    "event_datetime": "2024-03-15 20:00",
                    "location": "The Blue Note",
                    "description": "An evening of smooth jazz featuring local artists.",
                    "pricing": {"min": 15, "max": 25, "currency": "EUR"},
                }
            ],
            entities=[{"name": "John Doe", "entity_type": "musical_performer", "confidence": 0.95}],
            scraped_content="Event details from the venue website.",
            user_provided_urls=["https://example.com/event"],
            extra_context="Doors open at 7pm",
        )

        # Verify all sections are present
        assert "## EVENT SUMMARY" in result
        assert "## POSTER TEXT" in result
        assert "## USER-PROVIDED CONTEXT" in result
        assert "## EXTERNAL CONTEXT (from websites)" in result
        assert "## ENTITIES" in result
        assert "## NOTABLE CLUES" in result

        # Verify content
        assert "Join us for a night of music!" in result
        assert "Jazz Night" in result
        assert "John Doe" in result
        assert "21+" in result
        assert "Cash only" in result

    def test_build_event_summary_formats_correctly(self) -> None:
        """Event summary formatting includes all event details."""
        result = build_context_document(
            vision_context={
                "event_type": "concert",
                "overall_theme": "Rock Festival",
                "atmosphere_tags": ["loud", "exciting"],
                "genre_hints": ["rock", "metal"],
            },
            events=[
                {
                    "title": "Summer Rock Fest",
                    "datetime": "2024-07-20 18:00",
                    "location": "Central Park",
                    "schedule": ["18:00 - Opener", "20:00 - Main Act"],
                    "time_info": ["Doors 17:00", "End 23:00"],
                    "pricing": {"min": 50, "max": 100, "currency": "EUR"},
                    "description": "The biggest rock event of the summer!",
                }
            ],
            website_url="https://rockfest.com",
            ticketing_url="https://tickets.rockfest.com",
        )

        assert "## EVENT SUMMARY" in result
        assert "Theme: Rock Festival" in result
        assert "Event Type: concert" in result
        assert "Atmosphere: loud, exciting" in result
        assert "Genre: rock, metal" in result
        assert "Title: Summer Rock Fest" in result
        assert "Date/Time: 2024-07-20 18:00" in result
        assert "Location: Central Park" in result
        assert "Schedule: 18:00 - Opener, 20:00 - Main Act" in result
        assert "Time Details: Doors 17:00, End 23:00" in result
        assert "Website: https://rockfest.com" in result
        assert "Ticketing: https://tickets.rockfest.com" in result
        assert "Description: The biggest rock event of the summer!" in result

    def test_build_includes_headliner_marker(self) -> None:
        """Headliner should be tagged in event summary and entity list."""
        result = build_context_document(
            events=[{"title": "Showcase"}],
            entities=[
                {
                    "name": "Main Artist",
                    "entity_type": "musical_performer",
                    "importance_score": 0.9,
                    "confidence": 0.95,
                },
                {
                    "name": "Support Act",
                    "entity_type": "musical_performer",
                    "importance_score": 0.2,
                    "confidence": 0.8,
                },
            ],
        )

        assert "Headliner: Main Artist" in result
        assert "- Main Artist [HEADLINER]" in result

    def test_build_with_empty_inputs(self) -> None:
        """Handles empty/None inputs gracefully."""
        # All defaults/empty values
        result = build_context_document()

        # Should return empty or minimal document without errors
        assert isinstance(result, str)

        # Test with None values explicitly
        result_with_nones = build_context_document(
            poster_text="",
            vision_context=None,
            events=None,
            entities=None,
            scraped_content="",
            user_provided_urls=None,
            location_hint=None,
            extra_context=None,
            website_url=None,
            event_page_content="",
        )

        assert isinstance(result_with_nones, str)
        # Empty inputs should not produce sections
        assert "## POSTER TEXT" not in result_with_nones
        assert "## ENTITIES" not in result_with_nones

    def test_format_pricing_free_event(self) -> None:
        """Formats 'Free' correctly for free events."""
        pricing = {"free": True}
        result = format_pricing(pricing)

        assert result == "Free"

    def test_format_pricing_range(self) -> None:
        """Formats price range correctly."""
        # EUR currency
        pricing = {"min": 10, "max": 25, "currency": "EUR"}
        result = format_pricing(pricing)

        assert result == "€10 - €25"

        # With details
        pricing_with_details = {
            "min": 15,
            "max": 30,
            "currency": "EUR",
            "details": "VIP tickets available",
        }
        result_with_details = format_pricing(pricing_with_details)

        assert "€15 - €30" in result_with_details
        assert "VIP tickets available" in result_with_details

    def test_format_pricing_single_amount(self) -> None:
        """Formats single amount correctly."""
        pricing = {"amount": 20, "currency": "EUR"}
        result = format_pricing(pricing)

        assert result == "€20"

        # Test with only min price
        pricing_min_only = {"min": 15, "currency": "EUR"}
        result_min = format_pricing(pricing_min_only)

        assert result_min == "From €15"

        # Test with only max price
        pricing_max_only = {"max": 50, "currency": "EUR"}
        result_max = format_pricing(pricing_max_only)

        assert result_max == "Up to €50"

    def test_format_pricing_with_non_eur_currency(self) -> None:
        """Formats pricing with non-EUR currency correctly."""
        pricing = {"amount": 30, "currency": "USD"}
        result = format_pricing(pricing)

        assert result == "USD30"

    def test_format_pricing_empty_returns_empty(self) -> None:
        """Returns empty string for pricing with no price info."""
        pricing: dict[str, str] = {"currency": "EUR"}
        result = format_pricing(pricing)

        assert result == ""

    def test_build_entity_section_with_data(self) -> None:
        """Includes entity data in entity section."""
        result = build_context_document(
            entities=[
                {
                    "name": "DJ Shadow",
                    "entity_type": "musical_performer",
                    "confidence": 0.98,
                },
                {
                    "name": "Paradiso",
                    "entity_type": "venue",
                    "confidence": 0.95,
                },
            ],
        )

        assert "## ENTITIES" in result
        assert "DJ Shadow" in result
        assert "musical_performer" in result
        assert "Paradiso" in result
        assert "venue" in result

    def test_build_user_context_single_url(self) -> None:
        """User context formats single URL correctly."""
        result = build_context_document(
            user_provided_urls=["https://example.com/event"],
            location_hint="Berlin",
            extra_context="Bring ID",
            website_url="https://example.com/site",
        )

        assert "## USER-PROVIDED CONTEXT" in result
        assert "URL: https://example.com/event" in result
        assert "Location hint: Berlin" in result
        assert "Additional context: Bring ID" in result
        assert "Website URL: https://example.com/site" in result

    def test_build_user_context_multiple_urls(self) -> None:
        """User context formats multiple URLs correctly."""
        result = build_context_document(
            user_provided_urls=[
                "https://example.com/event1",
                "https://example.com/event2",
            ]
        )

        assert "## USER-PROVIDED CONTEXT" in result
        assert "URLs (2):" in result
        assert "- https://example.com/event1" in result
        assert "- https://example.com/event2" in result

    def test_build_notable_clues_formats_correctly(self) -> None:
        """Notable clues section formats as bullet list."""
        result = build_context_document(
            vision_context={
                "notable_clues": ["21+ only", "No refunds", "Outdoor event"],
            }
        )

        assert "## NOTABLE CLUES" in result
        assert "- 21+ only" in result
        assert "- No refunds" in result
        assert "- Outdoor event" in result

    def test_build_external_context_raw_content(self) -> None:
        """External context section includes raw scraped content."""
        result = build_context_document(scraped_content="This is scraped content from the venue website.")

        assert "## EXTERNAL CONTEXT (from websites)" in result
        assert "This is scraped content from the venue website." in result

    def test_build_event_page_content(self) -> None:
        """Event page content section is included."""
        result = build_context_document(
            event_page_content="Detailed event information from the event-specific page."
        )

        assert "## EVENT PAGE DETAILS" in result
        assert "Detailed event information" in result


class TestBuildContextDocumentFunction:
    """Tests for the build_context_document convenience function."""

    def test_build_context_document_creates_document(self) -> None:
        """Convenience function creates context document."""
        result = build_context_document(
            poster_text="Test poster text",
            events=[{"title": "Test Event"}],
        )

        assert "## POSTER TEXT" in result
        assert "Test poster text" in result
        assert "Test Event" in result

    def test_build_context_document_accepts_all_parameters(self) -> None:
        """Convenience function accepts all builder parameters."""
        result = build_context_document(
            poster_text="Poster",
            vision_context={"event_type": "concert"},
            events=[{"title": "Event"}],
            entities=[{"name": "Entity", "entity_type": "performer", "confidence": 0.9}],
            scraped_content="Scraped",
            user_provided_urls=["https://example.com"],
            location_hint="Amsterdam",
            extra_context="Extra",
            website_url="https://event.com",
            event_page_content="Page content",
        )

        assert isinstance(result, str)
        assert len(result) > 0


class TestContextDocumentHelpers:
    """Tests for helper methods (via public interface where applicable)."""

    def test_extract_raw_content_from_context_doc(self) -> None:
        """Extracts external content from existing context doc."""
        # Create a context doc with external content
        existing_doc = """## EVENT SUMMARY
Event details

## EXTERNAL CONTEXT (from websites)
FROM USER URL: https://example.com
Event information scraped from the website.

## ENTITIES
- Artist (performer)"""

        # Build with existing context doc as scraped content
        # The builder should extract and preserve the external content
        result = build_context_document(scraped_content=existing_doc)

        assert "FROM USER URL" in result or "EXTERNAL CONTEXT" in result
