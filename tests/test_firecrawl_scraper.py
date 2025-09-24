"""
Test suite for Firecrawl scraper functionality.

Tests the clean, efficient single-page scraping functionality that replaces
the complex tavily_crawl module.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from de_onderbuik.scrapers.firecrawl_scraper import (
    FirecrawlScraper, FirecrawlError, FirecrawlAPIError, 
    FirecrawlConfigError, ContentFilter
)

def test_firecrawl_scraper_initialization():
    """Test FirecrawlScraper initialization with API key."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp') as mock_app:
            scraper = FirecrawlScraper()
            assert scraper.api_key == 'test-key'
            assert scraper.client is not None
            mock_app.assert_called_once_with(api_key='test-key')

def test_firecrawl_scraper_missing_api_key():
    """Test FirecrawlScraper raises error when API key is missing."""
    with patch.dict('os.environ', {}, clear=True):
        with pytest.raises(FirecrawlConfigError, match="FIRECRAWL_API_KEY not found"):
            FirecrawlScraper()

def test_firecrawl_scraper_missing_package():
    """Test FirecrawlScraper raises error when firecrawl-py is not installed."""
    with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp', None):
        with pytest.raises(FirecrawlConfigError, match="firecrawl-py package not installed"):
            FirecrawlScraper()

def test_is_available():
    """Test is_available method."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp'):
            scraper = FirecrawlScraper()
            assert scraper.is_available() == True

def test_scrape_success():
    """Test successful URL scraping."""
    # Mock Document object for v2 API
    from unittest.mock import MagicMock
    mock_result = MagicMock()
    mock_result.markdown = '# Test Page\n\nThis is test content with enough text to pass the minimum length requirements for content filtering and processing.'
    mock_result.metadata = MagicMock()
    mock_result.metadata.title = 'Test Page'
    
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp') as mock_app_class:
            mock_client = Mock()
            mock_client.scrape.return_value = mock_result
            mock_app_class.return_value = mock_client
            
            scraper = FirecrawlScraper()
            result = scraper.scrape_url('https://example.com')
            
            assert result['success'] == True
            assert result['url'] == 'https://example.com'
            assert result['title'] == 'Test Page'
            assert 'Test Page' in result['content']
            assert result['word_count'] > 0
            assert result['char_count'] > 0

def test_scrape_no_content():
    """Test URL scraping with no content returned."""
    # Mock empty Document object
    from unittest.mock import MagicMock
    mock_result = MagicMock()
    mock_result.markdown = None  # No content
    mock_result.metadata = MagicMock()
    mock_result.metadata.title = 'Test Page'

    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp') as mock_app_class:
            mock_client = Mock()
            mock_client.scrape.return_value = mock_result  # No content
            mock_app_class.return_value = mock_client
            
            scraper = FirecrawlScraper()
            result = scraper.scrape_url('https://example.com')
            
            assert result['success'] == False
            assert result['error_reason'] == 'No content extracted'

def test_scrape_api_error():
    """Test URL scraping with API error."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp') as mock_app_class:
            mock_client = Mock()
            mock_client.scrape.side_effect = Exception('API Error')
            mock_app_class.return_value = mock_client
            
            scraper = FirecrawlScraper()
            
            with pytest.raises(FirecrawlAPIError, match="Failed to scrape URL"):
                scraper.scrape_url('https://example.com')

def test_scrape_multiple_urls():
    """Test scraping multiple URLs."""
    # Mock Document object for v2 API
    from unittest.mock import MagicMock
    mock_result = MagicMock()
    mock_result.markdown = '# Test Content\n\nThis is sufficient test content with enough text to pass minimum length requirements for successful processing.'
    mock_result.metadata = MagicMock()
    mock_result.metadata.title = 'Test'
    
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp') as mock_app_class:
            mock_client = Mock()
            mock_client.scrape.return_value = mock_result
            mock_app_class.return_value = mock_client
            
            scraper = FirecrawlScraper()
            urls = ['https://example1.com', 'https://example2.com']
            results = scraper.scrape_multiple_urls(urls)
            
            assert len(results) == 2
            assert all(r['success'] for r in results)

def test_clean_content():
    """Test content cleaning functionality."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp'):
            scraper = FirecrawlScraper()
            
            # Test content with noise patterns
            noisy_content = """
# Main Content

This is good content.

Cookie Policy: We use cookies...
Privacy Policy: Your data is...

More good content here.

Subscribe to our newsletter!
Follow us on social media!

© Copyright 2024. All rights reserved.
"""
            
            cleaned = scraper._clean_content(noisy_content)
            
            assert 'good content' in cleaned.lower()
            assert 'cookie policy' not in cleaned.lower()
            assert 'privacy policy' not in cleaned.lower()
            assert 'newsletter' not in cleaned.lower()
            assert 'copyright' not in cleaned.lower()

def test_content_filter_initialization():
    """Test ContentFilter initialization."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp'):
            content_filter = ContentFilter()
            assert content_filter.scraper is not None

def test_content_filter_empty_content():
    """Test ContentFilter with empty content."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp'):
            content_filter = ContentFilter()
            result = content_filter.filter_content("")
            
            assert result['filtered_content'] == ""
            assert result['filter_stats']['original_length'] == 0
            assert result['filter_stats']['filtered_length'] == 0

def test_content_filter_with_content():
    """Test ContentFilter with actual content."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp'):
            content_filter = ContentFilter()
            
            test_content = "This is some test content with useful information."
            result = content_filter.filter_content(test_content)
            
            assert len(result['filtered_content']) > 0
            assert result['filter_stats']['original_length'] > 0
            assert result['filter_stats']['sections_kept'] >= 0
            assert 0 <= result['filter_stats']['compression_ratio'] <= 1

def test_scraper_not_available():
    """Test scraper behavior when not available."""
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp') as mock_app_class:
            mock_app_class.side_effect = Exception("Init failed")
            
            with pytest.raises(FirecrawlConfigError):
                FirecrawlScraper()

def test_cost_tracking():
    """Test that API calls are tracked for cost calculation."""
    # Mock Document object for v2 API
    from unittest.mock import MagicMock
    mock_result = MagicMock()
    mock_result.markdown = '# Test\n\nThis is test content with sufficient length to pass filtering requirements and demonstrate cost tracking functionality.'
    mock_result.metadata = MagicMock()
    mock_result.metadata.title = 'Test'
    
    with patch.dict('os.environ', {'FIRECRAWL_API_KEY': 'test-key'}):
        with patch('de_onderbuik.scrapers.firecrawl_scraper.FirecrawlApp') as mock_app_class:
            mock_client = Mock()
            mock_client.scrape.return_value = mock_result
            mock_app_class.return_value = mock_client
            
            mock_cost_calc = Mock()
            scraper = FirecrawlScraper(cost_calculator=mock_cost_calc)
            scraper.scrape_url('https://example.com')
            
            # Verify cost tracking was called
            mock_cost_calc.track_api_call.assert_called()
            call_args = mock_cost_calc.track_api_call.call_args[1]
            from de_onderbuik.utils.cost_calculator import APIProvider
            assert call_args['provider'] == APIProvider.FIRECRAWL
            assert call_args['success'] == True

            # Verify cost calculation method was called
            mock_cost_calc.calculate_firecrawl_cost.assert_called_once()
            calc_call_args = mock_cost_calc.calculate_firecrawl_cost.call_args[1]
            assert calc_call_args['operation_type'] == 'scrape'
            assert calc_call_args['pages'] == 1
            assert calc_call_args['has_pdf'] == False
            assert calc_call_args['pdf_pages'] == 0
            assert calc_call_args['stealth_mode'] == False
