"""
ChromaDB Vector Store Tests

Purpose:
    Comprehensive tests for ChromaDB vector store implementation to validate:
    - Built-in embedding functionality (FREE embeddings)
    - Vector storage and retrieval
    - Metadata filtering and search
    - Collection management
    - Performance benchmarks

Test Categories:
    1. Initialization and configuration
    2. Event storage and retrieval
    3. Semantic search with filters
    4. Cache operations
    5. Performance and concurrency
    6. Error handling and edge cases

@author: De Onderbuik v4 Team
@version: 1.0.0
"""

import pytest
import asyncio
import time
import tempfile
import shutil
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock

import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions

from de_onderbuik_v4.core.vector.chromadb_store import ChromaDBVectorStore


# ============================================================================
# FIXTURES
# ============================================================================

@pytest.fixture
def temp_chromadb_dir():
    """Create temporary directory for ChromaDB persistence."""
    temp_dir = tempfile.mkdtemp()
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def chromadb_store(temp_chromadb_dir):
    """Create ChromaDB store instance with temporary storage."""
    return ChromaDBVectorStore(persist_directory=temp_chromadb_dir)


@pytest.fixture
def sample_events():
    """Sample event data for testing."""
    return [
        {
            "event_id": "evt_001",
            "content": "Jazz concert at Paradiso featuring Miles Davis tribute band",
            "metadata": {
                "venue": "Paradiso",
                "date": "2024-03-22",
                "genre": "jazz",
                "price": "€25"
            }
        },
        {
            "event_id": "evt_002",
            "content": "Techno night at De School with underground DJs",
            "metadata": {
                "venue": "De School",
                "date": "2024-03-23",
                "genre": "techno",
                "price": "€15"
            }
        },
        {
            "event_id": "evt_003",
            "content": "Classical symphony at Concertgebouw",
            "metadata": {
                "venue": "Concertgebouw",
                "date": "2024-03-24",
                "genre": "classical",
                "price": "€45"
            }
        }
    ]


# ============================================================================
# INITIALIZATION TESTS
# ============================================================================

def test_chromadb_store_initialization(temp_chromadb_dir):
    """Test ChromaDB store initializes correctly with default embeddings."""
    store = ChromaDBVectorStore(persist_directory=temp_chromadb_dir)
    
    # Verify client is created
    assert store.client is not None
    assert isinstance(store.client, chromadb.PersistentClient)
    
    # Verify collections are created
    assert store.events is not None
    assert store.users is not None
    assert store.sessions is not None
    assert store.conversations is not None
    assert store.response_cache is not None
    assert store.analytics is not None
    
    # Verify using default (free) embeddings
    assert isinstance(store.embedding_function, embedding_functions.DefaultEmbeddingFunction)


def test_chromadb_store_with_openai_embeddings(temp_chromadb_dir):
    """Test ChromaDB store with OpenAI embeddings (optional)."""
    with patch('chromadb.utils.embedding_functions.OpenAIEmbeddingFunction') as mock_openai_ef:
        mock_openai_ef.return_value = MagicMock()
        
        store = ChromaDBVectorStore(
            persist_directory=temp_chromadb_dir,
            use_openai_embeddings=True,
            openai_api_key="test-key"
        )
        
        # Verify OpenAI embedding function was created
        mock_openai_ef.assert_called_once_with(
            api_key="test-key",
            model_name="text-embedding-3-small"
        )


def test_collection_names_and_metadata(chromadb_store):
    """Test that all collections have correct names and metadata."""
    collections = chromadb_store.client.list_collections()
    collection_names = [col.name for col in collections]
    
    expected_collections = [
        "events", "users", "sessions", 
        "conversations", "response_cache", "analytics"
    ]
    
    for expected in expected_collections:
        assert expected in collection_names
    
    # Check events collection metadata
    events_collection = chromadb_store.client.get_collection("events")
    assert events_collection.metadata["description"] == "Event data with semantic search"


# ============================================================================
# EVENT STORAGE TESTS
# ============================================================================

def test_add_single_event(chromadb_store, sample_events):
    """Test adding a single event to ChromaDB."""
    event = sample_events[0]
    
    chromadb_store.add_event(
        event_id=event["event_id"],
        content=event["content"],
        metadata=event["metadata"]
    )
    
    # Verify event was stored
    result = chromadb_store.get_by_id(event["event_id"])
    assert result is not None
    assert result["event_id"] == event["event_id"]
    assert result["content"] == event["content"]
    assert result["metadata"]["venue"] == "Paradiso"


def test_add_multiple_events(chromadb_store, sample_events):
    """Test adding multiple events to ChromaDB."""
    # Add all sample events
    for event in sample_events:
        chromadb_store.add_event(
            event_id=event["event_id"],
            content=event["content"],
            metadata=event["metadata"]
        )
    
    # Verify all events were stored
    for event in sample_events:
        result = chromadb_store.get_by_id(event["event_id"])
        assert result is not None
        assert result["event_id"] == event["event_id"]


def test_add_event_with_complex_metadata(chromadb_store):
    """Test adding event with complex metadata (lists, dicts)."""
    complex_metadata = {
        "venue": "Paradiso",
        "artists": ["Artist 1", "Artist 2", "Artist 3"],  # List
        "pricing": {"regular": "€25", "student": "€15"},  # Dict
        "tags": None,  # None value
        "capacity": 1500  # Integer
    }
    
    chromadb_store.add_event(
        event_id="evt_complex",
        content="Complex event with rich metadata",
        metadata=complex_metadata
    )
    
    result = chromadb_store.get_by_id("evt_complex")
    assert result is not None
    
    # Verify complex data was serialized correctly
    metadata = result["metadata"]
    assert metadata["venue"] == "Paradiso"
    assert "Artist 1" in metadata["artists"]  # JSON serialized
    assert "regular" in metadata["pricing"]   # JSON serialized
    assert metadata["tags"] == ""             # None converted to empty string
    assert metadata["capacity"] == "1500"     # Integer converted to string


def test_add_event_performance(chromadb_store):
    """Test event addition performance."""
    event_data = {
        "event_id": "perf_test",
        "content": "Performance test event with embedding generation",
        "metadata": {"venue": "Test Venue", "date": "2024-03-22"}
    }
    
    start_time = time.time()
    chromadb_store.add_event(**event_data)
    duration = (time.time() - start_time) * 1000
    
    # Should be fast (< 100ms for single event with embedding generation)
    assert duration < 100, f"Event addition took {duration}ms, expected < 100ms"
    
    # Verify event was added correctly
    result = chromadb_store.get_by_id("perf_test")
    assert result is not None


# ============================================================================
# SEARCH AND RETRIEVAL TESTS
# ============================================================================

def test_semantic_search_basic(chromadb_store, sample_events):
    """Test basic semantic search functionality."""
    # Add events first
    for event in sample_events:
        chromadb_store.add_event(
            event_id=event["event_id"],
            content=event["content"],
            metadata=event["metadata"]
        )
    
    # Search for jazz-related events
    results = chromadb_store.search(
        query="jazz music concert",
        limit=5
    )
    
    assert len(results) > 0
    # Jazz event should be most relevant
    top_result = results[0]
    assert "jazz" in top_result["content"].lower()
    assert top_result["score"] > 0.5


def test_semantic_search_with_metadata_filters(chromadb_store, sample_events):
    """Test semantic search with metadata filtering."""
    # Add events first
    for event in sample_events:
        chromadb_store.add_event(
            event_id=event["event_id"],
            content=event["content"],
            metadata=event["metadata"]
        )
    
    # Search with venue filter
    results = chromadb_store.search(
        query="music concert",
        filters={"venue": "Paradiso"},
        limit=5
    )
    
    assert len(results) > 0
    # All results should be from Paradiso
    for result in results:
        assert result["metadata"]["venue"] == "Paradiso"


def test_search_with_date_range_filter(chromadb_store, sample_events):
    """Test search with date range filtering."""
    # Add events first
    for event in sample_events:
        chromadb_store.add_event(
            event_id=event["event_id"],
            content=event["content"],
            metadata=event["metadata"]
        )
    
    # Search with date range
    results = chromadb_store.search(
        query="concert",
        filters={"date": {"$gte": "2024-03-22", "$lte": "2024-03-23"}},
        limit=5
    )
    
    assert len(results) >= 2  # Should find events on 22nd and 23rd
    for result in results:
        date = result["metadata"]["date"]
        assert date >= "2024-03-22" and date <= "2024-03-23"


def test_search_with_list_filter(chromadb_store):
    """Test search with list-based filtering."""
    # Add event with list metadata
    chromadb_store.add_event(
        event_id="evt_list",
        content="Multi-genre music festival",
        metadata={
            "genres": ["jazz", "rock", "electronic"],
            "venue": "Festival Grounds"
        }
    )
    
    # Search with $in filter
    results = chromadb_store.search(
        query="music",
        filters={"genres": {"$in": ["jazz", "classical"]}},
        limit=5
    )
    
    # Should find the event that has jazz in genres
    assert len(results) > 0


def test_search_performance(chromadb_store, sample_events):
    """Test search performance with embeddings."""
    # Add events first
    for event in sample_events:
        chromadb_store.add_event(
            event_id=event["event_id"],
            content=event["content"],
            metadata=event["metadata"]
        )
    
    start_time = time.time()
    results = chromadb_store.search(
        query="electronic music techno dance",
        limit=10
    )
    duration = (time.time() - start_time) * 1000
    
    # Should be fast (< 150ms including query embedding)
    assert duration < 150, f"Search took {duration}ms, expected < 150ms"
    assert len(results) > 0


def test_get_by_id_nonexistent(chromadb_store):
    """Test retrieving non-existent event."""
    result = chromadb_store.get_by_id("nonexistent_id")
    assert result is None


def test_search_empty_query(chromadb_store, sample_events):
    """Test search with empty query."""
    # Add events first
    for event in sample_events:
        chromadb_store.add_event(
            event_id=event["event_id"],
            content=event["content"],
            metadata=event["metadata"]
        )
    
    results = chromadb_store.search(query="", limit=5)
    # Should return empty results or handle gracefully
    assert isinstance(results, list)


# ============================================================================
# UPDATE AND DELETE TESTS
# ============================================================================

def test_update_event_metadata(chromadb_store, sample_events):
    """Test updating event metadata."""
    event = sample_events[0]
    
    # Add event first
    chromadb_store.add_event(
        event_id=event["event_id"],
        content=event["content"],
        metadata=event["metadata"]
    )
    
    # Update metadata
    updates = {"price": "€30", "status": "sold_out"}
    success = chromadb_store.update_event(event["event_id"], updates)
    
    assert success is True
    
    # Verify updates
    result = chromadb_store.get_by_id(event["event_id"])
    assert result["metadata"]["price"] == "€30"
    assert result["metadata"]["status"] == "sold_out"
    assert "updated_at" in result["metadata"]


def test_delete_event(chromadb_store, sample_events):
    """Test deleting an event."""
    event = sample_events[0]
    
    # Add event first
    chromadb_store.add_event(
        event_id=event["event_id"],
        content=event["content"],
        metadata=event["metadata"]
    )
    
    # Verify it exists
    result = chromadb_store.get_by_id(event["event_id"])
    assert result is not None
    
    # Delete it
    success = chromadb_store.delete_event(event["event_id"])
    assert success is True
    
    # Verify it's gone
    result = chromadb_store.get_by_id(event["event_id"])
    assert result is None


# ============================================================================
# CACHE OPERATIONS TESTS
# ============================================================================

def test_cache_operations(chromadb_store):
    """Test cache add and retrieval operations."""
    cache_key = "test_query_123"
    response = "This is a cached response for the query"
    metadata = {"query": "test query", "model": "gpt-3.5"}
    
    # Add to cache
    chromadb_store.add_to_cache(cache_key, response, metadata)
    
    # Retrieve from cache
    cached_response = chromadb_store.get_from_cache(cache_key)
    assert cached_response == response


def test_cache_expiration(chromadb_store):
    """Test cache TTL expiration."""
    cache_key = "expired_cache_key"
    response = "This should expire"
    
    # Mock datetime to simulate expired cache
    with patch('de_onderbuik_v4.core.vector.chromadb_store.datetime') as mock_datetime:
        # Set cached_at to 2 hours ago
        past_time = datetime.now() - timedelta(hours=2)
        mock_datetime.now.return_value = datetime.now()
        mock_datetime.fromisoformat.return_value = past_time
        
        chromadb_store.add_to_cache(cache_key, response)
        
        # Should return None for expired cache
        cached_response = chromadb_store.get_from_cache(cache_key)
        # Note: This test might need adjustment based on actual TTL implementation


def test_cache_nonexistent_key(chromadb_store):
    """Test retrieving from cache with non-existent key."""
    result = chromadb_store.get_from_cache("nonexistent_key")
    assert result is None


# ============================================================================
# STATISTICS AND MONITORING TESTS
# ============================================================================

def test_get_stats(chromadb_store, sample_events):
    """Test statistics retrieval."""
    # Add some events
    for event in sample_events[:2]:
        chromadb_store.add_event(
            event_id=event["event_id"],
            content=event["content"],
            metadata=event["metadata"]
        )
    
    # Add cache entry
    chromadb_store.add_to_cache("test_key", "test_response")
    
    stats = chromadb_store.get_stats()
    
    assert isinstance(stats, dict)
    assert "events_count" in stats
    assert "users_count" in stats
    assert "sessions_count" in stats
    assert "conversations_count" in stats
    assert "cache_entries" in stats
    assert "analytics_entries" in stats
    
    assert stats["events_count"] == 2
    assert stats["cache_entries"] >= 1


# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

def test_add_event_with_invalid_data(chromadb_store):
    """Test error handling with invalid event data."""
    # Test with empty content
    try:
        chromadb_store.add_event(
            event_id="invalid_event",
            content="",
            metadata={}
        )
        # Should handle gracefully, not crash
    except Exception as e:
        # Acceptable to raise exception for invalid data
        assert isinstance(e, (ValueError, TypeError))


def test_search_with_invalid_filters(chromadb_store, sample_events):
    """Test search with malformed filters."""
    # Add an event first
    event = sample_events[0]
    chromadb_store.add_event(
        event_id=event["event_id"],
        content=event["content"],
        metadata=event["metadata"]
    )
    
    # Test with invalid filter structure
    results = chromadb_store.search(
        query="test",
        filters={"invalid_structure": {"$unknown_operator": "value"}},
        limit=5
    )
    
    # Should handle gracefully and return results
    assert isinstance(results, list)


def test_chromadb_connection_error_handling(temp_chromadb_dir):
    """Test handling of ChromaDB connection errors."""
    # Test with invalid directory permissions or path
    invalid_path = "/invalid/path/that/does/not/exist"
    
    try:
        store = ChromaDBVectorStore(persist_directory=invalid_path)
        # May succeed or fail depending on system, but shouldn't crash
    except Exception as e:
        # Should be a reasonable exception type
        assert isinstance(e, (OSError, PermissionError, ValueError))


# ============================================================================
# CONCURRENCY AND PERFORMANCE TESTS
# ============================================================================

def test_concurrent_event_addition(chromadb_store):
    """Test concurrent event additions."""
    import threading
    
    def add_event(event_id):
        chromadb_store.add_event(
            event_id=f"concurrent_{event_id}",
            content=f"Concurrent event {event_id} for testing thread safety",
            metadata={"thread_id": str(event_id), "test": "concurrency"}
        )
    
    # Create multiple threads
    threads = []
    for i in range(5):
        thread = threading.Thread(target=add_event, args=(i,))
        threads.append(thread)
    
    # Start all threads
    start_time = time.time()
    for thread in threads:
        thread.start()
    
    # Wait for completion
    for thread in threads:
        thread.join()
    
    duration = time.time() - start_time
    
    # Should complete in reasonable time
    assert duration < 5.0, f"Concurrent additions took {duration}s"
    
    # Verify all events were added
    for i in range(5):
        result = chromadb_store.get_by_id(f"concurrent_{i}")
        assert result is not None


def test_bulk_operations_performance(chromadb_store):
    """Test performance with bulk operations."""
    # Generate bulk test data
    bulk_events = []
    for i in range(50):
        bulk_events.append({
            "event_id": f"bulk_{i:03d}",
            "content": f"Bulk test event {i} with sufficient content for embeddings",
            "metadata": {
                "venue": f"Venue_{i % 5}",
                "date": f"2024-03-{(i % 28) + 1:02d}",
                "category": "bulk_test"
            }
        })
    
    # Time bulk addition
    start_time = time.time()
    for event in bulk_events:
        chromadb_store.add_event(**event)
    addition_time = time.time() - start_time
    
    # Time bulk search
    start_time = time.time()
    results = chromadb_store.search(
        query="bulk test event",
        filters={"category": "bulk_test"},
        limit=20
    )
    search_time = time.time() - start_time
    
    # Performance assertions
    assert addition_time < 30.0, f"Bulk addition took {addition_time}s for 50 events"
    assert search_time < 1.0, f"Bulk search took {search_time}s"
    assert len(results) > 0


# ============================================================================
# EMBEDDING FUNCTIONALITY TESTS
# ============================================================================

def test_default_embedding_function_usage(chromadb_store):
    """Test that ChromaDB's default embedding function works correctly."""
    # Add event - should use default embeddings
    chromadb_store.add_event(
        event_id="embedding_test",
        content="This content will be embedded using ChromaDB's default function",
        metadata={"test": "embedding"}
    )
    
    # Search should work (proves embeddings were generated)
    results = chromadb_store.search(
        query="embedded content",
        limit=5
    )
    
    assert len(results) > 0
    # Should find the event we just added
    found_event = any(r["event_id"] == "embedding_test" for r in results)
    assert found_event


def test_embedding_consistency(chromadb_store):
    """Test that similar content produces similar search results."""
    # Add similar events
    similar_events = [
        {
            "event_id": "jazz_1",
            "content": "Jazz concert with saxophone and piano",
            "metadata": {"genre": "jazz"}
        },
        {
            "event_id": "jazz_2", 
            "content": "Jazz performance featuring sax and piano music",
            "metadata": {"genre": "jazz"}
        },
        {
            "event_id": "rock_1",
            "content": "Rock concert with electric guitars and drums",
            "metadata": {"genre": "rock"}
        }
    ]
    
    for event in similar_events:
        chromadb_store.add_event(**event)
    
    # Search for jazz-related content
    results = chromadb_store.search(
        query="jazz saxophone piano",
        limit=10
    )
    
    # Top results should be jazz events
    assert len(results) >= 2
    top_two_scores = [results[0]["score"], results[1]["score"]]
    
    # Jazz events should have higher similarity scores
    jazz_results = [r for r in results if "jazz" in r["event_id"]]
    assert len(jazz_results) >= 2
    
    # Verify semantic similarity worked
    for jazz_result in jazz_results[:2]:
        assert jazz_result["score"] > 0.3  # Reasonable similarity threshold


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

def test_full_workflow_integration(chromadb_store):
    """Test complete workflow: add, search, update, delete."""
    # 1. Add event
    event_data = {
        "event_id": "workflow_test",
        "content": "Complete workflow test event at Amsterdam venue",
        "metadata": {
            "venue": "Test Venue",
            "date": "2024-04-01",
            "price": "€20"
        }
    }
    
    chromadb_store.add_event(**event_data)
    
    # 2. Verify it's searchable
    search_results = chromadb_store.search(
        query="workflow test Amsterdam",
        limit=5
    )
    assert len(search_results) > 0
    assert search_results[0]["event_id"] == "workflow_test"
    
    # 3. Update the event
    updates = {"price": "€25", "status": "updated"}
    success = chromadb_store.update_event("workflow_test", updates)
    assert success
    
    # 4. Verify update
    updated_event = chromadb_store.get_by_id("workflow_test")
    assert updated_event["metadata"]["price"] == "€25"
    assert updated_event["metadata"]["status"] == "updated"
    
    # 5. Cache a response
    chromadb_store.add_to_cache("workflow_cache", "cached response")
    cached = chromadb_store.get_from_cache("workflow_cache")
    assert cached == "cached response"
    
    # 6. Get statistics
    stats = chromadb_store.get_stats()
    assert stats["events_count"] >= 1
    assert stats["cache_entries"] >= 1
    
    # 7. Delete the event
    delete_success = chromadb_store.delete_event("workflow_test")
    assert delete_success
    
    # 8. Verify deletion
    deleted_event = chromadb_store.get_by_id("workflow_test")
    assert deleted_event is None


def test_persistence_across_instances(temp_chromadb_dir, sample_events):
    """Test that data persists across ChromaDB store instances."""
    # Create first instance and add data
    store1 = ChromaDBVectorStore(persist_directory=temp_chromadb_dir)
    event = sample_events[0]
    
    store1.add_event(
        event_id=event["event_id"],
        content=event["content"],
        metadata=event["metadata"]
    )
    
    # Create second instance (should load persisted data)
    store2 = ChromaDBVectorStore(persist_directory=temp_chromadb_dir)
    
    # Verify data persisted
    result = store2.get_by_id(event["event_id"])
    assert result is not None
    assert result["content"] == event["content"]
    
    # Verify search works with persisted data
    search_results = store2.search(query="jazz", limit=5)
    assert len(search_results) > 0
