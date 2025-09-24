"""
Social Media Enrichment Provider Tests - Comprehensive Testing Suite

Purpose:
    Tests the SocialMediaEnrichmentProvider functionality for finding social media
    links and profiles for entities using Tavily web search. Ensures proper
    detection of Instagram, Facebook, Twitter, TikTok, and other social platforms.

Critical Components:
    - SocialMediaEnrichmentProvider: Main provider under test
    - TavilyExtractor: Web search functionality dependency
    - Social media URL detection and categorization
    - Entity filtering for social media relevance
    - Platform-specific handle extraction
    - Integration with enrichment workflow

Navigation Guide:
    1. Test social media provider initialization and availability
    2. Test entity filtering for social media relevance
    3. Test social media URL detection and categorization
    4. Test platform-specific handle extraction
    5. Test search query building for different entity types
    6. Test integration with enrichment workflow
    7. Test error handling and edge cases

Design Decisions:
    - Comprehensive testing of all major social platforms
    - Mock-based testing to avoid actual API calls
    - Edge case coverage for malformed URLs and handles
    - Entity type-specific testing scenarios
    - Error handling verification
    - Integration testing with enrichment contracts

Dependencies:
    - Used by: pytest test runner, enrichment system
    - Depends on: unittest.mock, pytest, enrichment contracts
    - External: None (mocked API calls)

Example Usage:
    pytest tests/test_social_media_enrichment.py -v

Performance Notes:
    - Test execution time: <1 second (no real API calls)
    - Memory usage: ~10-20MB for comprehensive test suite
    - CPU intensive: Minimal (mostly assertion checking)
"""

import pytest
import unittest.mock as mock
from typing import Dict, List, Any, Optional
from unittest.mock import MagicMock, patch, Mock

from de_onderbuik.enrichment.providers import SocialMediaEnrichmentProvider
from de_onderbuik.enrichment.contracts import EntityData, EnrichmentConfig
from de_onderbuik.extractors.tavily_extractor import TavilyExtractor


class TestSocialMediaEnrichmentProvider:
    """Comprehensive tests for SocialMediaEnrichmentProvider."""

    def setup_method(self):
        """Set up test fixtures before each test method."""
        # Mock TavilyExtractor
        self.mock_tavily = Mock(spec=TavilyExtractor)

        # Create provider instance with mocked Tavily
        self.provider = SocialMediaEnrichmentProvider(self.mock_tavily)

        # Sample entities for testing
        self.sample_entities = [
            EntityData(name="The Bug Club", entity_type="performer", context="band"),
            EntityData(name="Beton-T Utrecht", entity_type="venue", context="music venue"),
            EntityData(name="Loose Ends Festival", entity_type="event", context="music festival"),
            EntityData(name="Event Organizer", entity_type="organizer", context="promoter"),
            EntityData(name="@thebugclub", entity_type="social_media", context="instagram handle"),
            EntityData(name="instagram.com/artist", entity_type="website", context="social media url")
        ]

    def test_provider_initialization(self):
        """Test provider initialization with valid and invalid extractors."""
        # Test with valid Tavily extractor
        assert self.provider.is_available()
        assert self.provider.get_provider_name() == "social_media"

        # Test with None extractor
        provider_none = SocialMediaEnrichmentProvider(None)
        assert not provider_none.is_available()

    def test_filter_social_media_entities(self):
        """Test filtering entities for social media relevance."""
        # Test with mixed entity types
        relevant = self.provider._filter_social_media_entities(self.sample_entities)

        # Should include performers, venues, events, organizers, social media entities, and websites
        expected_types = {'performer', 'venue', 'event', 'organizer', 'social_media', 'website'}
        actual_types = {entity.entity_type for entity in relevant}
        assert actual_types == expected_types

        # Should have 6 entities (all sample entities are relevant)
        assert len(relevant) == 6

    def test_build_social_media_query(self):
        """Test building targeted search queries for different entity types."""
        # Test performer query
        performer_entity = EntityData(name="Radiohead", entity_type="performer", context="band")
        query = self.provider._build_social_media_query(performer_entity)
        assert '"Radiohead" instagram facebook twitter tiktok official social media music artist band' == query

        # Test venue query
        venue_entity = EntityData(name="TivoliVredenburg", entity_type="venue", context="concert hall")
        query = self.provider._build_social_media_query(venue_entity)
        assert '"TivoliVredenburg" instagram facebook twitter official social media venue location' == query

        # Test event query
        event_entity = EntityData(name="Tomorrowland", entity_type="event", context="festival")
        query = self.provider._build_social_media_query(event_entity)
        assert '"Tomorrowland" instagram facebook twitter tiktok official event festival' == query

        # Test organizer query
        organizer_entity = EntityData(name="Live Nation", entity_type="organizer", context="promoter")
        query = self.provider._build_social_media_query(organizer_entity)
        assert '"Live Nation" instagram facebook twitter official promoter organizer' == query

        # Test unknown entity type
        unknown_entity = EntityData(name="Unknown Entity", entity_type="unknown", context="test")
        query = self.provider._build_social_media_query(unknown_entity)
        assert '"Unknown Entity" instagram facebook twitter tiktok official social media' == query

    def test_extract_social_urls_from_text(self):
        """Test extraction of social media URLs from text content."""
        test_text = """
        Check out our Instagram: https://instagram.com/thebugclub
        Follow us on Facebook: https://facebook.com/thebugclub
        Twitter: @thebugclub
        TikTok: https://tiktok.com/@thebugclub
        Also on https://youtube.com/thebugclub
        And our website: thebugclub.com
        """

        urls = self.provider._extract_social_urls_from_text(test_text)

        # Should find all social media URLs (handles are normalized to full URLs)
        expected_urls = [
            'https://instagram.com/thebugclub',
            'https://facebook.com/thebugclub',
            'https://instagram.com/thebugclub',  # @thebugclub gets normalized
            'https://tiktok.com/@thebugclub',
            'https://youtube.com/thebugclub'
        ]

        for expected_url in expected_urls:
            assert expected_url in urls

        # Should not include regular website
        assert 'thebugclub.com' not in urls

    def test_categorize_social_url(self):
        """Test categorization of URLs by social media platform."""
        platforms = {
            'instagram': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'facebook': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'twitter': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'tiktok': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'youtube': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'other': {'found': False, 'url': None, 'platform': None, 'confidence': 0.0}
        }

        entity = EntityData(name="Test Artist", entity_type="performer", context="test")

        # Test Instagram URL
        self.provider._categorize_social_url('https://instagram.com/thebugclub', platforms, entity)
        assert platforms['instagram']['found']
        assert platforms['instagram']['url'] == 'https://instagram.com/thebugclub'
        assert platforms['instagram']['handle'] == 'thebugclub'

        # Test Facebook URL
        self.provider._categorize_social_url('https://facebook.com/thebugclub', platforms, entity)
        assert platforms['facebook']['found']
        assert platforms['facebook']['url'] == 'https://facebook.com/thebugclub'
        assert platforms['facebook']['handle'] == 'thebugclub'

        # Test Twitter URL
        self.provider._categorize_social_url('https://twitter.com/thebugclub', platforms, entity)
        assert platforms['twitter']['found']
        assert platforms['twitter']['url'] == 'https://twitter.com/thebugclub'
        assert platforms['twitter']['handle'] == 'thebugclub'

        # Test TikTok URL
        self.provider._categorize_social_url('https://tiktok.com/@thebugclub', platforms, entity)
        assert platforms['tiktok']['found']
        assert platforms['tiktok']['url'] == 'https://tiktok.com/@thebugclub'
        assert platforms['tiktok']['handle'] == 'thebugclub'

        # Test YouTube URL
        self.provider._categorize_social_url('https://youtube.com/c/thebugclub', platforms, entity)
        assert platforms['youtube']['found']
        assert platforms['youtube']['url'] == 'https://youtube.com/c/thebugclub'
        assert platforms['youtube']['handle'] == 'thebugclub'

        # Test other platform (LinkedIn)
        self.provider._categorize_social_url('https://linkedin.com/company/thebugclub', platforms, entity)
        assert platforms['other']['found']
        assert platforms['other']['url'] == 'https://linkedin.com/company/thebugclub'
        assert platforms['other']['platform'] == 'LinkedIn'

    def test_extract_instagram_handle(self):
        """Test Instagram handle extraction from various URL formats."""
        # Standard Instagram URL
        assert self.provider._extract_instagram_handle('https://instagram.com/thebugclub') == 'thebugclub'
        assert self.provider._extract_instagram_handle('https://www.instagram.com/thebugclub') == 'thebugclub'
        assert self.provider._extract_instagram_handle('instagram.com/thebugclub') == 'thebugclub'

        # Instagram URL with path
        assert self.provider._extract_instagram_handle('https://instagram.com/thebugclub/posts') == 'thebugclub'

        # Invalid URL
        assert self.provider._extract_instagram_handle('https://facebook.com/thebugclub') is None
        assert self.provider._extract_instagram_handle('not a url') is None

    def test_extract_facebook_handle(self):
        """Test Facebook handle extraction from various URL formats."""
        # Standard Facebook URL
        assert self.provider._extract_facebook_handle('https://facebook.com/thebugclub') == 'thebugclub'
        assert self.provider._extract_facebook_handle('https://www.facebook.com/thebugclub') == 'thebugclub'

        # Facebook page URL
        assert self.provider._extract_facebook_handle('https://facebook.com/thebugclub/posts') == 'thebugclub'

        # Invalid URL
        assert self.provider._extract_facebook_handle('https://instagram.com/thebugclub') is None

    def test_extract_twitter_handle(self):
        """Test Twitter handle extraction from various URL formats."""
        # Standard Twitter URL
        assert self.provider._extract_twitter_handle('https://twitter.com/thebugclub') == 'thebugclub'
        assert self.provider._extract_twitter_handle('https://www.twitter.com/thebugclub') == 'thebugclub'

        # Twitter URL with path
        assert self.provider._extract_twitter_handle('https://twitter.com/thebugclub/status/123') == 'thebugclub'

        # Invalid URL
        assert self.provider._extract_twitter_handle('https://instagram.com/thebugclub') is None

    def test_extract_tiktok_handle(self):
        """Test TikTok handle extraction from various URL formats."""
        # Standard TikTok URL
        assert self.provider._extract_tiktok_handle('https://tiktok.com/@thebugclub') == 'thebugclub'
        assert self.provider._extract_tiktok_handle('https://www.tiktok.com/@thebugclub') == 'thebugclub'

        # TikTok URL with path
        assert self.provider._extract_tiktok_handle('https://tiktok.com/@thebugclub/video/123') == 'thebugclub'

        # Invalid URL
        assert self.provider._extract_tiktok_handle('https://instagram.com/thebugclub') is None

    def test_extract_youtube_handle(self):
        """Test YouTube handle extraction from various URL formats."""
        # Channel URL
        assert self.provider._extract_youtube_handle('https://youtube.com/c/thebugclub') == 'thebugclub'
        assert self.provider._extract_youtube_handle('https://youtube.com/channel/thebugclub') == 'thebugclub'
        assert self.provider._extract_youtube_handle('https://youtube.com/user/thebugclub') == 'thebugclub'

        # Invalid URL
        assert self.provider._extract_youtube_handle('https://instagram.com/thebugclub') is None

    def test_normalize_social_url(self):
        """Test URL normalization for social media platforms."""
        # Handle normalization
        assert self.provider._normalize_social_url('@thebugclub') == 'https://instagram.com/thebugclub'

        # Protocol addition
        assert self.provider._normalize_social_url('instagram.com/thebugclub') == 'https://instagram.com/thebugclub'
        assert self.provider._normalize_social_url('www.instagram.com/thebugclub') == 'https://www.instagram.com/thebugclub'

        # Punctuation removal
        assert self.provider._normalize_social_url('https://instagram.com/thebugclub?') == 'https://instagram.com/thebugclub'

    def test_build_social_summary(self):
        """Test building summary of found social media platforms."""
        platforms = {
            'instagram': {'found': True, 'url': 'https://instagram.com/thebugclub', 'handle': 'thebugclub', 'confidence': 0.9},
            'facebook': {'found': True, 'url': 'https://facebook.com/thebugclub', 'handle': 'thebugclub', 'confidence': 0.9},
            'twitter': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'tiktok': {'found': True, 'url': None, 'handle': 'thebugclub', 'confidence': 0.9},
            'youtube': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0}
        }

        summary = self.provider._build_social_summary(platforms)
        assert 'Instagram (@thebugclub)' in summary
        assert 'Facebook (@thebugclub)' in summary
        assert 'Tiktok (@thebugclub)' in summary
        assert 'No social media profiles found' not in summary

        # Test empty platforms
        empty_platforms = {platform: {'found': False} for platform in platforms.keys()}
        empty_summary = self.provider._build_social_summary(empty_platforms)
        assert 'No social media profiles found' in empty_summary

    def test_enrich_single_entity(self):
        """Test enriching a single entity with social media data."""
        entity = EntityData(name="The Bug Club", entity_type="performer", context="band")

        # Mock Tavily search results
        mock_search_results = {
            'search_results': [
                {
                    'url': 'https://instagram.com/thebugclub',
                    'content': 'The Bug Club official Instagram with latest updates',
                    'raw_content': 'Follow @thebugclub on Instagram for concert updates'
                },
                {
                    'url': 'https://facebook.com/thebugclub',
                    'content': 'The Bug Club Facebook page',
                    'raw_content': 'Like our Facebook page for event announcements'
                }
            ]
        }

        self.mock_tavily.extract_maximum_information.return_value = mock_search_results

        # Enrich entity
        result = self.provider._enrich_single_entity(entity)

        # Verify Tavily was called with correct query
        self.mock_tavily.extract_maximum_information.assert_called_once()
        call_args = self.mock_tavily.extract_maximum_information.call_args[0]
        assert 'The Bug Club' in call_args[0]
        assert 'instagram' in call_args[0]

        # Verify result structure
        assert result is not None
        assert result['entity_info']['name'] == 'The Bug Club'
        assert result['search_query'] is not None
        assert 'platforms' in result

        # Verify platforms found
        platforms = result['platforms']
        assert platforms['instagram']['found']
        assert platforms['facebook']['found']
        assert platforms['instagram']['handle'] == 'thebugclub'
        assert platforms['facebook']['handle'] == 'thebugclub'

    def test_enrich_entities_empty_results(self):
        """Test enriching entities when no social media is found."""
        # Mock empty search results
        self.mock_tavily.extract_maximum_information.return_value = {'search_results': []}

        config = EnrichmentConfig()

        # Enrich entities
        result = self.provider.enrich_entities(self.sample_entities, config)

        # Should return results even when no social media found (this is correct behavior)
        # The provider processes all entities and returns platform info even if none found
        assert len(result) == 3  # 3 entities processed (filtered from 6 sample entities)
        assert all(entity_data['platforms'] for entity_data in result.values())
        assert all(not any(platform['found'] for platform in entity_data['platforms'].values())
                  for entity_data in result.values())

    def test_enrich_entities_with_results(self):
        """Test enriching entities with social media results."""
        entity = EntityData(name="Test Artist", entity_type="performer", context="band")

        # Mock search results with social media
        mock_search_results = {
            'search_results': [
                {
                    'url': 'https://instagram.com/testartist',
                    'content': 'Test Artist Instagram profile',
                    'raw_content': '@testartist official Instagram account'
                }
            ]
        }

        self.mock_tavily.extract_maximum_information.return_value = mock_search_results

        config = EnrichmentConfig()

        # Enrich entities
        result = self.provider.enrich_entities([entity], config)

        # Should contain enrichment data
        assert 'Test Artist' in result
        assert result['Test Artist']['platforms']['instagram']['found']
        assert result['Test Artist']['platforms']['instagram']['handle'] == 'testartist'

    def test_enrich_entities_provider_unavailable(self):
        """Test enriching entities when Tavily provider is unavailable."""
        provider_unavailable = SocialMediaEnrichmentProvider(None)
        config = EnrichmentConfig()

        result = provider_unavailable.enrich_entities(self.sample_entities, config)

        # Should return empty dict
        assert result == {}

    def test_error_handling(self):
        """Test error handling in social media enrichment."""
        entity = EntityData(name="Test Artist", entity_type="performer", context="band")

        # Mock API error
        self.mock_tavily.extract_maximum_information.side_effect = Exception("API Error")

        config = EnrichmentConfig()

        # Should not raise exception, should log and continue
        result = self.provider.enrich_entities([entity], config)

        # Should return empty dict on error
        assert result == {}

    def test_integration_with_enrichment_config(self):
        """Test integration with EnrichmentConfig limits."""
        entities = [EntityData(name=f"Artist {i}", entity_type="performer", context="band") for i in range(5)]

        # Mock search results
        self.mock_tavily.extract_maximum_information.return_value = {'search_results': []}

        # Test with limited web results
        config = EnrichmentConfig(max_web_results=2)

        result = self.provider.enrich_entities(entities, config)

        # Should only process first 2 entities due to limit
        assert len(result) <= 2

    def test_social_media_info_extraction(self):
        """Test extraction of social media info from search results."""
        search_results = {
            'search_results': [
                {
                    'url': 'https://instagram.com/thebugclub',
                    'content': 'Instagram profile content',
                    'raw_content': 'Follow @thebugclub on Instagram'
                },
                {
                    'url': 'https://facebook.com/thebugclub',
                    'content': 'Facebook page content',
                    'raw_content': 'Like our page on Facebook'
                },
                {
                    'url': 'https://twitter.com/thebugclub',
                    'content': 'Twitter profile content',
                    'raw_content': 'Follow @thebugclub on Twitter'
                }
            ]
        }

        entity = EntityData(name="The Bug Club", entity_type="performer", context="band")

        platforms = self.provider._extract_social_media_info(search_results, entity)

        # Should find all three platforms
        assert platforms['instagram']['found']
        assert platforms['facebook']['found']
        assert platforms['twitter']['found']

        # Should extract handles correctly
        assert platforms['instagram']['handle'] == 'thebugclub'
        assert platforms['facebook']['handle'] == 'thebugclub'
        assert platforms['twitter']['handle'] == 'thebugclub'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
