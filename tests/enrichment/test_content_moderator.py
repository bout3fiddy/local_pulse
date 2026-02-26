"""
Test Suite for ContentModerator Service

Purpose:
    Tests the content moderation logic in ContentModerator, specifically:
    - Checking safe content
    - Detecting unsafe content with rejection reasons
    - ModerationResult dataclass construction

These tests focus on pure business logic (no external dependencies).
"""

import pytest

from local_pulse.pipeline.enrichment.services.content_moderator import ContentModerator, ModerationResult


class TestContentModeratorCheck:
    """Test content moderation check logic."""

    @pytest.fixture
    def moderator(self):
        """Create moderator instance."""
        return ContentModerator()

    def test_safe_content_passes(self, moderator):
        """Should return is_safe=True for safe content."""
        vision_result = {
            "poster_text": "Friday Night Concert",
            "entities": [{"name": "DJ Star", "entity_type": "performer"}],
            "moderation": {"is_safe": True},
        }

        result = moderator.check(vision_result)

        assert result.is_safe is True
        assert result.rejection_reason is None
        assert result.rejection_details is None

    def test_unsafe_content_rejected(self, moderator):
        """Should return is_safe=False with rejection details for unsafe content."""
        vision_result = {
            "poster_text": "Inappropriate Content",
            "moderation": {
                "is_safe": False,
                "rejection_reason": "inappropriate_content",
                "rejection_details": "Contains prohibited material",
            },
        }

        result = moderator.check(vision_result)

        assert result.is_safe is False
        assert result.rejection_reason == "inappropriate_content"
        assert result.rejection_details == "Contains prohibited material"

    def test_missing_moderation_defaults_to_safe(self, moderator):
        """Should default to safe when moderation key is missing."""
        vision_result = {
            "poster_text": "Regular Event",
            "entities": [],
        }

        result = moderator.check(vision_result)

        assert result.is_safe is True

    def test_empty_moderation_defaults_to_safe(self, moderator):
        """Should default to safe when moderation dict is empty."""
        vision_result = {
            "poster_text": "Normal Poster",
            "moderation": {},
        }

        result = moderator.check(vision_result)

        assert result.is_safe is True

    def test_explicit_is_safe_true(self, moderator):
        """Should recognize explicit is_safe=True."""
        vision_result = {
            "moderation": {
                "is_safe": True,
                "rejection_reason": "",
                "rejection_details": "",
            },
        }

        result = moderator.check(vision_result)

        assert result.is_safe is True

    def test_handles_various_rejection_reasons(self, moderator):
        """Should handle different rejection reasons."""
        rejection_scenarios = [
            ("not_event_poster", "Image is not an event poster"),
            ("copyrighted_content", "Contains copyrighted material"),
            ("spam", "Promotional spam detected"),
            ("low_quality", "Image quality too low for processing"),
        ]

        for reason, details in rejection_scenarios:
            vision_result = {
                "moderation": {
                    "is_safe": False,
                    "rejection_reason": reason,
                    "rejection_details": details,
                },
            }

            result = moderator.check(vision_result)

            assert result.is_safe is False
            assert result.rejection_reason == reason
            assert result.rejection_details == details


class TestModerationResult:
    """Test ModerationResult dataclass."""

    def test_safe_result_construction(self):
        """Should construct safe result correctly."""
        result = ModerationResult(is_safe=True)

        assert result.is_safe is True
        assert result.rejection_reason is None
        assert result.rejection_details is None

    def test_unsafe_result_construction(self):
        """Should construct unsafe result with details."""
        result = ModerationResult(
            is_safe=False,
            rejection_reason="test_reason",
            rejection_details="test details",
        )

        assert result.is_safe is False
        assert result.rejection_reason == "test_reason"
        assert result.rejection_details == "test details"

    def test_default_values(self):
        """Should have correct default values."""
        result = ModerationResult(is_safe=True)

        assert result.rejection_reason is None
        assert result.rejection_details is None
