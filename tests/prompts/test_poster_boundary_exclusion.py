"""
Integration Test: Poster Boundary Exclusion

Purpose:
    Test that the vision model prompts correctly exclude text outside poster boundaries
    using the actual problematic image that contains external content.

Critical Components:
    - Tests complete pipeline with real image containing external text
    - Validates that external content (TEATRO KABUL, fundraiser) is NOT included
    - Ensures only poster content is extracted and processed

Design Decisions:
    - Uses actual problematic image: 6ED769E0-13AC-4886-A597-6F79995BD05E.JPG
    - Tests complete extraction and enrichment pipeline
    - Validates exclusion of known external content
    - Simple, focused test with clear pass/fail criteria
"""

import pytest
from typing import List


class TestPosterBoundaryExclusion:
    """
    Integration test to verify that vision model excludes external content.
    """

    def test_external_content_excluded_from_poster(self):
        """Test that external text (TEATRO KABUL, fundraiser) is excluded from poster analysis."""
        from de_onderbuik.scrapers.extract import Extractor

        # Use the specific image that contains external content
        test_image = "images/6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"

        # Initialize extractor
        extractor = Extractor()

        # Run complete pipeline
        result = extractor.extract_and_enrich(
            test_image,
            max_entities=5,
            display_progress=False
        )

        # External content that should NOT appear in results
        external_terms = [
            "teatro kabul",
            "a gogo",
            "palastine fundraiser",
            "fundraiser",
            "teatro",
            "kabul"
        ]

        result_lower = result.lower()

        # Verify external content is excluded
        found_external_terms = [
            term for term in external_terms
            if term in result_lower
        ]

        assert len(found_external_terms) == 0, \
            f"External content found in results: {found_external_terms}. " \
            f"These should be excluded from poster analysis."

        # Verify that we still get meaningful poster content
        assert len(result) > 100, "Should extract meaningful poster content"

        # Verify we have some event-related content
        event_indicators = [
            "event", "poster", "festival", "music",
            "date", "time", "venue", "location"
        ]

        found_indicators = [
            indicator for indicator in event_indicators
            if indicator in result_lower
        ]

        assert len(found_indicators) > 0, \
            "Should contain some event-related content from the poster"

    def test_vision_context_excludes_external_references(self):
        """Test that vision analysis context doesn't reference external content."""
        from de_onderbuik.scrapers.extract import Extractor

        test_image = "images/6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
        extractor = Extractor()

        # Get just the vision context
        vision_context = extractor._analyze_poster_with_vision(
            test_image, display_progress=False
        )

        context_lower = vision_context.lower()

        # External terms that should not appear in vision context
        external_terms = [
            "teatro kabul",
            "a gogo",
            "palastine fundraiser",
            "teatro",
            "kabul"
        ]

        found_terms = [
            term for term in external_terms
            if term in context_lower
        ]

        assert len(found_terms) == 0, \
            f"Vision context should not reference external content: {found_terms}"

    def test_ocr_excludes_external_text(self):
        """Test that OCR extraction excludes external text."""
        from de_onderbuik.scrapers.extract import Extractor

        test_image = "images/6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
        extractor = Extractor()

        # Get OCR result with context awareness
        vision_context = extractor._analyze_poster_with_vision(
            test_image, display_progress=False
        )

        ocr_result = extractor._extract_text_with_context(
            test_image, vision_context, display_progress=False
        )

        ocr_lower = ocr_result.lower()

        # External terms that should not appear in OCR
        external_terms = [
            "teatro kabul",
            "a gogo",
            "palastine fundraiser",
            "fundraiser"
        ]

        found_terms = [
            term for term in external_terms
            if term in ocr_lower
        ]

        assert len(found_terms) == 0, \
            f"OCR should not extract external text: {found_terms}"
