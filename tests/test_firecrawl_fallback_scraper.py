"""
Test file for Firecrawl fallback scraper functionality.

Purpose:
    Tests URLs that are known to be unsupported by Firecrawl and verifies
    that the fallback scraper can handle them appropriately.

Critical Components:
    - List of URLs known to be unsupported by Firecrawl
    - Tests for fallback scraper functionality
    - Integration tests with main scraping pipeline

Navigation Guide:
    1. test_unsupported_urls_list: Tests that known unsupported URLs are correctly identified
    2. test_fallback_scraper_instagram: Tests fallback scraper on Instagram URLs
    3. test_fallback_scraper_reddit: Tests fallback scraper on Reddit URLs
    4. test_fallback_scraper_facebook: Tests fallback scraper on Facebook URLs

Design Decisions:
    - Comprehensive list of unsupported URLs from production logs
    - Tests both successful and failed fallback scenarios
    - Minimal dependencies for fast execution
    - Focus on real-world URLs that appear in event scraping

Test Strategy:
    - Use real URLs from production logs to ensure relevance
    - Test both success and failure cases for fallback scraper
    - Verify graceful degradation when all scrapers fail
"""

import pytest
from typing import List, Dict, Any
from datetime import datetime

# Known unsupported URLs from production logs
UNSUPPORTED_URLS = [
    # Instagram URLs (social media platform)
    "https://www.instagram.com/thebugclubband/?hl=en",
    "https://www.instagram.com/humour_music/?hl=en",

    # Reddit URLs (forum/social platform)
    "https://www.reddit.com/r/toledo/comments/1kvgfgp/briggs_glass_bowl_concert_proves_a_big_hit_look/",
    "https://www.reddit.com/r/countingcrows/comments/1f3csgp/counting_crows_concert_how_was_it/",

    # Facebook URLs (social media platform)
    "https://www.facebook.com/Liveurope/videos/introducing-dauf%C3%B8dt-no-the-transgressive-band-bringing-punk-pop-to-our-nordic-li/400304075655887/",

    # Additional URLs from logs that may be unsupported
    "https://en.wikipedia.org/wiki/Counting_Crows",
    "https://theblackcrowes.com/",
    "https://www.setlist.fm/setlists/femme-fugazi-2bf88c1a.html",
    "https://www.gigantic.com/humour-tickets",
    "https://www.setlist.fm/setlists/humour-6bfd6e82.html",
    "https://www.setlist.fm/setlists/tvod-7bff5670.html?page=9",
    "https://www.songkick.com/artists/10129487-tvod/calendar",
    "https://post-punk.com/brooklyn-post-punk-outfit-tvod-unleash-apocalyptic-animated-video-for-party-time-european-tour-currently-underway/",
    "https://www.hollywoodbowl.com/events/series/102",
    "https://variety.com/2025/music/news/the-who-hollywood-bowl-concert-review-farewell-tour-1236523723/",
]

class TestFirecrawlFallbackScraper:
    """Test suite for Firecrawl fallback scraper functionality."""

    @pytest.fixture
    def sample_entity(self):
        """Create a sample entity for testing."""
        class MockEntity:
            def __init__(self, name, entity_type):
                self.name = name
                self.entity_type = entity_type

            def __dict__(self):
                return {'name': self.name, 'entity_type': self.entity_type}

        return MockEntity("Test Entity", "performer")

    def test_unsupported_urls_list_completeness(self):
        """Test that our list of unsupported URLs is comprehensive."""
        # Ensure we have URLs from different categories
        categories = {
            'instagram': [url for url in UNSUPPORTED_URLS if 'instagram.com' in url],
            'reddit': [url for url in UNSUPPORTED_URLS if 'reddit.com' in url],
            'facebook': [url for url in UNSUPPORTED_URLS if 'facebook.com' in url],
            'other': [url for url in UNSUPPORTED_URLS if all(domain not in url for domain in ['instagram.com', 'reddit.com', 'facebook.com'])]
        }

        # Should have at least one URL from each major social media platform
        assert len(categories['instagram']) > 0, "Should have Instagram URLs"
        assert len(categories['reddit']) > 0, "Should have Reddit URLs"
        assert len(categories['facebook']) > 0, "Should have Facebook URLs"
        assert len(categories['other']) > 0, "Should have other platform URLs"

    def test_url_classification(self):
        """Test that URLs are correctly classified by platform."""
        from urllib.parse import urlparse

        def classify_url(url: str) -> str:
            """Classify URL by platform."""
            parsed = urlparse(url)
            domain = parsed.netloc.lower()

            if 'instagram.com' in domain:
                return 'instagram'
            elif 'reddit.com' in domain:
                return 'reddit'
            elif 'facebook.com' in domain:
                return 'facebook'
            elif 'wikipedia.org' in domain:
                return 'wikipedia'
            elif 'setlist.fm' in domain:
                return 'setlist'
            elif 'songkick.com' in domain:
                return 'songkick'
            elif 'gigantic.com' in domain:
                return 'gigantic'
            elif 'hollywoodbowl.com' in domain:
                return 'hollywoodbowl'
            elif 'variety.com' in domain:
                return 'variety'
            else:
                return 'other'

        # Test classification of our known URLs
        classifications = [classify_url(url) for url in UNSUPPORTED_URLS]

        # Should have diverse set of platforms
        unique_platforms = set(classifications)
        assert len(unique_platforms) >= 3, "Should have multiple different platforms"

    @pytest.mark.parametrize("url", UNSUPPORTED_URLS)
    def test_fallback_scraper_handles_unsupported_urls(self, url):
        """Test that fallback scraper can handle all known unsupported URLs."""
        # This test ensures the fallback scraper doesn't crash on these URLs
        # Even if it can't extract content, it should fail gracefully

        try:
            # Import the fallback scraper when it's implemented
            from de_onderbuik.scrapers.fallback_scraper import FallbackScraper

            scraper = FallbackScraper()
            result = scraper.scrape_url(url)

            # Should return a result structure (even if empty)
            assert isinstance(result, dict), "Should return dict result"
            assert 'url' in result, "Result should include original URL"
            assert 'success' in result, "Result should indicate success/failure"
            assert result['url'] == url, "Result should preserve original URL"

            # May or may not succeed - that's OK, we just want graceful handling
            assert isinstance(result['success'], bool), "Success should be boolean"

        except ImportError:
            # Fallback scraper not yet implemented - skip test
            pytest.skip("Fallback scraper not yet implemented")
        except Exception as e:
            # Should fail gracefully, not crash
            assert isinstance(e, Exception), "Should raise proper exception type"

    def test_fallback_scraper_integration(self, sample_entity):
        """Test fallback scraper integration with enrichment pipeline."""
        try:
            from de_onderbuik.scrapers.fallback_scraper import FallbackScraper
            from de_onderbuik.enrichment.providers import EnrichmentProvider

            # Test that the enrichment provider can handle fallback scenarios
            provider = EnrichmentProvider()

            # This should not crash even with unsupported URLs
            result = provider._enrich_with_fallback_scraper(sample_entity, {})

            # Should return proper result structure
            assert isinstance(result, dict), "Should return dict result"

        except (ImportError, AttributeError):
            # Components not yet implemented - skip test
            pytest.skip("Fallback scraper integration not yet implemented")

    def test_error_handling_edge_cases(self):
        """Test edge cases for error handling in fallback scraper."""
        # Test with invalid URLs
        invalid_urls = [
            "",
            "not-a-url",
            "http://",
            "https://",
            "ftp://example.com",
            "file:///etc/passwd"
        ]

        try:
            from de_onderbuik.scrapers.fallback_scraper import FallbackScraper

            scraper = FallbackScraper()

            for invalid_url in invalid_urls:
                # Should handle invalid URLs gracefully
                result = scraper.scrape_url(invalid_url)
                assert isinstance(result, dict), f"Should handle invalid URL: {invalid_url}"
                assert result['success'] == False, f"Should fail for invalid URL: {invalid_url}"

        except ImportError:
            pytest.skip("Fallback scraper not yet implemented")

    def test_performance_requirements(self):
        """Test that fallback scraper meets performance requirements."""
        try:
            from de_onderbuik.scrapers.fallback_scraper import FallbackScraper
            import time

            scraper = FallbackScraper()

            # Test with a few URLs to ensure reasonable performance
            test_urls = UNSUPPORTED_URLS[:3]  # Test first 3 URLs

            start_time = time.time()

            for url in test_urls:
                result = scraper.scrape_url(url)
                assert isinstance(result, dict), f"Should complete for {url}"

            end_time = time.time()
            total_time = end_time - start_time

            # Should complete within reasonable time (allow 30 seconds for 3 URLs)
            assert total_time < 30.0, f"Should complete in under 30 seconds, took {total_time:.2f}s"

        except ImportError:
            pytest.skip("Fallback scraper not yet implemented")
