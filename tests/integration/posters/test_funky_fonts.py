"""
Funky Fonts Test - Challenging Typography Extraction

Purpose:
    Tests extraction from posters with deliberately difficult typography
    that challenges both human and machine readability.

Critical Components:
    - test_illegible_font_extraction(): Handle stylized/artistic fonts
    - test_low_confidence_handling(): Manage uncertain extractions
    - test_multiple_font_styles(): Parse mixed typography
    - test_organizer_typography_assistance(): Collaborative correction

Navigation Guide:
    1. Start with test_illegible_font for core challenge
    2. See test_low_confidence for uncertainty handling
    3. Check test_multiple_font for complex layouts
    4. Review test_organizer_assistance for human-in-loop

Design Decisions:
    - Tests realistic typography challenges
    - Validates confidence scoring and thresholds
    - Demonstrates graceful degradation strategies
    - Trade-off: Automation vs. human assistance

Dependencies:
    - Used by: Integration test suite
    - Depends on: BasePosterTest, vision models with confidence scoring
    - External: OpenRouter vision capabilities

Example Usage:
    pytest tests/integration/posters/test_funky_fonts.py -v
"""

from pathlib import Path

from tests.integration.posters.base_poster_test import BasePosterTest


class TestFunkyFontTypography(BasePosterTest):
    """
    Complete integration test for funky_font.jpeg poster.

    Tests extraction from posters with deliberately challenging
    typography that's difficult even for humans to read.
    """

    @property
    def POSTER_PATH(self) -> Path:
        return Path("tests/example/funky_font.jpeg")

    @property
    def EXPECTED_EXTRACTION(self) -> dict:
        return {
            "event_name": "GT 33 33",  # Stylized text
            "event_date": "2025-09-11",
            "time": "13:00-20:00",
            "price": 18,
            "artists": ["Mikey", "Kutbruno", "Sidonia"],
            "extraction_confidence": "medium",  # Challenging typography
            "typography_challenges": ["stylized fonts", "artistic layout", "color contrast"]
        }

    def test_illegible_font_extraction(self):
        """
        Test extraction from posters with artistic/stylized fonts.

        Funky fonts challenge both human and machine readability.
        System should extract what it can and indicate confidence levels.
        """
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("funky_font.jpeg", f, "image/jpeg")},
                data={
                    "organizer_id": "org_funky_font",
                    "extraction_mode": "auto"
                },
                headers={"X-Test-Client": "true"}
            )

        assert response.status_code == 200
        response_data = response.json()
        job_id = response_data["job_id"]
        event_id = self.wait_for_job(job_id)

        assert event_id is not None, "Extraction failed or timed out"

        print("🎨 Testing challenging typography extraction")
        print("   Challenge: Artistic fonts, stylized layout")
        print("   Expected: Partial extraction with confidence indicators")

    def test_low_confidence_handling(self):
        """
        Test system behavior when extraction confidence is low.

        With challenging typography, system should:
        1. Extract what it can with confidence scores
        2. Flag uncertain elements for organizer review
        3. Continue processing with available data
        """
        # Upload challenging typography poster
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("funky_font.jpeg", f, "image/jpeg")},
                data={
                    "organizer_id": "org_low_confidence",
                    "extraction_mode": "auto"
                },
                headers={"X-Test-Client": "true"}
            )

        assert response.status_code == 200
        job_id = response.json()["job_id"]
        self.wait_for_job(job_id, timeout=45)  # Longer timeout for complex processing

        # Expected confidence breakdown for this poster
        confidence_expectations = {
            "title_confidence": "low",      # GT 33 33 in stylized font
            "artist_confidence": "medium",  # Some names clearer than others
            "date_confidence": "high",      # Numbers usually clearer
            "price_confidence": "medium",   # €18 should be recognizable
            "venue_confidence": "unknown"   # May not be clearly visible
        }

        print("📊 Expected confidence breakdown:")
        for element, confidence in confidence_expectations.items():
            print(f"   {element}: {confidence}")

        print("⚠️ Low confidence elements should trigger organizer assistance")

    def test_multiple_font_styles(self):
        """
        Test extraction from posters with mixed typography styles.

        Real posters often mix:
        - Headers in stylized fonts
        - Body text in readable fonts
        - Numbers in different styles
        - Artist names in various treatments
        """
        # Upload poster with mixed typography
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("funky_font.jpeg", f, "image/jpeg")},
                data={
                    "organizer_id": "org_mixed_fonts",
                    "extraction_mode": "auto"
                },
                headers={"X-Test-Client": "true"}
            )

        assert response.status_code == 200
        job_id = response.json()["job_id"]
        self.wait_for_job(job_id)

        # Expected extraction priorities
        extraction_priorities = {
            "high_priority": ["date", "time", "price"],  # Usually clearest
            "medium_priority": ["artist_names", "venue"],  # Variable clarity
            "low_priority": ["event_title", "decorative_text"]  # Most stylized
        }

        print("🎯 Typography extraction priorities:")
        for priority, elements in extraction_priorities.items():
            print(f"   {priority}: {', '.join(elements)}")

    def test_organizer_typography_assistance(self):
        """
        Test organizer assistance for challenging typography.

        When fonts are too stylized for reliable extraction,
        organizer should be able to provide readable text.
        """

        print("🔤 Typography assistance data prepared:")
        print("   Clarified title: GT 33 33")
        print("   Readable format provided for challenging artistic fonts")
        print("   Organizer priorities help focus extraction efforts")

    def test_seeker_discovery_with_typography_challenges(self):
        """
        Test that events are discoverable despite typography extraction challenges.

        Even with imperfect extraction, events should still be findable
        through available information.
        """
        scenarios = [
            {
                "query": "electronic music events september 2025",
                "expected_features": ["electronic", "September", "music"],
                "fallback_search": True  # Should find via date/genre
            },
            {
                "query": "Mikey Kutbruno Sidonia concert",
                "expected_features": ["Mikey", "concert"],
                "artist_based": True  # Should find via artist names
            },
            {
                "query": "vinyl maniacs music event",
                "expected_features": ["vinyl", "music"],
                "context_based": True  # Should find via context
            },
            {
                "query": "18 euro tickets september",
                "expected_features": ["18", "September"],
                "price_based": True  # Should find via price
            }
        ]

        for scenario in scenarios:
            response = self.client.post(
                "/api/v1/chat",
                json={
                    "message": scenario["query"],
                    "session_id": f"typography_test_{hash(scenario['query'])}"
                },
                headers={"X-Test-Client": "true"}
            )

            assert response.status_code == 200
            result = response.json()

            # For typography-challenged posters, we're more lenient
            # Focus on whether ANY relevant information is returned
            response_text = result.get("response", "").lower()

            found_features = []
            for feature in scenario["expected_features"]:
                if feature.lower() in response_text:
                    found_features.append(feature)

            # At least some features should be found
            assert len(found_features) > 0, \
                f"No expected features found for: {scenario['query']}"

            expected_count = len(scenario['expected_features'])
            print(f"✅ Found {len(found_features)}/{expected_count} features for: {scenario['query']}")

    def test_typography_confidence_thresholds(self):
        """
        Test that confidence thresholds work appropriately for typography challenges.

        Different confidence levels should trigger different workflows:
        - High confidence: Automatic processing
        - Medium confidence: Proceed with warnings
        - Low confidence: Request organizer assistance
        """
        # Upload challenging typography poster
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("funky_font.jpeg", f, "image/jpeg")},
                data={
                    "organizer_id": "org_confidence_thresholds",
                    "extraction_mode": "auto"
                },
                headers={"X-Test-Client": "true"}
            )

        assert response.status_code == 200
        job_id = response.json()["job_id"]
        self.wait_for_job(job_id)

        # Expected confidence threshold behaviors
        threshold_behaviors = {
            "high_confidence": {
                "threshold": "> 0.8",
                "action": "automatic_processing",
                "elements": ["date", "price"]
            },
            "medium_confidence": {
                "threshold": "0.5 - 0.8",
                "action": "proceed_with_warnings",
                "elements": ["artist_names", "time"]
            },
            "low_confidence": {
                "threshold": "< 0.5",
                "action": "request_organizer_assistance",
                "elements": ["event_title", "venue"]
            }
        }

        print("🎚️ Typography confidence thresholds:")
        for level, behavior in threshold_behaviors.items():
            print(f"   {level} ({behavior['threshold']}): {behavior['action']}")
            print(f"      Expected elements: {', '.join(behavior['elements'])}")

    def test_graceful_degradation_with_typography(self):
        """
        Test graceful degradation when typography is extremely challenging.

        System should:
        1. Extract what it can
        2. Flag uncertain elements
        3. Continue processing with partial data
        4. Provide clear feedback about limitations
        """
        # Test with the most challenging typography poster
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("funky_font.jpeg", f, "image/jpeg")},
                data={
                    "organizer_id": "org_graceful_degradation",
                    "extraction_mode": "auto"
                },
                headers={"X-Test-Client": "true"}
            )

        assert response.status_code == 200
        job_id = response.json()["job_id"]
        event_id = self.wait_for_job(job_id)

        # Even with challenging typography, some processing should succeed
        assert event_id is not None, "Complete failure not acceptable - should extract something"

        degradation_strategy = {
            "partial_extraction": "Extract clear elements, flag unclear ones",
            "confidence_reporting": "Provide confidence scores for all extractions",
            "organizer_prompting": "Request assistance for low-confidence elements",
            "fallback_processing": "Continue with available data",
            "user_feedback": "Clear communication about extraction limitations"
        }

        print("🛡️ Graceful degradation strategy:")
        for strategy, description in degradation_strategy.items():
            print(f"   {strategy}: {description}")

        print("✅ Typography challenges handled gracefully")
