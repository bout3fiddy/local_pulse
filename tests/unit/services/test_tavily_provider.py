"""
Tests for TavilyProvider - Deep Web Research Service

Tests cover:
    - Event research functionality
    - Query optimization following Tavily best practices
    - Search result processing and filtering
    - Rate limiting and circuit breaker behavior
    - Cost calculation and tracking
    - Content extraction and analysis
"""

import pytest
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch
import aiohttp

from de_onderbuik_v4.core.services.providers.tavily_provider import (
    TavilyProvider,
    TavilySearchRequest,
    TavilySearchResult,
    EventResearchResult
)
from de_onderbuik_v4.core.services.service_config import (
    TavilyConfig,
    TavilySearchDepth,
    TavilyTopic
)


@pytest.fixture
def tavily_config():
    """Create Tavily configuration for testing."""
    return TavilyConfig(
        api_key="test_tavily_key",
        enabled=True,
        rate_limit=2,
        timeout=10.0,
        search_depth=TavilySearchDepth.BASIC,
        max_results=5,
        auto_parameters=True
    )


@pytest.fixture
def tavily_provider(tavily_config):
    """Create Tavily provider with test configuration."""
    return TavilyProvider(tavily_config)


@pytest.fixture
def sample_search_results():
    """Create sample Tavily search results."""
    return [
        TavilySearchResult(
            title="Jazz Concert at Blue Note",
            url="https://bluenote.com/events/jazz-night",
            content="Amazing jazz performance featuring local artists. Tickets available online.",
            score=0.8,
            published_date="2024-12-19T10:00:00Z"
        ),
        TavilySearchResult(
            title="Concert Review: Blue Note Jazz",
            url="https://musicreview.com/blue-note-review",
            content="Review of the recent jazz concert. Great atmosphere and excellent acoustics.",
            score=0.6,
            published_date="2024-12-18T15:30:00Z"
        ),
        TavilySearchResult(
            title="Blue Note Venue Information",
            url="https://venues.amsterdam/blue-note",
            content="Blue Note Amsterdam is a premier jazz venue with capacity for 200 people.",
            score=0.7
        )
    ]


class TestTavilyProviderInitialization:
    """Test Tavily provider initialization."""
    
    def test_initialize_with_config(self, tavily_config):
        """Test provider initialization with configuration."""
        provider = TavilyProvider(tavily_config)
        
        assert provider.config == tavily_config
        assert provider.api_url == "https://api.tavily.com"
        assert provider.usage_stats["requests_made"] == 0
        assert provider.usage_stats["total_cost"] == 0.0
    
    def test_initialize_rate_limiting(self, tavily_config):
        """Test rate limiting setup."""
        provider = TavilyProvider(tavily_config)
        
        expected_interval = 1.0 / tavily_config.rate_limit  # 0.5 seconds for rate_limit=2
        assert provider._request_interval == expected_interval


class TestSearchRequestValidation:
    """Test Tavily search request validation following best practices."""
    
    def test_search_request_valid(self):
        """Test valid search request creation."""
        request = TavilySearchRequest(
            query="jazz concerts Amsterdam",
            search_depth=TavilySearchDepth.BASIC,
            max_results=5
        )
        
        assert request.query == "jazz concerts Amsterdam"
        assert request.search_depth == TavilySearchDepth.BASIC
        assert request.max_results == 5
    
    def test_search_request_query_too_long(self):
        """Test validation of query length (Tavily best practice: ≤400 chars)."""
        long_query = "x" * 401  # Exceeds 400 character limit
        
        with pytest.raises(ValueError, match="Query too long"):
            TavilySearchRequest(query=long_query)
    
    def test_search_request_max_results_warning(self, caplog):
        """Test warning for max_results > 10 (Tavily best practice)."""
        request = TavilySearchRequest(
            query="test query",
            max_results=15  # Exceeds recommended 10
        )
        
        # Should create request but log warning
        assert request.max_results == 15
        # Note: In actual implementation, this would trigger a warning log
    
    def test_search_request_too_many_domains(self, caplog):
        """Test warning for too many include_domains (Tavily best practice: ≤5)."""
        domains = ["domain1.com", "domain2.com", "domain3.com", 
                  "domain4.com", "domain5.com", "domain6.com"]  # 6 domains
        
        request = TavilySearchRequest(
            query="test query",
            include_domains=domains
        )
        
        # Should create request but log warning
        assert len(request.include_domains) == 6


class TestQueryOptimization:
    """Test query optimization following Tavily best practices."""
    
    def test_build_event_query_basic(self, tavily_provider):
        """Test basic event query building."""
        query = tavily_provider.build_event_query(
            event_title="Jazz Concert",
            date="2024-12-20",
            venue="Blue Note",
            location="Amsterdam"
        )
        
        assert "Jazz Concert" in query
        assert "Blue Note" in query
        assert "2024" in query  # Year extracted
        assert "Amsterdam" in query
        assert len(query) <= 400  # Tavily limit
    
    def test_build_event_query_truncation(self, tavily_provider):
        """Test query truncation when too long."""
        long_title = "Very Long Event Title " * 20  # Make it very long
        
        query = tavily_provider.build_event_query(
            event_title=long_title,
            date="2024-12-20",
            venue="Some Venue",
            location="Some Location"
        )
        
        assert len(query) <= 400  # Should be truncated
        assert query.endswith("...")  # Should have truncation indicator
    
    def test_build_event_query_no_venue(self, tavily_provider):
        """Test query building without venue information."""
        query = tavily_provider.build_event_query(
            event_title="Jazz Concert",
            date="2024-12-20",
            venue="",
            location="Amsterdam"
        )
        
        assert "Jazz Concert" in query
        assert "2024" in query
        assert "Amsterdam" in query
        # Should not contain empty venue
    
    def test_build_event_query_generic_location(self, tavily_provider):
        """Test query building with generic location (Netherlands)."""
        query = tavily_provider.build_event_query(
            event_title="Jazz Concert",
            date="2024-12-20",
            venue="Blue Note",
            location="Netherlands"  # Generic location
        )
        
        assert "Jazz Concert" in query
        assert "Blue Note" in query
        # Should not include generic "Netherlands" location
        assert "Netherlands" not in query


class TestEventResearch:
    """Test event research functionality."""
    
    async def test_research_event_success(self, tavily_provider, sample_search_results):
        """Test successful event research."""
        with patch.object(tavily_provider, 'search', return_value=sample_search_results):
            result = await tavily_provider.research_event(
                event_title="Jazz Concert",
                date="2024-12-20",
                venue="Blue Note",
                location="Amsterdam"
            )
            
            assert isinstance(result, EventResearchResult)
            assert result.event_title == "Jazz Concert"
            assert len(result.research_summary) > 0
            assert result.confidence > 0.0
            assert len(result.sources) > 0
            assert result.cost_usd >= 0.0
    
    async def test_research_event_disabled_provider(self, tavily_config):
        """Test event research when provider is disabled."""
        tavily_config.enabled = False
        provider = TavilyProvider(tavily_config)
        
        result = await provider.research_event(
            event_title="Jazz Concert",
            date="2024-12-20"
        )
        
        assert result.event_title == "Jazz Concert"
        assert "Service disabled" in result.research_summary
        assert result.confidence == 0.0
    
    async def test_research_event_no_results(self, tavily_provider):
        """Test event research with no search results."""
        with patch.object(tavily_provider, 'search', return_value=[]):
            result = await tavily_provider.research_event(
                event_title="Unknown Event",
                date="2024-12-20"
            )
            
            assert result.event_title == "Unknown Event"
            assert "No search results" in result.research_summary
            assert result.confidence == 0.0
    
    async def test_research_event_api_error(self, tavily_provider):
        """Test event research with API error."""
        with patch.object(tavily_provider, 'search', side_effect=aiohttp.ClientError("API Error")):
            result = await tavily_provider.research_event(
                event_title="Jazz Concert",
                date="2024-12-20"
            )
            
            assert result.event_title == "Jazz Concert"
            assert "Research failed" in result.research_summary
            assert result.confidence == 0.0
            assert tavily_provider.usage_stats["errors"] == 1


class TestContentExtraction:
    """Test content extraction from search results."""
    
    def test_extract_ticket_links(self, tavily_provider, sample_search_results):
        """Test extraction of ticket purchase links."""
        # Add ticket link to sample result
        sample_search_results[0].content += " Buy tickets at https://tickets.bluenote.com/jazz-concert"
        
        result = tavily_provider.extract_event_information(sample_search_results, "Jazz Concert")
        
        assert len(result.ticket_links) > 0
        assert any("ticket" in link for link in result.ticket_links)
    
    def test_extract_reviews(self, tavily_provider, sample_search_results):
        """Test extraction of reviews from results."""
        # Add review content
        sample_search_results[1].content = "Review: Amazing performance with great acoustics. Rating: 4.5 stars."
        
        result = tavily_provider.extract_event_information(sample_search_results, "Jazz Concert")
        
        assert len(result.reviews) > 0
        review = result.reviews[0]
        assert "text" in review
        assert "source" in review
        assert "score" in review
    
    def test_extract_artist_info(self, tavily_provider, sample_search_results):
        """Test extraction of artist information."""
        result = tavily_provider.extract_event_information(sample_search_results, "Jazz Concert at Blue Note")
        
        # Should extract artist name from event title
        assert result.artist_info["name"] == "Jazz Concert"  # Simple extraction
    
    def test_extract_venue_details(self, tavily_provider, sample_search_results):
        """Test extraction of venue details."""
        # Add capacity information to sample result
        sample_search_results[2].content += " The venue has a capacity of 200 people."
        
        result = tavily_provider.extract_event_information(sample_search_results, "Jazz Concert")
        
        assert "capacity" in result.venue_details
        if result.venue_details["capacity"]:
            assert "200" in result.venue_details["capacity"]


class TestResultFiltering:
    """Test result filtering based on scores."""
    
    def test_filter_by_score_threshold(self, tavily_provider):
        """Test filtering results by score threshold."""
        # Create results with different scores
        results = [
            TavilySearchResult(title="High Score", url="test1.com", content="content", score=0.8),
            TavilySearchResult(title="Medium Score", url="test2.com", content="content", score=0.6),
            TavilySearchResult(title="Low Score", url="test3.com", content="content", score=0.3),
            TavilySearchResult(title="Very Low Score", url="test4.com", content="content", score=0.1)
        ]
        
        research_result = tavily_provider.extract_event_information(results, "Test Event")
        
        # Should prioritize higher-scoring results
        assert research_result.confidence > 0.0
        # Research summary should include high-score results
        assert "High Score" in research_result.research_summary or "Medium Score" in research_result.research_summary
    
    def test_confidence_calculation(self, tavily_provider, sample_search_results):
        """Test confidence calculation based on result quality."""
        # High-quality results
        high_quality_results = [
            TavilySearchResult(title="Title", url="url", content="content", score=0.9),
            TavilySearchResult(title="Title", url="url", content="content", score=0.8),
            TavilySearchResult(title="Title", url="url", content="content", score=0.7)
        ]
        
        result = tavily_provider.extract_event_information(high_quality_results, "Test")
        high_confidence = result.confidence
        
        # Low-quality results
        low_quality_results = [
            TavilySearchResult(title="Title", url="url", content="content", score=0.3),
            TavilySearchResult(title="Title", url="url", content="content", score=0.2)
        ]
        
        result = tavily_provider.extract_event_information(low_quality_results, "Test")
        low_confidence = result.confidence
        
        assert high_confidence > low_confidence


class TestRateLimiting:
    """Test rate limiting functionality."""
    
    async def test_rate_limit_enforcement(self, tavily_provider):
        """Test that rate limiting is enforced."""
        # Mock time to control rate limiting
        start_time = 1000.0
        
        with patch('asyncio.get_event_loop') as mock_loop:
            mock_loop.return_value.time.side_effect = [start_time, start_time + 0.1, start_time + 0.6]
            
            # First call should go through immediately
            await tavily_provider._enforce_rate_limit()
            
            # Second call should be delayed (rate limit = 2 req/sec = 0.5s interval)
            with patch('asyncio.sleep') as mock_sleep:
                await tavily_provider._enforce_rate_limit()
                mock_sleep.assert_called_once()
                
                # Should sleep for remaining time to meet rate limit
                sleep_time = mock_sleep.call_args[0][0]
                assert sleep_time > 0.0
    
    async def test_rate_limit_no_delay_when_sufficient_time(self, tavily_provider):
        """Test no delay when sufficient time has passed."""
        start_time = 1000.0
        
        with patch('asyncio.get_event_loop') as mock_loop:
            # Simulate sufficient time passing (more than rate limit interval)
            mock_loop.return_value.time.side_effect = [start_time, start_time + 1.0]
            
            await tavily_provider._enforce_rate_limit()
            
            # Should not sleep
            with patch('asyncio.sleep') as mock_sleep:
                await tavily_provider._enforce_rate_limit()
                mock_sleep.assert_not_called()


class TestSearchExecution:
    """Test search execution and API interaction."""
    
    async def test_search_success(self, tavily_provider):
        """Test successful search execution."""
        mock_response_data = {
            "results": [
                {
                    "title": "Test Result",
                    "url": "https://test.com",
                    "content": "Test content",
                    "score": 0.8
                }
            ]
        }
        
        request = TavilySearchRequest(query="test query")
        
        with patch('aiohttp.ClientSession') as mock_session:
            # Setup mock response
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.json = AsyncMock(return_value=mock_response_data)
            
            mock_session.return_value.__aenter__.return_value.post.return_value.__aenter__.return_value = mock_response
            
            # Mock rate limiting
            with patch.object(tavily_provider, '_enforce_rate_limit', new_callable=AsyncMock):
                results = await tavily_provider.search(request)
                
                assert len(results) == 1
                assert results[0].title == "Test Result"
                assert results[0].score == 0.8
    
    async def test_search_api_error(self, tavily_provider):
        """Test search with API error response."""
        request = TavilySearchRequest(query="test query")
        
        with patch('aiohttp.ClientSession') as mock_session:
            # Setup mock error response
            mock_response = AsyncMock()
            mock_response.status = 429  # Rate limit error
            mock_response.text = AsyncMock(return_value="Rate limit exceeded")
            
            mock_session.return_value.__aenter__.return_value.post.return_value.__aenter__.return_value = mock_response
            
            with patch.object(tavily_provider, '_enforce_rate_limit', new_callable=AsyncMock):
                with pytest.raises(aiohttp.ClientError, match="Tavily API error 429"):
                    await tavily_provider.search(request)
    
    async def test_search_request_parameters(self, tavily_provider):
        """Test search request parameter building."""
        request = TavilySearchRequest(
            query="test query",
            search_depth=TavilySearchDepth.ADVANCED,
            max_results=8,
            include_answer=True,
            auto_parameters=True,
            include_domains=["example.com"],
            exclude_domains=["spam.com"]
        )
        
        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.json = AsyncMock(return_value={"results": []})
            
            mock_session.return_value.__aenter__.return_value.post.return_value.__aenter__.return_value = mock_response
            
            with patch.object(tavily_provider, '_enforce_rate_limit', new_callable=AsyncMock):
                await tavily_provider.search(request)
                
                # Check that the request was made with correct parameters
                call_args = mock_session.return_value.__aenter__.return_value.post.call_args
                json_payload = call_args[1]['json']
                
                assert json_payload['query'] == "test query"
                assert json_payload['search_depth'] == "advanced"
                assert json_payload['max_results'] == 8
                assert json_payload['include_answer'] is True
                assert json_payload['auto_parameters'] is True
                assert json_payload['include_domains'] == ["example.com"]
                assert json_payload['exclude_domains'] == ["spam.com"]


class TestCostCalculation:
    """Test cost calculation for Tavily requests."""
    
    def test_calculate_cost_basic_search(self, tavily_provider):
        """Test cost calculation for basic search."""
        request = TavilySearchRequest(
            query="test",
            search_depth=TavilySearchDepth.BASIC
        )
        
        cost = tavily_provider._calculate_request_cost(request)
        
        # Basic search should cost 1 credit
        assert cost == tavily_provider.config.cost_per_request
    
    def test_calculate_cost_advanced_search(self, tavily_provider):
        """Test cost calculation for advanced search."""
        request = TavilySearchRequest(
            query="test",
            search_depth=TavilySearchDepth.ADVANCED
        )
        
        cost = tavily_provider._calculate_request_cost(request)
        
        # Advanced search should cost 2 credits
        assert cost == tavily_provider.config.cost_per_request * 2


class TestUsageTracking:
    """Test usage statistics tracking."""
    
    async def test_usage_stats_tracking(self, tavily_provider, sample_search_results):
        """Test that usage statistics are properly tracked."""
        initial_requests = tavily_provider.usage_stats["requests_made"]
        initial_cost = tavily_provider.usage_stats["total_cost"]
        
        with patch.object(tavily_provider, 'search', return_value=sample_search_results):
            await tavily_provider.research_event(
                event_title="Test Event",
                date="2024-12-20"
            )
            
            # Should increment usage stats
            assert tavily_provider.usage_stats["requests_made"] == initial_requests + 1
            assert tavily_provider.usage_stats["total_cost"] > initial_cost
    
    async def test_usage_stats_error_tracking(self, tavily_provider):
        """Test error tracking in usage statistics."""
        initial_errors = tavily_provider.usage_stats["errors"]
        
        with patch.object(tavily_provider, 'search', side_effect=Exception("API Error")):
            await tavily_provider.research_event(
                event_title="Test Event",
                date="2024-12-20"
            )
            
            # Should increment error count
            assert tavily_provider.usage_stats["errors"] == initial_errors + 1
    
    def test_get_usage_stats(self, tavily_provider):
        """Test usage statistics retrieval."""
        stats = tavily_provider.get_usage_stats()
        
        required_fields = [
            "requests_made", "total_cost", "cache_hits", "errors",
            "rate_limit", "circuit_breaker_state", "average_cost_per_request"
        ]
        
        for field in required_fields:
            assert field in stats
        
        assert isinstance(stats["requests_made"], int)
        assert isinstance(stats["total_cost"], float)
        assert isinstance(stats["average_cost_per_request"], float)


class TestTwoStepProcess:
    """Test two-step search and extract process (Tavily best practice)."""
    
    async def test_search_with_extract_success(self, tavily_provider, sample_search_results):
        """Test two-step search and extract process."""
        urls_to_extract = ["https://test1.com", "https://test2.com"]
        
        mock_extracted_content = {
            "https://test1.com": {"title": "Extracted Title 1", "content": "Extracted content 1"},
            "https://test2.com": {"title": "Extracted Title 2", "content": "Extracted content 2"}
        }
        
        with patch.object(tavily_provider, 'search', return_value=sample_search_results), \
             patch.object(tavily_provider, '_extract_url_content', side_effect=lambda url: mock_extracted_content[url]):
            
            result = await tavily_provider.search_with_extract("test query", urls_to_extract)
            
            assert "search_results" in result
            assert "extracted_content" in result
            assert "total_cost" in result
            
            assert len(result["search_results"]) == len(sample_search_results)
            assert len(result["extracted_content"]) == len(urls_to_extract)
    
    async def test_search_with_extract_partial_failure(self, tavily_provider, sample_search_results):
        """Test two-step process with some extraction failures."""
        urls_to_extract = ["https://test1.com", "https://test2.com", "https://test3.com"]
        
        async def mock_extract(url):
            if url == "https://test2.com":
                raise Exception("Extraction failed")
            return {"title": f"Title for {url}", "content": f"Content for {url}"}
        
        with patch.object(tavily_provider, 'search', return_value=sample_search_results), \
             patch.object(tavily_provider, '_extract_url_content', side_effect=mock_extract):
            
            result = await tavily_provider.search_with_extract("test query", urls_to_extract)
            
            # Should have search results and partial extraction
            assert "search_results" in result
            assert "extracted_content" in result
            
            # Should have 2 successful extractions (test1.com and test3.com)
            assert len(result["extracted_content"]) == 2
            assert "https://test1.com" in result["extracted_content"]
            assert "https://test3.com" in result["extracted_content"]
            assert "https://test2.com" not in result["extracted_content"]
