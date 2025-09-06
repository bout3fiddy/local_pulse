"""
Tests for HistorySearcher - Semantic Search Through Past Conversations

Purpose:
    Test suite for HistorySearcher covering semantic search, query expansion,
    result ranking, and privacy filtering.

Test Coverage:
    - Search functionality (semantic, keyword, hybrid)
    - Query expansion and entity extraction
    - Result ranking and relevance scoring
    - Privacy filtering and content sanitization
    - Specialized search methods

Navigation Guide:
    1. Setup and fixtures (lines 50-100)
    2. Basic search tests (lines 101-200)
    3. Query expansion tests (lines 201-300)
    4. Result ranking tests (lines 301-400)
    5. Privacy filtering tests (lines 401-500)
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta

from de_onderbuik_v4.core.conversation.history_search import (
    HistorySearcher,
    SearchQuery,
    SearchResult,
    SearchResponse,
    QueryExpander,
    ResultRanker,
    PrivacyFilter,
    SEARCH_CONFIG
)
from de_onderbuik_v4.core.collections.conversations_collection import ConversationsCollection

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_conversations_collection():
    """Mock conversations collection."""
    collection = Mock(spec=ConversationsCollection)
    
    # Mock conversation data
    mock_conv1 = Mock()
    mock_conv1.id = "conv_123"
    mock_conv1.summary = "User searched for jazz concerts in Amsterdam"
    mock_conv1.created_at = datetime.now() - timedelta(days=1)
    mock_conv1.user_id = "usr_test_123"
    mock_conv1.messages = [
        {"role": "user", "content": "Find jazz concerts"},
        {"role": "assistant", "content": "Here are some jazz concerts"}
    ]
    
    mock_conv2 = Mock()
    mock_conv2.id = "conv_456"
    mock_conv2.summary = "User asked about rock festivals"
    mock_conv2.created_at = datetime.now() - timedelta(days=7)
    mock_conv2.user_id = "usr_test_123"
    mock_conv2.messages = [
        {"role": "user", "content": "Any rock festivals?"},
        {"role": "assistant", "content": "Yes, there are several rock festivals"}
    ]
    
    collection.find_similar = AsyncMock(return_value=[mock_conv1, mock_conv2])
    collection.get_user_conversations = AsyncMock(return_value=[mock_conv1, mock_conv2])
    collection.get_conversation = AsyncMock(return_value=mock_conv1)
    
    return collection

@pytest.fixture
def history_searcher(mock_conversations_collection):
    """HistorySearcher instance with mocked dependencies."""
    return HistorySearcher(mock_conversations_collection)

@pytest.fixture
def sample_search_query():
    """Sample search query."""
    return SearchQuery(
        original_query="jazz concerts",
        expanded_terms=["music", "show", "performance"],
        entity_filters={"location": ["amsterdam"]},
        time_filters={"expression": "tonight"},
        category_filters=["music"],
        search_type="hybrid"
    )

@pytest.fixture
def sample_search_results():
    """Sample search results."""
    return [
        SearchResult(
            conversation_id="conv_123",
            summary="Jazz concert discussion",
            relevance_score=0.8,
            recency_score=0.9,
            final_score=0.85,
            created_at=datetime.now() - timedelta(days=1),
            turn_count=4,
            entities=["jazz", "concert", "amsterdam"],
            excerpt="User searched for jazz concerts in Amsterdam"
        ),
        SearchResult(
            conversation_id="conv_456",
            summary="Rock festival inquiry",
            relevance_score=0.6,
            recency_score=0.7,
            final_score=0.65,
            created_at=datetime.now() - timedelta(days=7),
            turn_count=2,
            entities=["rock", "festival"],
            excerpt="User asked about rock festivals"
        )
    ]

# ============================================================================
# BASIC SEARCH TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_search_basic(history_searcher, mock_conversations_collection):
    """Test basic search functionality."""
    # Execute
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="jazz concerts",
        limit=10,
        search_type="hybrid"
    )
    
    # Assert
    assert isinstance(response, SearchResponse)
    assert response.query.original_query == "jazz concerts"
    assert len(response.results) <= 10
    assert response.search_time_ms > 0
    assert response.total_found >= 0

@pytest.mark.asyncio
async def test_search_semantic(history_searcher, mock_conversations_collection):
    """Test semantic search."""
    # Execute
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="music events",
        search_type="semantic"
    )
    
    # Assert
    assert response.query.search_type == "semantic"
    mock_conversations_collection.find_similar.assert_called_once()

@pytest.mark.asyncio
async def test_search_keyword(history_searcher, mock_conversations_collection):
    """Test keyword search."""
    # Execute
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="jazz",
        search_type="keyword"
    )
    
    # Assert
    assert response.query.search_type == "keyword"
    mock_conversations_collection.get_user_conversations.assert_called_once()

@pytest.mark.asyncio
async def test_search_hybrid(history_searcher, mock_conversations_collection):
    """Test hybrid search combining semantic and keyword."""
    # Execute
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="concerts",
        search_type="hybrid"
    )
    
    # Assert
    assert response.query.search_type == "hybrid"
    # Should call both semantic and keyword search methods
    mock_conversations_collection.find_similar.assert_called_once()
    mock_conversations_collection.get_user_conversations.assert_called_once()

@pytest.mark.asyncio
async def test_search_empty_query(history_searcher):
    """Test search with empty query."""
    # Execute & Assert
    with pytest.raises(ValueError, match="Search query cannot be empty"):
        await history_searcher.search(
            user_id="usr_test_123",
            query="",
            search_type="hybrid"
        )

@pytest.mark.asyncio
async def test_search_with_filters(history_searcher, mock_conversations_collection):
    """Test search with additional filters."""
    # Execute
    filters = {
        "date_range": {
            "start": (datetime.now() - timedelta(days=30)).isoformat(),
            "end": datetime.now().isoformat()
        },
        "min_turns": 2
    }
    
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="events",
        filters=filters
    )
    
    # Assert
    assert response.filters_applied == filters

# ============================================================================
# SPECIALIZED SEARCH TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_search_by_topic(history_searcher, mock_conversations_collection):
    """Test searching by topic."""
    # Execute
    results = await history_searcher.search_by_topic(
        user_id="usr_test_123",
        topic="jazz",
        limit=5
    )
    
    # Assert
    assert len(results) <= 5
    mock_conversations_collection.find_similar.assert_called_once()

@pytest.mark.asyncio
async def test_search_by_entity(history_searcher, mock_conversations_collection):
    """Test searching by entity."""
    # Execute
    results = await history_searcher.search_by_entity(
        user_id="usr_test_123",
        entity="Amsterdam",
        limit=5
    )
    
    # Assert
    assert len(results) <= 5

@pytest.mark.asyncio
async def test_search_by_date_range(history_searcher, mock_conversations_collection):
    """Test searching by date range."""
    # Execute
    start_date = datetime.now() - timedelta(days=30)
    end_date = datetime.now()
    
    results = await history_searcher.search_by_date_range(
        user_id="usr_test_123",
        start_date=start_date,
        end_date=end_date,
        limit=10
    )
    
    # Assert
    assert len(results) <= 10

@pytest.mark.asyncio
async def test_find_similar_conversations(history_searcher, mock_conversations_collection):
    """Test finding similar conversations."""
    # Execute
    results = await history_searcher.find_similar_conversations(
        conversation_id="conv_123",
        limit=5
    )
    
    # Assert
    assert len(results) <= 5
    mock_conversations_collection.get_conversation.assert_called_once_with("conv_123")

@pytest.mark.asyncio
async def test_find_similar_conversations_not_found(history_searcher, mock_conversations_collection):
    """Test finding similar conversations when reference not found."""
    # Setup
    mock_conversations_collection.get_conversation.return_value = None
    
    # Execute
    results = await history_searcher.find_similar_conversations(
        conversation_id="nonexistent",
        limit=5
    )
    
    # Assert
    assert results == []

# ============================================================================
# QUERY EXPANSION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_query_expander_basic():
    """Test basic query expansion."""
    expander = QueryExpander()
    
    # Execute
    expanded = await expander.expand("concert", "semantic")
    
    # Assert
    assert expanded.original_query == "concert"
    assert expanded.search_type == "semantic"
    assert "show" in expanded.expanded_terms or "performance" in expanded.expanded_terms

@pytest.mark.asyncio
async def test_query_expander_with_location():
    """Test query expansion with location."""
    expander = QueryExpander()
    
    # Execute
    expanded = await expander.expand("events in Amsterdam", "hybrid")
    
    # Assert
    assert "Amsterdam" in expanded.entity_filters.get("location", [])
    assert len(expanded.expanded_terms) > 0

@pytest.mark.asyncio
async def test_query_expander_with_time():
    """Test query expansion with time expressions."""
    expander = QueryExpander()
    
    # Execute
    expanded = await expander.expand("concerts tonight", "keyword")
    
    # Assert
    assert expanded.time_filters.get("expression") == "tonight"
    assert "today" in expanded.expanded_terms or "this evening" in expanded.expanded_terms

@pytest.mark.asyncio
async def test_query_expander_disabled():
    """Test query expansion when disabled."""
    expander = QueryExpander()
    
    # Mock config to disable expansion
    with patch.dict(SEARCH_CONFIG, {'expand_queries': False}):
        expanded = await expander.expand("concert", "semantic")
    
    # Assert
    assert len(expanded.expanded_terms) == 0
    assert len(expanded.entity_filters) == 0

# ============================================================================
# RESULT RANKING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_result_ranker_basic(sample_search_results, sample_search_query):
    """Test basic result ranking."""
    ranker = ResultRanker()
    
    # Execute
    ranked = await ranker.rank(sample_search_results, sample_search_query)
    
    # Assert
    assert len(ranked) <= len(sample_search_results)
    # Results should be sorted by final score (descending)
    for i in range(len(ranked) - 1):
        assert ranked[i].final_score >= ranked[i + 1].final_score

@pytest.mark.asyncio
async def test_result_ranker_recency_calculation(sample_search_results, sample_search_query):
    """Test recency score calculation."""
    ranker = ResultRanker()
    
    # Execute
    ranked = await ranker.rank(sample_search_results, sample_search_query)
    
    # Assert
    for result in ranked:
        assert 0 <= result.recency_score <= 1
        assert result.final_score > 0
    
    # More recent results should have higher recency scores
    if len(ranked) >= 2:
        recent_result = next(r for r in ranked if r.conversation_id == "conv_123")
        older_result = next(r for r in ranked if r.conversation_id == "conv_456")
        assert recent_result.recency_score >= older_result.recency_score

@pytest.mark.asyncio
async def test_result_ranker_minimum_relevance(sample_search_query):
    """Test filtering by minimum relevance score."""
    ranker = ResultRanker()
    
    # Create results with low relevance scores
    low_relevance_results = [
        SearchResult(
            conversation_id="conv_low",
            summary="Irrelevant conversation",
            relevance_score=0.1,  # Below threshold
            recency_score=0.0,
            final_score=0.0,
            created_at=datetime.now(),
            turn_count=1,
            entities=[],
            excerpt="Not relevant"
        )
    ]
    
    # Execute
    ranked = await ranker.rank(low_relevance_results, sample_search_query)
    
    # Assert - should filter out low relevance results
    assert len(ranked) == 0

# ============================================================================
# PRIVACY FILTER TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_privacy_filter_basic(sample_search_results):
    """Test basic privacy filtering."""
    privacy_filter = PrivacyFilter()
    
    # Execute
    filtered = await privacy_filter.filter_results(sample_search_results, "usr_test_123")
    
    # Assert
    assert len(filtered) == len(sample_search_results)
    for result in filtered:
        assert len(result.excerpt) <= SEARCH_CONFIG['max_excerpt_length']

@pytest.mark.asyncio
async def test_privacy_filter_sensitive_content():
    """Test filtering of sensitive content."""
    privacy_filter = PrivacyFilter()
    
    # Create result with sensitive content
    sensitive_result = SearchResult(
        conversation_id="conv_sensitive",
        summary="User shared email test@example.com and card 1234 5678 9012 3456",
        relevance_score=0.8,
        recency_score=0.9,
        final_score=0.85,
        created_at=datetime.now(),
        turn_count=2,
        entities=[],
        excerpt="Contact me at test@example.com with card 1234 5678 9012 3456"
    )
    
    # Execute
    filtered = await privacy_filter.filter_results([sensitive_result], "usr_test_123")
    
    # Assert
    result = filtered[0]
    assert "[EMAIL]" in result.summary
    assert "[CARD]" in result.summary
    assert "test@example.com" not in result.summary
    assert "1234 5678 9012 3456" not in result.summary

def test_privacy_filter_contains_sensitive_content():
    """Test sensitive content detection."""
    privacy_filter = PrivacyFilter()
    
    # Test email detection
    assert privacy_filter._contains_sensitive_content("Contact me at test@example.com")
    
    # Test credit card detection
    assert privacy_filter._contains_sensitive_content("My card is 1234 5678 9012 3456")
    
    # Test clean content
    assert not privacy_filter._contains_sensitive_content("This is clean content")

def test_privacy_filter_sanitize_content():
    """Test content sanitization."""
    privacy_filter = PrivacyFilter()
    
    # Test email sanitization
    sanitized = privacy_filter._sanitize_content("Email me at test@example.com")
    assert sanitized == "Email me at [EMAIL]"
    
    # Test credit card sanitization
    sanitized = privacy_filter._sanitize_content("Card: 1234 5678 9012 3456")
    assert sanitized == "Card: [CARD]"

# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_search_error_handling(history_searcher, mock_conversations_collection):
    """Test search error handling."""
    # Setup - make collection methods fail
    mock_conversations_collection.find_similar.side_effect = Exception("Search failed")
    mock_conversations_collection.get_user_conversations.side_effect = Exception("Search failed")
    
    # Execute - should return empty results instead of raising
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="test query"
    )
    
    # Assert
    assert response.results == []
    assert response.total_found == 0
    assert response.search_time_ms == 0

@pytest.mark.asyncio
async def test_find_similar_error_handling(history_searcher, mock_conversations_collection):
    """Test find similar conversations error handling."""
    # Setup
    mock_conversations_collection.get_conversation.side_effect = Exception("DB error")
    
    # Execute
    results = await history_searcher.find_similar_conversations("conv_123")
    
    # Assert
    assert results == []

# ============================================================================
# PERFORMANCE TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_search_performance(history_searcher, mock_conversations_collection):
    """Test search performance."""
    # Execute
    start_time = datetime.now()
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="test query",
        limit=10
    )
    end_time = datetime.now()
    
    # Assert
    search_time = (end_time - start_time).total_seconds() * 1000
    assert search_time < 1000  # Should complete within 1 second
    assert response.search_time_ms > 0

# ============================================================================
# INTEGRATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_complete_search_flow(history_searcher, mock_conversations_collection):
    """Test complete search flow from query to results."""
    # Execute
    response = await history_searcher.search(
        user_id="usr_test_123",
        query="jazz concerts in Amsterdam tonight",
        search_type="hybrid",
        limit=5,
        filters={"min_turns": 1}
    )
    
    # Assert
    assert isinstance(response, SearchResponse)
    assert response.query.original_query == "jazz concerts in Amsterdam tonight"
    assert len(response.query.expanded_terms) > 0
    assert len(response.results) <= 5
    assert response.search_time_ms > 0
    
    # Verify query expansion worked
    assert any(entity in ["Amsterdam", "amsterdam"] for entity in response.query.entity_filters.get("location", []))
    
    # Verify results are properly formatted
    for result in response.results:
        assert result.conversation_id
        assert result.summary
        assert 0 <= result.relevance_score <= 1
        assert 0 <= result.recency_score <= 1
        assert result.final_score > 0
