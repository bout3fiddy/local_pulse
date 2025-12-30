"""
Tests for apps/enrichment/utils/prompt_builder.py

Tests for:
- PromptBuilder class with static methods (Item 1 - Critical)
- VisionContext, EnrichmentData, TruncatedContent dataclasses (Item 15 - Low)
"""

import pytest

from apps.enrichment.utils.prompt_builder import (
    EnrichmentData,
    PromptBuilder,
    TruncatedContent,
    VisionContext,
)

# =============================================================================
# VisionContext Tests (Item 15)
# =============================================================================


class TestVisionContext:
    """Tests for VisionContext dataclass."""

    def test_vision_context_from_dict_complete(self) -> None:
        """All fields populated correctly from dict."""
        vision_dict = {
            "overall_theme": "Electronic Music Event",
            "event_type": "concert",
            "atmosphere_tags": ["energetic", "dark", "underground"],
            "genre_hints": ["techno", "house"],
            "movement_tags": ["dance", "rave"],
            "art_style_tags": ["neon", "futuristic"],
        }

        result = VisionContext.from_dict(vision_dict)

        assert result.overall_theme == "Electronic Music Event"
        assert result.event_type == "concert"
        assert result.atmosphere == "energetic, dark, underground"
        assert result.genre_hints == "techno, house"
        assert result.movement_tags == "dance, rave"
        assert result.art_style_tags == "neon, futuristic"

    def test_vision_context_from_dict_missing_fields(self) -> None:
        """Defaults applied for missing fields."""
        vision_dict: dict = {}

        result = VisionContext.from_dict(vision_dict)

        assert result.overall_theme == ""
        assert result.event_type == "general"
        assert result.atmosphere == ""
        assert result.genre_hints == ""
        assert result.movement_tags == ""
        assert result.art_style_tags == ""

    def test_vision_context_from_dict_partial_fields(self) -> None:
        """Partial fields populated with defaults for missing."""
        vision_dict = {
            "overall_theme": "Art Exhibition",
            "atmosphere_tags": ["calm"],
        }

        result = VisionContext.from_dict(vision_dict)

        assert result.overall_theme == "Art Exhibition"
        assert result.event_type == "general"
        assert result.atmosphere == "calm"
        assert result.genre_hints == ""

    def test_vision_context_is_frozen(self) -> None:
        """VisionContext is immutable (frozen dataclass)."""
        ctx = VisionContext(
            overall_theme="test",
            event_type="concert",
            atmosphere="",
            genre_hints="",
            movement_tags="",
            art_style_tags="",
        )

        with pytest.raises(AttributeError):
            ctx.overall_theme = "modified"  # type: ignore[misc]


# =============================================================================
# EnrichmentData Tests (Item 15)
# =============================================================================


class TestEnrichmentData:
    """Tests for EnrichmentData dataclass."""

    def test_enrichment_data_from_dict_all_sources(self) -> None:
        """All enrichment sources serialized correctly."""
        raw_results = {
            "spotify": {"artist": "DJ Test", "followers": 1000},
            "web_search": {"results": ["page1", "page2"]},
            "google_places": {"name": "Club Venue", "rating": 4.5},
        }

        result = EnrichmentData.from_dict(raw_results)

        assert '"artist": "DJ Test"' in result.spotify
        assert '"followers": 1000' in result.spotify
        assert '"results"' in result.web_search
        assert '"name": "Club Venue"' in result.google_places

    def test_enrichment_data_from_dict_empty_sources(self) -> None:
        """Empty sources return 'No data found'."""
        raw_results: dict = {}

        result = EnrichmentData.from_dict(raw_results)

        assert result.spotify == "No data found"
        assert result.web_search == "No data found"
        assert result.google_places == "No data found"

    def test_enrichment_data_from_dict_exa_fallback(self) -> None:
        """Web search falls back to exa if web_search is missing."""
        raw_results = {
            "exa": {"query": "test", "results": ["exa_result"]},
        }

        result = EnrichmentData.from_dict(raw_results)

        assert '"results": [\n    "exa_result"\n  ]' in result.web_search

    def test_enrichment_data_from_dict_google_cse_fallback(self) -> None:
        """Web search falls back to google_cse if others missing."""
        raw_results = {
            "google_cse": {"items": ["cse_item"]},
        }

        result = EnrichmentData.from_dict(raw_results)

        assert '"items"' in result.web_search

    def test_enrichment_data_is_frozen(self) -> None:
        """EnrichmentData is immutable (frozen dataclass)."""
        data = EnrichmentData(spotify="", web_search="", google_places="")

        with pytest.raises(AttributeError):
            data.spotify = "modified"  # type: ignore[misc]


# =============================================================================
# TruncatedContent Tests (Item 15)
# =============================================================================


class TestTruncatedContent:
    """Tests for TruncatedContent dataclass."""

    def test_truncated_content_from_raw_within_limits(self) -> None:
        """Content under limits is unchanged."""
        poster_text = "Short poster text"
        context_doc = "Short context document"

        result = TruncatedContent.from_raw(
            poster_text,
            context_doc,
            max_poster_chars=1000,
            max_context_chars=5000,
        )

        assert result.poster_text == poster_text
        assert result.context_document == context_doc

    def test_truncated_content_from_raw_truncates(self) -> None:
        """Content over limits is truncated."""
        poster_text = "A" * 100
        context_doc = "B" * 200

        result = TruncatedContent.from_raw(
            poster_text,
            context_doc,
            max_poster_chars=50,
            max_context_chars=75,
        )

        assert len(result.poster_text) == 50
        assert result.poster_text == "A" * 50
        assert len(result.context_document) == 75
        assert result.context_document == "B" * 75

    def test_truncated_content_from_raw_empty_strings(self) -> None:
        """Empty strings remain empty."""
        result = TruncatedContent.from_raw("", "", max_poster_chars=100, max_context_chars=100)

        assert result.poster_text == ""
        assert result.context_document == ""

    def test_truncated_content_from_raw_none_handling(self) -> None:
        """None values are handled gracefully (return empty string)."""
        # truncate_text handles None by returning ""
        result = TruncatedContent.from_raw(
            None,  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]
            max_poster_chars=100,
            max_context_chars=100,
        )

        assert result.poster_text == ""
        assert result.context_document == ""

    def test_truncated_content_uses_default_limits(self) -> None:
        """Default limits are applied when not specified."""
        # Create content that would be truncated with small limits but not defaults
        poster_text = "X" * 5000
        context_doc = "Y" * 25000

        result = TruncatedContent.from_raw(poster_text, context_doc)

        # Default MAX_POSTER_TEXT_CHARS = 10_000, so 5000 chars is not truncated
        assert len(result.poster_text) == 5000
        # Default MAX_CONTEXT_DOCUMENT_CHARS = 50_000, so 25000 chars is not truncated
        assert len(result.context_document) == 25000

    def test_truncated_content_is_frozen(self) -> None:
        """TruncatedContent is immutable (frozen dataclass)."""
        content = TruncatedContent(poster_text="test", context_document="test")

        with pytest.raises(AttributeError):
            content.poster_text = "modified"  # type: ignore[misc]


# =============================================================================
# PromptBuilder.build_section Tests (Item 1)
# =============================================================================


class TestPromptBuilderBuildSection:
    """Tests for PromptBuilder.build_section method."""

    def test_build_section_formats_header_and_fields(self) -> None:
        """Verify header and key-value formatting."""
        header = "TEST SECTION"
        fields = {
            "Field One": "Value One",
            "Field Two": "Value Two",
        }

        result = PromptBuilder.build_section(header, fields)

        expected = "TEST SECTION:\n- Field One: Value One\n- Field Two: Value Two"
        assert result == expected

    def test_build_section_single_field(self) -> None:
        """Single field formats correctly."""
        result = PromptBuilder.build_section("HEADER", {"Key": "Value"})

        assert result == "HEADER:\n- Key: Value"

    def test_build_section_empty_fields(self) -> None:
        """Empty fields dict produces header only."""
        result = PromptBuilder.build_section("HEADER", {})

        assert result == "HEADER:"

    def test_build_section_empty_values(self) -> None:
        """Empty string values are preserved."""
        fields = {"Name": "", "Type": "concert"}

        result = PromptBuilder.build_section("ENTITY", fields)

        assert "- Name: " in result
        assert "- Type: concert" in result


# =============================================================================
# PromptBuilder.build_vision_context_section Tests (Item 1)
# =============================================================================


class TestPromptBuilderBuildVisionContextSection:
    """Tests for PromptBuilder.build_vision_context_section method."""

    def test_build_vision_context_section_complete(self) -> None:
        """Test with full VisionContext."""
        ctx = VisionContext(
            overall_theme="Electronic Dance Party",
            event_type="concert",
            atmosphere="energetic, dark",
            genre_hints="techno, house",
            movement_tags="dance, rave",
            art_style_tags="neon, futuristic",
        )

        result = PromptBuilder.build_vision_context_section(ctx)

        assert "POSTER CONTEXT:" in result
        assert "- Overall Theme: Electronic Dance Party" in result
        assert "- Event Type: concert" in result
        assert "- Atmosphere: energetic, dark" in result
        assert "- Genre Hints: techno, house" in result
        assert "- Movement Tags: dance, rave" in result
        assert "- Art Style Tags: neon, futuristic" in result

    def test_build_vision_context_section_empty_fields(self) -> None:
        """Test with missing/empty fields."""
        ctx = VisionContext(
            overall_theme="",
            event_type="general",
            atmosphere="",
            genre_hints="",
            movement_tags="",
            art_style_tags="",
        )

        result = PromptBuilder.build_vision_context_section(ctx)

        assert "POSTER CONTEXT:" in result
        assert "- Overall Theme: " in result
        assert "- Event Type: general" in result


# =============================================================================
# PromptBuilder.build_content_sections Tests (Item 1)
# =============================================================================


class TestPromptBuilderBuildContentSections:
    """Tests for PromptBuilder.build_content_sections method."""

    def test_build_content_sections_with_content(self) -> None:
        """Test with populated content."""
        content = TruncatedContent(
            poster_text="OCR extracted text from poster",
            context_document="Scraped website content",
        )

        result = PromptBuilder.build_content_sections(content)

        assert "POSTER TEXT (OCR):" in result
        assert "OCR extracted text from poster" in result
        assert "CONTEXT DOCUMENT (scraped from user-provided URL):" in result
        assert "Scraped website content" in result

    def test_build_content_sections_handles_empty_content(self) -> None:
        """Test N/A fallback for empty poster_text."""
        content = TruncatedContent(poster_text="", context_document="")

        result = PromptBuilder.build_content_sections(content)

        assert "POSTER TEXT (OCR):" in result
        assert "N/A" in result

    def test_build_content_sections_empty_poster_only(self) -> None:
        """Empty poster text shows N/A, context document is preserved."""
        content = TruncatedContent(poster_text="", context_document="Some context")

        result = PromptBuilder.build_content_sections(content)

        lines = result.split("\n")
        # POSTER TEXT section should have N/A
        poster_section_idx = next(i for i, line in enumerate(lines) if "POSTER TEXT" in line)
        assert lines[poster_section_idx + 1] == "N/A"
        # Context should be present
        assert "Some context" in result


# =============================================================================
# PromptBuilder.build_entity_section Tests (Item 1)
# =============================================================================


class TestPromptBuilderBuildEntitySection:
    """Tests for PromptBuilder.build_entity_section method."""

    def test_build_entity_section_formats_correctly(self) -> None:
        """Verify entity name/type/confidence formatting."""
        result = PromptBuilder.build_entity_section(
            entity_name="DJ Shadow",
            entity_type="performer",
            confidence=0.95,
        )

        assert "ENTITY:" in result
        assert "- Name: DJ Shadow" in result
        assert "- Type: performer" in result
        assert "- Confidence: 0.95" in result

    def test_build_entity_section_low_confidence(self) -> None:
        """Low confidence value formats correctly."""
        result = PromptBuilder.build_entity_section(
            entity_name="Unknown Venue",
            entity_type="venue",
            confidence=0.3,
        )

        assert "- Confidence: 0.3" in result

    def test_build_entity_section_integer_confidence(self) -> None:
        """Integer confidence value is converted to string."""
        result = PromptBuilder.build_entity_section(
            entity_name="Test",
            entity_type="organizer",
            confidence=1.0,
        )

        assert "- Confidence: 1.0" in result


# =============================================================================
# PromptBuilder.build_enrichment_section Tests (Item 1)
# =============================================================================


class TestPromptBuilderBuildEnrichmentSection:
    """Tests for PromptBuilder.build_enrichment_section method."""

    def test_build_enrichment_section_all_sources(self) -> None:
        """Test Spotify, web search, Google Places data formatting."""
        data = EnrichmentData(
            spotify='{"artist": "Test Artist", "followers": 5000}',
            web_search='{"results": ["link1", "link2"]}',
            google_places='{"name": "Test Venue", "rating": 4.2}',
        )

        result = PromptBuilder.build_enrichment_section(data)

        assert "RAW ENRICHMENT RESULTS FROM DIFFERENT SOURCES:" in result
        assert "Spotify Data:" in result
        assert '{"artist": "Test Artist", "followers": 5000}' in result
        assert "Web Search Data:" in result
        assert '{"results": ["link1", "link2"]}' in result
        assert "Google Places Data:" in result
        assert '{"name": "Test Venue", "rating": 4.2}' in result

    def test_build_enrichment_section_no_data_placeholders(self) -> None:
        """No data found placeholders are preserved."""
        data = EnrichmentData(
            spotify="No data found",
            web_search="No data found",
            google_places="No data found",
        )

        result = PromptBuilder.build_enrichment_section(data)

        assert result.count("No data found") == 3


# =============================================================================
# PromptBuilder.build_event_context_section Tests (Item 1)
# =============================================================================


class TestPromptBuilderBuildEventContextSection:
    """Tests for PromptBuilder.build_event_context_section method."""

    def test_build_event_context_section_empty_events(self) -> None:
        """Test N/A fallback for empty events list."""
        result = PromptBuilder.build_event_context_section([])

        assert "EVENT CONTEXT:" in result
        assert "- Event Title: N/A" in result
        assert "- Event Description: N/A" in result
        assert "- Event Location: N/A" in result

    def test_build_event_context_section_extracts_first_event(self) -> None:
        """Verify first event extraction when multiple events provided."""
        events = [
            {
                "title": "First Event",
                "description": "First description",
                "location": "Venue A",
            },
            {
                "title": "Second Event",
                "description": "Second description",
                "location": "Venue B",
            },
        ]

        result = PromptBuilder.build_event_context_section(events)

        assert "EVENT CONTEXT:" in result
        assert "- Event Title: First Event" in result
        assert "- Event Description: First description" in result
        assert "- Event Location: Venue A" in result
        # Second event should NOT be present
        assert "Second Event" not in result

    def test_build_event_context_section_missing_fields(self) -> None:
        """Event with missing fields uses empty string defaults."""
        events = [{"title": "Partial Event"}]

        result = PromptBuilder.build_event_context_section(events)

        assert "- Event Title: Partial Event" in result
        assert "- Event Description: " in result
        assert "- Event Location: " in result

    def test_build_event_context_section_single_event(self) -> None:
        """Single event formats correctly."""
        events = [
            {
                "title": "Solo Event",
                "description": "A single event",
                "location": "Single Venue",
            }
        ]

        result = PromptBuilder.build_event_context_section(events)

        assert "- Event Title: Solo Event" in result
        assert "- Event Description: A single event" in result
        assert "- Event Location: Single Venue" in result
