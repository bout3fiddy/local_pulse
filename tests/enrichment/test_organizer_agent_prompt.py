"""Tests for src/local_pulse/pipeline/enrichment/prompts/vision_prompt.py."""

import re

from local_pulse.pipeline.enrichment.prompts.organizer_agent_prompt import build_organizer_agent_prompt
from local_pulse.shared.entity_types import EntityType

MIN_PROMPT_LENGTH = 100


class TestBuildVisionPrompt:
    """Tests for build_organizer_agent_prompt function."""

    def test_build_organizer_agent_prompt_basic(self) -> None:
        """Basic prompt without any context returns valid prompt structure."""
        # Arrange - no context parameters

        # Act
        result = build_organizer_agent_prompt()

        # Assert
        assert isinstance(result, str)
        assert len(result) > 0
        # Should contain key structural elements
        assert "You are an expert poster analyst" in result
        assert '"vision_context"' in result
        assert '"poster_text"' in result
        assert '"events"' in result
        assert '"entities"' in result
        assert '"moderation"' in result

    def test_build_organizer_agent_prompt_with_context_doc(self) -> None:
        """Prompt includes website context when context_doc is provided."""
        # Arrange
        context_doc = "This is a jazz concert at Tivoli venue featuring local artists."

        # Act
        result = build_organizer_agent_prompt(context_doc=context_doc)

        # Assert
        assert "ADDITIONAL CONTEXT" in result
        assert "CONTEXT DOCUMENT (full):" in result
        assert "jazz concert at Tivoli venue" in result

    def test_build_organizer_agent_prompt_with_context_doc_includes_full_content(self) -> None:
        """Context doc includes full content when provided."""
        # Arrange
        long_context = "A" * 3000  # Exceeds 2000 char limit

        # Act
        result = build_organizer_agent_prompt(context_doc=long_context)

        # Assert
        assert "CONTEXT DOCUMENT (full):" in result
        assert "A" * 3000 in result

    def test_build_organizer_agent_prompt_with_location_hint(self) -> None:
        """Prompt includes location hint when provided."""
        # Arrange
        location_hint = "Utrecht, Netherlands"

        # Act
        result = build_organizer_agent_prompt(location_hint=location_hint)

        # Assert
        assert "ADDITIONAL CONTEXT" in result
        assert "LOCATION HINT: Utrecht, Netherlands" in result

    def test_build_organizer_agent_prompt_with_extra_context(self) -> None:
        """Prompt includes extra context when provided."""
        # Arrange
        extra_context = "Event is part of a music festival"

        # Act
        result = build_organizer_agent_prompt(extra_context=extra_context)

        # Assert
        assert "ADDITIONAL CONTEXT" in result
        assert "EXTRA INFO: Event is part of a music festival" in result

    def test_build_organizer_agent_prompt_with_all_context_parts(self) -> None:
        """Prompt includes all context parts when all are provided."""
        # Arrange
        context_doc = "Website content here"
        location_hint = "Amsterdam"
        extra_context = "Additional info"

        # Act
        result = build_organizer_agent_prompt(
            context_doc=context_doc,
            location_hint=location_hint,
            extra_context=extra_context,
        )

        # Assert
        assert "CONTEXT DOCUMENT (full):" in result
        assert "Website content here" in result
        assert "LOCATION HINT: Amsterdam" in result
        assert "EXTRA INFO: Additional info" in result

    def test_build_organizer_agent_prompt_no_context_section_when_empty(self) -> None:
        """Prompt does not include dynamic context section when no context provided."""
        # Act
        result = build_organizer_agent_prompt(
            context_doc="",
            location_hint="",
            extra_context="",
        )

        # Assert - check the dynamic context section header is not present
        # "ADDITIONAL CONTEXT (use ALL of this to improve accuracy):" is only added when context is provided
        assert "ADDITIONAL CONTEXT (use ALL of this to improve accuracy):" not in result
        assert "CONTEXT DOCUMENT (full):" not in result
        assert "LOCATION HINT:" not in result
        assert "EXTRA INFO:" not in result

    def test_build_organizer_agent_prompt_with_existing_event_types(self) -> None:
        """Prompt includes custom existing event types."""
        # Arrange
        existing_types = ["concert", "festival", "workshop", "exhibition"]

        # Act
        result = build_organizer_agent_prompt(existing_event_types=existing_types)

        # Assert
        assert "EXISTING TYPES (prefer these):" in result
        # Types should be sorted alphabetically
        assert "concert, exhibition, festival, workshop" in result

    def test_build_organizer_agent_prompt_default_event_types_when_none(self) -> None:
        """Prompt uses default event types when existing_event_types is None."""
        # Arrange/Act - call without existing_event_types (defaults to None)
        result = build_organizer_agent_prompt()

        # Assert
        assert "EXISTING TYPES (prefer these):" in result
        assert "music, art, activism, educational, general" in result

    def test_build_organizer_agent_prompt_default_event_types_when_empty_list(self) -> None:
        """Prompt uses default event types when existing_event_types is empty list."""
        # Arrange
        existing_types: list[str] = []

        # Act
        result = build_organizer_agent_prompt(existing_event_types=existing_types)

        # Assert
        assert "EXISTING TYPES (prefer these):" in result
        assert "music, art, activism, educational, general" in result

    def test_build_organizer_agent_prompt_date_injection(self) -> None:
        """Prompt includes provided current date."""
        # Arrange
        test_date = "Wednesday, December 25, 2024"

        # Act
        result = build_organizer_agent_prompt(current_date=test_date)

        # Assert
        assert "CURRENT DATE: Wednesday, December 25, 2024" in result
        # Date should also appear in year detection rules
        assert f"Today's date: {test_date}" in result

    def test_build_organizer_agent_prompt_auto_date_when_not_provided(self) -> None:
        """Prompt auto-generates current date when not provided."""
        # Arrange
        expected_date_pattern = r"CURRENT DATE: \w+, \w+ \d{1,2}, \d{4}"

        # Act
        result = build_organizer_agent_prompt(current_date="")

        # Assert
        assert re.search(expected_date_pattern, result) is not None

    def test_build_organizer_agent_prompt_generates_date_when_empty(self) -> None:
        """Prompt generates a date in the expected format when current_date is empty."""
        # Act
        result = build_organizer_agent_prompt(current_date="")

        # Assert - date should be in format "DayName, Month Day, Year"
        date_pattern = r"CURRENT DATE: \w+, \w+ \d{1,2}, \d{4}"
        match = re.search(date_pattern, result)
        assert match is not None, "Date should be auto-generated in correct format"
        # Verify the same date appears in the year detection section
        generated_date = match.group().replace("CURRENT DATE: ", "")
        assert f"Today's date: {generated_date}" in result

    def test_build_organizer_agent_prompt_entity_types_list(self) -> None:
        """Prompt includes all valid entity types from EntityType enum."""
        # Arrange
        expected_types = [
            EntityType.MUSICAL_PERFORMER.value,
            EntityType.PERFORMER.value,
            EntityType.VENUE.value,
            EntityType.ORGANIZATION.value,
            EntityType.EVENT.value,
        ]

        # Act
        result = build_organizer_agent_prompt()

        # Assert
        # Entity types should appear in the prompt for entity_type field
        for entity_type in expected_types:
            assert entity_type in result

        # Should have the instruction about entity_type being one of the types
        assert "entity_type" in result
        assert "MUST be one of:" in result

    def test_build_organizer_agent_prompt_contains_json_schema(self) -> None:
        """Prompt contains expected JSON schema structure."""
        # Arrange/Act
        result = build_organizer_agent_prompt()

        # Assert - check key JSON fields are documented
        expected_fields = [
            '"overall_theme"',
            '"event_type"',
            '"visual_style"',
            '"atmosphere_tags"',
            '"genre_hints"',
            '"datetime"',
            '"location"',
            '"performers"',
            '"pricing"',
            '"entity_type"',
            '"confidence"',
            '"importance_score"',
            '"search_query"',
            '"known_urls"',
            '"is_safe"',
        ]
        for field in expected_fields:
            assert field in result, f"Expected field {field} not found in prompt"

    def test_build_organizer_agent_prompt_contains_critical_rules(self) -> None:
        """Prompt contains critical extraction rules."""
        # Arrange/Act
        result = build_organizer_agent_prompt()

        # Assert - check for important rule sections
        assert "CRITICAL DATE/TIME EXTRACTION RULES" in result
        assert "RECURRING EVENT DETECTION" in result
        assert "CRITICAL PRICING EXTRACTION RULES" in result
        assert "IMPORTANCE SCORING" in result
        assert "CRITICAL TITLE GENERATION RULES" in result
        assert "VENUE EXTRACTION PRIORITY" in result
        assert "CONTENT MODERATION" in result

    def test_build_organizer_agent_prompt_returns_string(self) -> None:
        """Function always returns a string."""
        # Test with various inputs
        test_cases = [
            {},
            {"context_doc": "test"},
            {"location_hint": "test"},
            {"extra_context": "test"},
            {"current_date": "test"},
            {"existing_event_types": ["type1"]},
            {
                "context_doc": "doc",
                "location_hint": "loc",
                "extra_context": "extra",
                "current_date": "date",
                "existing_event_types": ["type"],
            },
        ]

        for kwargs in test_cases:
            result = build_organizer_agent_prompt(**kwargs)
            assert isinstance(result, str)
            assert len(result) > MIN_PROMPT_LENGTH


class TestBuildVisionPromptEdgeCases:
    """Edge case tests for build_organizer_agent_prompt."""

    def test_build_organizer_agent_prompt_with_special_characters_in_context(self) -> None:
        """Prompt handles special characters in context without breaking."""
        # Arrange
        context_doc = 'Special chars: "quotes", {braces}, [brackets], <tags>'
        location_hint = "Café München"
        extra_context = "Price: €50 / $60"

        # Act
        result = build_organizer_agent_prompt(
            context_doc=context_doc,
            location_hint=location_hint,
            extra_context=extra_context,
        )

        # Assert - special chars should be preserved
        assert '"quotes"' in result
        assert "{braces}" in result
        assert "Café München" in result
        assert "€50" in result

    def test_build_organizer_agent_prompt_with_newlines_in_context(self) -> None:
        """Prompt handles newlines in context."""
        # Arrange
        context_doc = "Line 1\nLine 2\nLine 3"

        # Act
        result = build_organizer_agent_prompt(context_doc=context_doc)

        # Assert
        assert "Line 1" in result
        assert "Line 2" in result
        assert "Line 3" in result

    def test_build_organizer_agent_prompt_with_unicode_content(self) -> None:
        """Prompt handles unicode content correctly."""
        # Arrange
        context_doc = "日本語テスト 한국어 中文 العربية"
        location_hint = "東京"

        # Act
        result = build_organizer_agent_prompt(
            context_doc=context_doc,
            location_hint=location_hint,
        )

        # Assert
        assert "日本語テスト" in result
        assert "東京" in result
