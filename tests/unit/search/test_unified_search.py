"""
Tests for Unified Search Engine

Test Coverage:
    - Basic unified search functionality
    - Query expansion and filter extraction
    - Result ranking and personalization
    - Cache integration
    - Analytics tracking
    - Performance boundaries
"""

import pytest
from unittest.mock import AsyncMock, Mock, patch
from datetime import datetime, timedelta
from typing import List, Dict, Any

from de_onderbuik_v4.core.search.unified_search import UnifiedSearchEngine
from de_onderbuik_v4.core.search.models import (
    SearchRequest, SearchResponse, SearchResult, SearchFilters, SearchIntent
)
from de_onderbuik_v4.core.search.query_builder import QueryBuilder
from de_onderbuik_v4.core.search.result_ranker import ResultRanker


class TestUnifiedSearchEngine:
    """Test unified search engine functionality."""

    @pytest.fixture
    def mock_db_manager(self):
        """Create mock database manager."""
        db_manager = Mock()
        db_manager.get_collection = AsyncMock(return_value=Mock())
        return db_manager

    @pytest.fixture
    def mock_events_collection(self):
        """Create mock events collection."""
        collection = Mock()
        collection.initialize = AsyncMock()
        
        # Mock ChromaDB query result
        mock_result = Mock()
        mock_result.ids = [["evt_1", "evt_2", "evt_3"]]
        mock_result.metadatas = [[
            {
                "id": "evt_1",
                "title": "Jazz Night",
                "date": "2024-03-15T20:00:00",
                "venue": "Paradiso",
                "price": 25.0,
                "category": "music",
                "venue_rating": 4.5
            },
            {
                "id": "evt_2", 
                "title": "Art Exhibition",
                "date": "2024-03-16T14:00:00",
                "venue": "Stedelijk Museum",
                "price": 15.0,
                "category": "arts",
                "venue_rating": 4.8
            },
            {
                "id": "evt_3",
                "title": "Theater Show",
                "date": "2024-03-17T19:30:00",
                "venue": "Concertgebouw",
                "price": 35.0,
                "category": "theater",
                "venue_rating": 4.9
            }
        ]]
        mock_result.distances = [[0.1, 0.3, 0.5]]  # Semantic distances
        mock_result.documents = [["doc1", "doc2", "doc3"]]
        
        collection.collection.query = AsyncMock(return_value=mock_result)
        return collection

    @pytest.fixture
    def mock_cache_collection(self):
        """Create mock cache collection."""
        cache = Mock()
        cache.initialize = AsyncMock()
        cache.get = AsyncMock(return_value=None)  # No cache hit by default
        cache.set = AsyncMock()
        return cache

    @pytest.fixture
    def mock_analytics_collection(self):
        """Create mock analytics collection."""
        analytics = Mock()
        analytics.initialize = AsyncMock()
        analytics.record_event = AsyncMock()
        return analytics

    @pytest.fixture
    def search_engine(self, mock_db_manager):
        """Create search engine with mocked dependencies."""
        engine = UnifiedSearchEngine(mock_db_manager)
        return engine

    @pytest.mark.asyncio
    async def test_basic_search(self, search_engine, mock_events_collection, 
                               mock_cache_collection, mock_analytics_collection):
        """Test basic search functionality."""
        # Setup mocks
        search_engine.events = mock_events_collection
        search_engine.cache = mock_cache_collection
        search_engine.analytics = mock_analytics_collection
        search_engine.query_builder = Mock()
        search_engine.result_ranker = Mock()
        
        # Mock query builder
        search_engine.query_builder.expand_query.return_value = "jazz concerts show performance"
        
        # Mock result ranker
        search_engine.result_ranker.calculate_relevance.side_effect = [0.9, 0.7, 0.5]
        search_engine.result_ranker.personalize_results = AsyncMock(
            side_effect=lambda results, user_id, db_manager: results
        )

        # Create search request
        request = SearchRequest(
            query="jazz concerts",
            filters=SearchFilters(
                city="Amsterdam",
                price_max=30.0
            ),
            user_id="user_123",
            limit=10
        )

        # Execute search
        response = await search_engine.search(request)

        # Assertions
        assert isinstance(response, SearchResponse)
        assert len(response.results) == 3
        assert response.search_time_ms > 0
        assert not response.cache_hit
        assert response.query_expansion == "jazz concerts show performance"

        # Check first result
        first_result = response.results[0]
        assert first_result.event_id == "evt_1"
        assert first_result.title == "Jazz Night"
        assert first_result.price == 25.0
        assert first_result.semantic_score > 0
        assert first_result.relevance_score == 0.9

        # Verify analytics was called
        mock_analytics_collection.record_event.assert_called()

    @pytest.mark.asyncio
    async def test_cache_hit(self, search_engine, mock_cache_collection, 
                            mock_analytics_collection):
        """Test cache hit scenario."""
        # Setup cache hit with proper SearchResult objects
        cached_result = SearchResult(
            event_id="evt_cached",
            title="Cached Event", 
            date=datetime(2024, 3, 15, 20, 0, 0),
            venue="Cache Venue",
            price=20.0,
            relevance_score=0.8,
            semantic_score=0.7,
            category="music"
        )
        
        cached_response = {
            "results": [cached_result],
            "total_count": 1,
            "search_time_ms": 5.0,
            "cache_hit": False,
            "query_expansion": None,
            "filters_applied": {}
        }
        
        search_engine.cache = mock_cache_collection
        search_engine.analytics = mock_analytics_collection
        mock_cache_collection.get.return_value = cached_response

        request = SearchRequest(query="jazz", use_cache=True)

        # Execute search
        response = await search_engine.search(request)

        # Assertions
        assert response.cache_hit
        assert len(response.results) == 1
        assert response.results[0].event_id == "evt_cached"

        # Verify cache hit was recorded
        mock_analytics_collection.record_event.assert_called_once()

    @pytest.mark.asyncio
    async def test_intent_detection(self, search_engine):
        """Test search intent detection."""
        # Test cases for intent detection
        test_cases = [
            # Discovery intent
            (SearchRequest(query=None), SearchIntent.DISCOVERY),
            (SearchRequest(query="events"), SearchIntent.DISCOVERY),
            
            # Filtered intent
            (SearchRequest(
                query="concerts",
                filters=SearchFilters(price_max=20.0)
            ), SearchIntent.FILTERED),
            
            # Specific intent
            (SearchRequest(
                query="jazz concert at paradiso tonight with specific artist"
            ), SearchIntent.SPECIFIC),
        ]

        for request, expected_intent in test_cases:
            detected_intent = search_engine._detect_intent(request)
            assert detected_intent == expected_intent

    def test_chromadb_query_building(self, search_engine):
        """Test ChromaDB query parameter building."""
        request = SearchRequest(
            query="jazz concerts",
            filters=SearchFilters(
                city="Amsterdam",
                price_max=30.0,
                date_from=datetime(2024, 3, 15),
                date_to=datetime(2024, 3, 20)
            ),
            limit=10,
            offset=5
        )

        query_params = search_engine._build_chromadb_query(request, "expanded query")

        # Check query parameters
        assert "query_texts" in query_params
        assert query_params["query_texts"] == ["expanded query"]
        assert query_params["n_results"] == 35  # limit + offset + 20
        assert "include" in query_params

        # Check where clause
        where = query_params["where"]
        assert where["city"] == "Amsterdam"
        assert where["price"]["$lte"] == 30.0
        assert where["status"] == "published"
        assert "$gte" in where["date"]
        assert "$lte" in where["date"]

    def test_result_processing(self, search_engine):
        """Test raw result processing."""
        # Mock raw results
        raw_results = Mock()
        raw_results.ids = [["evt_1", "evt_2"]]
        raw_results.metadatas = [[
            {
                "id": "evt_1",
                "title": "Test Event",
                "date": "2024-03-15T20:00:00",
                "venue": "Test Venue",
                "price": 25.0
            },
            {
                "id": "evt_2", 
                "title": "Another Event",
                "date": "2024-03-16T19:00:00",
                "venue": "Another Venue",
                "price": 15.0
            }
        ]]
        raw_results.distances = [[0.2, 0.4]]

        # Mock result ranker
        search_engine.result_ranker = Mock()
        search_engine.result_ranker.calculate_relevance.side_effect = [0.8, 0.6]

        request = SearchRequest(query="test", limit=10)

        # Process results
        results = search_engine._process_results(raw_results, request)

        # Assertions
        assert len(results) == 2
        assert results[0].event_id == "evt_1"
        assert results[0].semantic_score > 0
        assert results[0].relevance_score == 0.8

        # Check sorting (higher relevance first)
        assert results[0].relevance_score >= results[1].relevance_score

    def test_match_reasons_generation(self, search_engine):
        """Test match reason generation."""
        result = SearchResult(
            event_id="evt_1",
            title="Jazz Night",
            date=datetime.now() + timedelta(days=1),
            venue="Paradiso Amsterdam",
            price=20.0,
            semantic_score=0.9,
            venue_rating=4.5
        )

        request = SearchRequest(
            query="jazz",
            filters=SearchFilters(
                city="Amsterdam",
                price_max=25.0
            )
        )

        reasons = search_engine._get_match_reasons(result, request)

        # Check generated reasons
        assert "Highly relevant to your search" in reasons
        assert "Within budget (€20.0)" in reasons
        assert "In Amsterdam" in reasons
        assert "Highly rated venue (4.5★)" in reasons


class TestQueryBuilder:
    """Test query builder functionality."""

    @pytest.fixture
    def query_builder(self):
        """Create query builder instance."""
        return QueryBuilder()

    def test_query_expansion(self, query_builder):
        """Test query expansion with synonyms."""
        # Test basic expansion
        expanded = query_builder.expand_query("jazz tonight", SearchIntent.DISCOVERY)
        
        assert "jazz" in expanded
        assert any(syn in expanded for syn in ["jazz music", "jazz concert"])
        assert any(time in expanded for time in ["today", "this evening"])

    def test_filter_extraction_dates(self, query_builder):
        """Test date extraction from natural language."""
        test_cases = [
            ("concerts tonight", lambda f: f.date_from is not None),
            ("shows tomorrow", lambda f: f.date_from is not None),
            ("events this weekend", lambda f: f.date_from and f.date_to),
            ("performances next week", lambda f: f.date_from and f.date_to),
        ]

        for text, validator in test_cases:
            filters = query_builder.extract_filters(text)
            assert validator(filters), f"Failed for: {text}"

    def test_filter_extraction_price(self, query_builder):
        """Test price extraction from natural language."""
        test_cases = [
            ("concerts under €30", lambda f: f.price_max == 30.0),
            ("shows under 25 euro", lambda f: f.price_max == 25.0),
            ("events over €20", lambda f: f.price_min == 20.0),
            ("performances 15€", lambda f: f.price_max == 15.0),
        ]

        for text, validator in test_cases:
            filters = query_builder.extract_filters(text)
            assert validator(filters), f"Failed for: {text}"

    def test_filter_extraction_categories(self, query_builder):
        """Test category extraction."""
        test_cases = [
            ("jazz concert", ["music"]),
            ("art exhibition", ["arts"]),
            ("theater performance", ["theater"]),
            ("football match", ["sports"]),
        ]

        for text, expected_categories in test_cases:
            filters = query_builder.extract_filters(text)
            for category in expected_categories:
                assert category in filters.categories

    def test_filter_extraction_cities(self, query_builder):
        """Test city extraction."""
        test_cases = [
            ("concerts in amsterdam", "Amsterdam"),
            ("shows in rotterdam", "Rotterdam"),
            ("events in den haag", "The Hague"),
        ]

        for text, expected_city in test_cases:
            filters = query_builder.extract_filters(text)
            assert filters.city == expected_city


class TestResultRanker:
    """Test result ranking functionality."""

    @pytest.fixture
    def result_ranker(self):
        """Create result ranker instance."""
        return ResultRanker()

    def test_relevance_calculation(self, result_ranker):
        """Test multi-factor relevance scoring."""
        result = SearchResult(
            event_id="evt_1",
            title="Jazz Concert",
            date=datetime.now() + timedelta(days=1),
            venue="Paradiso",
            price=25.0,
            semantic_score=0.9,
            venue_rating=4.5,
            category="music"
        )

        request = SearchRequest(
            query="jazz",
            filters=SearchFilters(
                price_max=30.0,
                categories=["music"]
            )
        )

        score = result_ranker.calculate_relevance(result, request)

        # Score should be positive and reasonable
        assert 0 <= score <= 1
        assert score > 0.5  # Should be quite relevant

    def test_price_scoring(self, result_ranker):
        """Test price match scoring."""
        result = SearchResult(
            event_id="evt_1",
            title="Test Event",
            date=datetime.now(),
            venue="Test Venue",
            price=20.0
        )

        # Within budget
        filters = SearchFilters(price_max=30.0)
        score = result_ranker._calculate_price_score(result, filters)
        assert score > 0.5

        # Over budget
        filters = SearchFilters(price_max=15.0)
        score = result_ranker._calculate_price_score(result, filters)
        assert score < 1.0  # Should be penalized but not zero

    def test_date_scoring(self, result_ranker):
        """Test date proximity scoring."""
        now = datetime.now()
        
        test_cases = [
            (now + timedelta(hours=2), 1.0),  # Today (future time) - highest score
            (now + timedelta(days=1, hours=2), 0.8),  # Tomorrow - high score
            (now + timedelta(days=7), 0.4),  # Next week - medium score  
            (now + timedelta(days=60), 0.2),  # Far future - low score
            (now - timedelta(days=1), 0.0),  # Past - zero score
        ]

        for event_date, expected_min_score in test_cases:
            score = result_ranker._calculate_date_score(event_date)
            if expected_min_score == 0.0:
                assert score == 0.0
            else:
                # More generous tolerance since dates are calculated relative to now
                assert score >= expected_min_score - 0.3

    def test_diversity_boost(self, result_ranker):
        """Test diversity boosting."""
        results = [
            SearchResult("evt_1", "Jazz 1", datetime.now(), "Venue A", 20.0, 
                        category="music", relevance_score=0.9),
            SearchResult("evt_2", "Jazz 2", datetime.now(), "Venue A", 25.0,
                        category="music", relevance_score=0.8),
            SearchResult("evt_3", "Art Show", datetime.now(), "Venue B", 15.0,
                        category="arts", relevance_score=0.7),
        ]

        diversified = result_ranker.boost_diverse_results(results)

        # Should still have same number of results
        assert len(diversified) == 3
        
        # Art show might get boosted due to diversity
        # (exact scoring depends on diversity factor)
        assert diversified[0].event_id in ["evt_1", "evt_3"]


@pytest.mark.asyncio
async def test_search_performance_boundaries():
    """Test that search stays within performance boundaries."""
    # This would be an integration test with real ChromaDB
    # For now, we test the structure
    
    # Mock a large result set processing
    mock_results = Mock()
    mock_results.ids = [["evt_" + str(i) for i in range(100)]]
    mock_results.metadatas = [[
        {
            "id": f"evt_{i}",
            "title": f"Event {i}",
            "date": "2024-03-15T20:00:00",
            "venue": f"Venue {i}",
            "price": 20.0 + (i % 30)
        } for i in range(100)
    ]]
    mock_results.distances = [[0.1 + (i * 0.01) for i in range(100)]]

    # Process results should complete quickly
    engine = UnifiedSearchEngine(Mock())
    engine.result_ranker = ResultRanker()
    
    request = SearchRequest(query="test", limit=20)
    
    start_time = datetime.now()
    results = engine._process_results(mock_results, request)
    processing_time = (datetime.now() - start_time).total_seconds() * 1000

    # Should process 100 results in under 50ms
    assert processing_time < 50
    assert len(results) == 100
    assert all(r.relevance_score >= 0 for r in results)
