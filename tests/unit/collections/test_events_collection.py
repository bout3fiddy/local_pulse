"""
Test Events Collection - Comprehensive Event Storage Tests

Purpose:
    Validate EventsCollection CRUD operations, search functionality,
    and batch processing capabilities.

Test Coverage:
    - Event CRUD operations (create, read, update, delete)
    - Semantic and metadata search
    - Batch operations and performance
    - Edge cases and error handling
    - Data consistency and validation

Navigation Guide:
    1. Setup and fixtures (lines 30-80)
    2. CRUD operation tests (lines 81-200)
    3. Search functionality tests (lines 201-300)
    4. Batch operation tests (lines 301-400)
    5. Edge cases and error handling (lines 401-500)

Design Decisions:
    - Mock ChromaDB for fast, isolated tests
    - Comprehensive test data fixtures
    - Performance boundary validation
    - Error condition coverage

Dependencies:
    - Used by: CI/CD pipeline, development testing
    - Depends on: pytest, mock, datetime
    - External: None (fully mocked)
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta
from decimal import Decimal

from de_onderbuik_v4.core.collections.events_collection import EventsCollection
from de_onderbuik_v4.core.models.event_model import EventModel, EventStatus, EventCategory, PriceType
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_db_manager():
    """Create mock database manager."""
    manager = Mock(spec=ChromaDBManager)
    manager.get_collection = AsyncMock()
    return manager

@pytest.fixture
def mock_collection():
    """Create mock ChromaDB collection."""
    collection = AsyncMock()
    collection.add = AsyncMock()
    collection.get = AsyncMock()
    collection.query = AsyncMock()
    collection.update = AsyncMock()
    collection.delete = AsyncMock()
    collection.count = AsyncMock(return_value=0)
    return collection

@pytest.fixture
async def events_collection(mock_db_manager, mock_collection):
    """Create events collection with mocked dependencies."""
    mock_db_manager.get_collection.return_value = mock_collection
    
    collection = EventsCollection(mock_db_manager)
    await collection.initialize()
    
    return collection

@pytest.fixture
def sample_event():
    """Create sample event for testing."""
    return EventModel(
        title="Jazz Night at Paradiso",
        date=datetime(2025, 3, 15, 21, 0),
        venue="Paradiso Amsterdam",
        description="Amazing jazz performance",
        category=EventCategory.MUSIC,
        city="Amsterdam",
        price=25.00,
        price_type=PriceType.FIXED,
        artists=["John Coltrane Tribute Band"],
        tags=["jazz", "live music", "amsterdam"]
    )

@pytest.fixture
def sample_events():
    """Create list of sample events for batch testing."""
    events = []
    for i in range(5):
        event = EventModel(
            title=f"Event {i}",
            date=datetime(2025, 3, 15 + i, 20, 0),
            venue=f"Venue {i}",
            category=EventCategory.MUSIC,
            price=float(20 + i * 5)
        )
        events.append(event)
    return events

# ============================================================================
# CRUD OPERATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_add_event_success(events_collection, sample_event, mock_collection):
    """Test successful event addition."""
    # Get the collection instance
    collection = await events_collection
    
    # Act
    event_id = await collection.add_event(sample_event)
    
    # Assert
    assert event_id == sample_event.id
    mock_collection.add.assert_called_once()
    
    # Verify call arguments
    call_args = mock_collection.add.call_args
    assert call_args.kwargs['ids'] == [sample_event.id]
    assert len(call_args.kwargs['documents']) == 1
    assert len(call_args.kwargs['metadatas']) == 1

@pytest.mark.asyncio
async def test_add_event_generates_id(events_collection, mock_collection):
    """Test that events without ID get auto-generated ID."""
    # Arrange
    event_data = {
        "title": "Test Event",
        "date": datetime(2025, 3, 15, 20, 0),
        "venue": "Test Venue"
    }
    event = EventModel(**event_data)
    
    # Act
    event_id = await events_collection.add_event(event)
    
    # Assert
    assert event_id.startswith("evt_")
    assert len(event_id) == 16  # evt_ + 12 char hash

@pytest.mark.asyncio
async def test_add_events_batch_success(events_collection, sample_events, mock_collection):
    """Test successful batch event addition."""
    # Act
    event_ids = await events_collection.add_events_batch(sample_events)
    
    # Assert
    assert len(event_ids) == 5
    assert all(id.startswith("evt_") for id in event_ids)
    mock_collection.add.assert_called_once()
    
    # Verify batch call
    call_args = mock_collection.add.call_args
    assert len(call_args.kwargs['ids']) == 5
    assert len(call_args.kwargs['documents']) == 5
    assert len(call_args.kwargs['metadatas']) == 5

@pytest.mark.asyncio
async def test_add_events_batch_empty_list(events_collection):
    """Test batch addition with empty list."""
    # Act
    event_ids = await events_collection.add_events_batch([])
    
    # Assert
    assert event_ids == []

@pytest.mark.asyncio
async def test_get_event_success(events_collection, sample_event, mock_collection):
    """Test successful event retrieval."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_event.id],
        metadatas=[sample_event.to_metadata()],
        documents=[sample_event.to_document()]
    )
    
    # Act
    retrieved_event = await events_collection.get_event(sample_event.id)
    
    # Assert
    assert retrieved_event is not None
    assert retrieved_event.id == sample_event.id
    assert retrieved_event.title == sample_event.title
    assert retrieved_event.venue == sample_event.venue

@pytest.mark.asyncio
async def test_get_event_not_found(events_collection, mock_collection):
    """Test event retrieval when event doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[], documents=[])
    
    # Act
    retrieved_event = await events_collection.get_event("nonexistent_id")
    
    # Assert
    assert retrieved_event is None

@pytest.mark.asyncio
async def test_update_event_success(events_collection, sample_event, mock_collection):
    """Test successful event update."""
    # Arrange
    sample_event.title = "Updated Jazz Night"
    sample_event.price = 30.00
    
    # Act
    success = await events_collection.update_event(sample_event)
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()
    
    # Verify update call
    call_args = mock_collection.update.call_args
    assert call_args.kwargs['ids'] == [sample_event.id]

@pytest.mark.asyncio
async def test_delete_event_soft_delete(events_collection, sample_event, mock_collection):
    """Test soft delete (status change to cancelled)."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_event.id],
        metadatas=[sample_event.to_metadata()],
        documents=[sample_event.to_document()]
    )
    
    # Act
    success = await events_collection.delete_event(sample_event.id)
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_delete_event_not_found(events_collection, mock_collection):
    """Test delete when event doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[], documents=[])
    
    # Act
    success = await events_collection.delete_event("nonexistent_id")
    
    # Assert
    assert success is False

# ============================================================================
# SEARCH FUNCTIONALITY TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_search_with_query(events_collection, sample_event, mock_collection):
    """Test semantic search with query text."""
    # Arrange
    mock_collection.query.return_value = Mock(
        ids=[[sample_event.id]],
        metadatas=[[sample_event.to_metadata()]],
        documents=[[sample_event.to_document()]],
        distances=[[0.1]]
    )
    
    # Act
    results = await events_collection.search(query="jazz music", limit=10)
    
    # Assert
    assert len(results) == 1
    assert results[0].title == sample_event.title
    mock_collection.query.assert_called_once()
    
    # Verify query parameters
    call_args = mock_collection.query.call_args
    assert call_args.kwargs['query_texts'] == ["jazz music"]
    assert call_args.kwargs['n_results'] == 10

@pytest.mark.asyncio
async def test_search_with_filters(events_collection, sample_event, mock_collection):
    """Test search with metadata filters."""
    # Arrange
    mock_collection.query.return_value = Mock(
        ids=[[sample_event.id]],
        metadatas=[[sample_event.to_metadata()]],
        documents=[[sample_event.to_document()]],
        distances=[[0.1]]
    )
    
    filters = {
        "city": "Amsterdam",
        "price": {"$lte": 30}
    }
    
    # Act
    results = await events_collection.search(filters=filters, limit=5)
    
    # Assert
    assert len(results) == 1
    mock_collection.query.assert_called_once()
    
    # Verify filters
    call_args = mock_collection.query.call_args
    assert "where" in call_args.kwargs
    where_clause = call_args.kwargs["where"]
    assert where_clause["city"]["$eq"] == "Amsterdam"
    assert where_clause["price"]["$lte"] == 30

@pytest.mark.asyncio
async def test_search_combined_query_and_filters(events_collection, mock_collection):
    """Test search with both semantic query and metadata filters."""
    # Arrange
    mock_collection.query.return_value = Mock(
        ids=[[]],
        metadatas=[[]],
        documents=[[]],
        distances=[[]]
    )
    
    # Act
    results = await events_collection.search(
        query="live music",
        filters={"category": "music"},
        limit=20
    )
    
    # Assert
    assert len(results) == 0
    mock_collection.query.assert_called_once()
    
    # Verify both query and filters
    call_args = mock_collection.query.call_args
    assert call_args.kwargs['query_texts'] == ["live music"]
    assert "where" in call_args.kwargs

@pytest.mark.asyncio
async def test_find_upcoming_events(events_collection, mock_collection):
    """Test finding upcoming events."""
    # Arrange
    mock_collection.query.return_value = Mock(
        ids=[[]],
        metadatas=[[]],
        documents=[[]],
        distances=[[]]
    )
    
    # Act
    results = await events_collection.find_upcoming(days=7, city="Amsterdam")
    
    # Assert
    assert len(results) == 0
    mock_collection.query.assert_called_once()
    
    # Verify date filters
    call_args = mock_collection.query.call_args
    where_clause = call_args.kwargs["where"]
    assert "$gte" in where_clause["date"]
    assert "$lte" in where_clause["date"]
    assert where_clause["city"]["$eq"] == "Amsterdam"
    assert where_clause["status"]["$eq"] == EventStatus.PUBLISHED.value

@pytest.mark.asyncio
async def test_search_empty_results(events_collection, mock_collection):
    """Test search with no results."""
    # Arrange
    mock_collection.query.return_value = Mock(
        ids=[[]],
        metadatas=[[]],
        documents=[[]],
        distances=[[]]
    )
    
    # Act
    results = await events_collection.search(query="nonexistent event")
    
    # Assert
    assert len(results) == 0

# ============================================================================
# EDGE CASES AND ERROR HANDLING
# ============================================================================

@pytest.mark.asyncio
async def test_search_with_malformed_metadata(events_collection, mock_collection):
    """Test handling of malformed metadata in search results."""
    # Arrange
    malformed_metadata = {
        "id": "evt_test",
        "title": "Test Event",
        "date": "invalid-date",  # Invalid date format
        "venue": "Test Venue"
    }
    
    mock_collection.query.return_value = Mock(
        ids=[["evt_test"]],
        metadatas=[[malformed_metadata]],
        documents=[["test document"]],
        distances=[[0.1]]
    )
    
    # Act
    results = await events_collection.search(query="test")
    
    # Assert
    assert len(results) == 0  # Should skip malformed events

@pytest.mark.asyncio
async def test_get_stats(events_collection, mock_collection):
    """Test collection statistics retrieval."""
    # Arrange
    mock_collection.count.return_value = 42
    
    # Act
    stats = await events_collection.get_stats()
    
    # Assert
    assert stats["total_events"] == 42
    assert "published" in stats
    assert "cities" in stats
    assert "categories" in stats

@pytest.mark.asyncio
async def test_build_where_clause_simple(events_collection):
    """Test where clause building with simple filters."""
    # Arrange
    filters = {"city": "Amsterdam", "category": "music"}
    
    # Act
    where_clause = events_collection._build_where_clause(filters)
    
    # Assert
    assert where_clause["city"]["$eq"] == "Amsterdam"
    assert where_clause["category"]["$eq"] == "music"

@pytest.mark.asyncio
async def test_build_where_clause_operators(events_collection):
    """Test where clause building with operators."""
    # Arrange
    filters = {
        "price": {"$lte": 50, "$gte": 10},
        "date": {"$gte": "2025-01-01"}
    }
    
    # Act
    where_clause = events_collection._build_where_clause(filters)
    
    # Assert
    assert where_clause["price"]["$lte"] == 50
    assert where_clause["price"]["$gte"] == 10
    assert where_clause["date"]["$gte"] == "2025-01-01"

# ============================================================================
# PERFORMANCE AND VALIDATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_event_model_validation():
    """Test EventModel validation rules."""
    # Test valid event
    valid_event = EventModel(
        title="Valid Event",
        date=datetime(2025, 3, 15, 20, 0),
        venue="Valid Venue"
    )
    assert valid_event.id.startswith("evt_")
    
    # Test validation errors
    with pytest.raises(ValueError):
        EventModel(
            title="",  # Empty title should fail
            date=datetime(2025, 3, 15, 20, 0),
            venue="Valid Venue"
        )

@pytest.mark.asyncio
async def test_event_metadata_serialization(sample_event):
    """Test event metadata serialization."""
    metadata = sample_event.to_metadata()
    
    # Verify required fields
    assert metadata["id"] == sample_event.id
    assert metadata["title"] == sample_event.title
    assert metadata["venue"] == sample_event.venue
    assert metadata["city"] == sample_event.city
    assert metadata["price"] == sample_event.price
    
    # Verify flattened lists
    assert metadata["artists"] == "John Coltrane Tribute Band"
    assert metadata["tags"] == "jazz,live music,amsterdam"

@pytest.mark.asyncio
async def test_event_document_generation(sample_event):
    """Test searchable document generation."""
    document = sample_event.to_document()
    
    # Verify document contains searchable content
    assert "Jazz Night at Paradiso" in document
    assert "Paradiso Amsterdam" in document
    assert "Amsterdam" in document
    assert "John Coltrane Tribute Band" in document
    assert "jazz" in document
    assert "€25.0" in document
    assert "March 15, 2025" in document
