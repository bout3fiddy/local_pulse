"""
Basic ChromaDB Functionality Tests

Purpose:
    Test ChromaDB's core functionality without complex dependencies.
    Validates that ChromaDB's built-in embeddings work as expected.

Test Categories:
    1. Basic ChromaDB client initialization
    2. Collection creation and management
    3. Document addition with automatic embeddings
    4. Semantic search functionality
    5. Metadata filtering
    6. Performance benchmarks

@author: De Onderbuik v4 Team
@version: 1.0.0
"""

import pytest
import tempfile
import shutil
import time
from datetime import datetime

# Only import if chromadb is available
try:
    import chromadb
    from chromadb.config import Settings
    from chromadb.utils import embedding_functions
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False


# Skip all tests if ChromaDB is not available
pytestmark = pytest.mark.skipif(
    not CHROMADB_AVAILABLE, 
    reason="ChromaDB not available"
)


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
def chromadb_client(temp_chromadb_dir):
    """Create ChromaDB client with temporary storage."""
    client = chromadb.PersistentClient(
        path=temp_chromadb_dir,
        settings=Settings(
            anonymized_telemetry=False,
            persist_directory=temp_chromadb_dir,
            is_persistent=True
        )
    )
    return client


@pytest.fixture
def events_collection(chromadb_client):
    """Create events collection with default embeddings."""
    collection = chromadb_client.get_or_create_collection(
        name="events",
        metadata={"description": "Event data with semantic search"}
    )
    return collection


@pytest.fixture
def sample_event_data():
    """Sample event data for testing."""
    return [
        {
            "id": "evt_001",
            "document": "Jazz concert at Paradiso featuring Miles Davis tribute band",
            "metadata": {
                "venue": "Paradiso",
                "date": "2024-03-22",
                "genre": "jazz",
                "price": "25"
            }
        },
        {
            "id": "evt_002",
            "document": "Techno night at De School with underground DJs",
            "metadata": {
                "venue": "De School",
                "date": "2024-03-23",
                "genre": "techno",
                "price": "15"
            }
        },
        {
            "id": "evt_003",
            "document": "Classical symphony at Concertgebouw",
            "metadata": {
                "venue": "Concertgebouw",
                "date": "2024-03-24",
                "genre": "classical",
                "price": "45"
            }
        }
    ]


# ============================================================================
# BASIC FUNCTIONALITY TESTS
# ============================================================================

def test_chromadb_client_creation(temp_chromadb_dir):
    """Test ChromaDB client initializes correctly."""
    client = chromadb.PersistentClient(
        path=temp_chromadb_dir,
        settings=Settings(anonymized_telemetry=False)
    )
    
    assert client is not None
    assert isinstance(client, chromadb.PersistentClient)


def test_collection_creation(chromadb_client):
    """Test collection creation with default embeddings."""
    collection = chromadb_client.get_or_create_collection(
        name="test_collection",
        metadata={"description": "Test collection"}
    )
    
    assert collection is not None
    assert collection.name == "test_collection"
    assert collection.metadata["description"] == "Test collection"


def test_default_embedding_function():
    """Test ChromaDB's default embedding function."""
    # ChromaDB uses default embeddings automatically
    embedding_func = embedding_functions.DefaultEmbeddingFunction()
    
    assert embedding_func is not None
    
    # Test embedding generation
    embeddings = embedding_func(["test text for embedding"])
    assert len(embeddings) > 0
    assert len(embeddings[0]) > 0  # Should have dimensions


# ============================================================================
# DOCUMENT OPERATIONS TESTS
# ============================================================================

def test_add_single_document(events_collection, sample_event_data):
    """Test adding a single document with automatic embeddings."""
    event = sample_event_data[0]
    
    # ChromaDB automatically generates embeddings!
    events_collection.add(
        ids=[event["id"]],
        documents=[event["document"]],
        metadatas=[event["metadata"]]
    )
    
    # Verify document was added
    result = events_collection.get(
        ids=[event["id"]],
        include=["documents", "metadatas"]
    )
    
    assert len(result["ids"]) == 1
    assert result["ids"][0] == event["id"]
    assert result["documents"][0] == event["document"]
    assert result["metadatas"][0]["venue"] == "Paradiso"


def test_add_multiple_documents(events_collection, sample_event_data):
    """Test adding multiple documents."""
    ids = [event["id"] for event in sample_event_data]
    documents = [event["document"] for event in sample_event_data]
    metadatas = [event["metadata"] for event in sample_event_data]
    
    events_collection.add(
        ids=ids,
        documents=documents,
        metadatas=metadatas
    )
    
    # Verify all documents were added
    result = events_collection.get(
        include=["documents", "metadatas"]
    )
    
    assert len(result["ids"]) == 3
    assert set(result["ids"]) == set(ids)


def test_document_addition_performance(events_collection):
    """Test document addition performance."""
    start_time = time.time()
    
    events_collection.add(
        ids=["perf_test"],
        documents=["Performance test event with automatic embedding generation"],
        metadatas=[{"test": "performance", "venue": "Test Venue"}]
    )
    
    duration = (time.time() - start_time) * 1000
    
    # Should be reasonably fast (< 200ms for single document)
    assert duration < 200, f"Document addition took {duration}ms"


# ============================================================================
# SEARCH FUNCTIONALITY TESTS
# ============================================================================

def test_semantic_search_basic(events_collection, sample_event_data):
    """Test basic semantic search with ChromaDB's built-in embeddings."""
    # Add documents first
    ids = [event["id"] for event in sample_event_data]
    documents = [event["document"] for event in sample_event_data]
    metadatas = [event["metadata"] for event in sample_event_data]
    
    events_collection.add(ids=ids, documents=documents, metadatas=metadatas)
    
    # Search for jazz-related content
    results = events_collection.query(
        query_texts=["jazz music concert"],
        n_results=5,
        include=["documents", "metadatas", "distances"]
    )
    
    assert len(results["ids"][0]) > 0
    # Jazz event should be most relevant
    top_result_idx = 0
    top_document = results["documents"][0][top_result_idx]
    assert "jazz" in top_document.lower()


def test_search_with_metadata_filters(events_collection, sample_event_data):
    """Test search with metadata filtering."""
    # Add documents first
    ids = [event["id"] for event in sample_event_data]
    documents = [event["document"] for event in sample_event_data]
    metadatas = [event["metadata"] for event in sample_event_data]
    
    events_collection.add(ids=ids, documents=documents, metadatas=metadatas)
    
    # Search with venue filter
    results = events_collection.query(
        query_texts=["concert"],
        where={"venue": "Paradiso"},
        n_results=5,
        include=["documents", "metadatas"]
    )
    
    assert len(results["ids"][0]) > 0
    # All results should be from Paradiso
    for metadata in results["metadatas"][0]:
        assert metadata["venue"] == "Paradiso"


def test_search_performance(events_collection, sample_event_data):
    """Test search performance."""
    # Add documents first
    ids = [event["id"] for event in sample_event_data]
    documents = [event["document"] for event in sample_event_data]
    metadatas = [event["metadata"] for event in sample_event_data]
    
    events_collection.add(ids=ids, documents=documents, metadatas=metadatas)
    
    start_time = time.time()
    results = events_collection.query(
        query_texts=["electronic music dance"],
        n_results=10,
        include=["documents", "distances"]
    )
    duration = (time.time() - start_time) * 1000
    
    # Should be fast (< 200ms including query embedding)
    assert duration < 200, f"Search took {duration}ms"
    assert len(results["ids"][0]) > 0


def test_search_with_complex_filters(events_collection):
    """Test search with complex metadata filters."""
    # Add test data with numeric metadata
    events_collection.add(
        ids=["complex_1", "complex_2", "complex_3"],
        documents=[
            "Affordable jazz night",
            "Premium classical concert", 
            "Mid-range techno event"
        ],
        metadatas=[
            {"genre": "jazz", "price": "20", "rating": "4.5"},
            {"genre": "classical", "price": "50", "rating": "4.8"},
            {"genre": "techno", "price": "30", "rating": "4.2"}
        ]
    )
    
    # Search with genre filter
    results = events_collection.query(
        query_texts=["music event"],
        where={"genre": {"$in": ["jazz", "classical"]}},
        n_results=5,
        include=["metadatas"]
    )
    
    assert len(results["ids"][0]) >= 2
    # Should only find jazz and classical events
    found_genres = [meta["genre"] for meta in results["metadatas"][0]]
    assert all(genre in ["jazz", "classical"] for genre in found_genres)


# ============================================================================
# COLLECTION MANAGEMENT TESTS
# ============================================================================

def test_collection_count(events_collection, sample_event_data):
    """Test collection document counting."""
    initial_count = events_collection.count()
    assert initial_count == 0
    
    # Add documents
    ids = [event["id"] for event in sample_event_data]
    documents = [event["document"] for event in sample_event_data]
    metadatas = [event["metadata"] for event in sample_event_data]
    
    events_collection.add(ids=ids, documents=documents, metadatas=metadatas)
    
    final_count = events_collection.count()
    assert final_count == 3


def test_document_update(events_collection):
    """Test updating document metadata."""
    # Add initial document
    events_collection.add(
        ids=["update_test"],
        documents=["Test event for updating"],
        metadatas=[{"venue": "Original Venue", "status": "active"}]
    )
    
    # Update metadata
    events_collection.update(
        ids=["update_test"],
        metadatas=[{"venue": "Updated Venue", "status": "sold_out"}]
    )
    
    # Verify update
    result = events_collection.get(
        ids=["update_test"],
        include=["metadatas"]
    )
    
    metadata = result["metadatas"][0]
    assert metadata["venue"] == "Updated Venue"
    assert metadata["status"] == "sold_out"


def test_document_deletion(events_collection):
    """Test document deletion."""
    # Add document
    events_collection.add(
        ids=["delete_test"],
        documents=["Test event for deletion"],
        metadatas=[{"venue": "Test Venue"}]
    )
    
    # Verify it exists
    result = events_collection.get(ids=["delete_test"])
    assert len(result["ids"]) == 1
    
    # Delete it
    events_collection.delete(ids=["delete_test"])
    
    # Verify deletion
    result = events_collection.get(ids=["delete_test"])
    assert len(result["ids"]) == 0


# ============================================================================
# PERSISTENCE TESTS
# ============================================================================

def test_persistence_across_clients(temp_chromadb_dir, sample_event_data):
    """Test data persistence across client instances."""
    # Create first client and add data
    client1 = chromadb.PersistentClient(
        path=temp_chromadb_dir,
        settings=Settings(anonymized_telemetry=False)
    )
    
    collection1 = client1.get_or_create_collection(name="persistence_test")
    event = sample_event_data[0]
    
    collection1.add(
        ids=[event["id"]],
        documents=[event["document"]],
        metadatas=[event["metadata"]]
    )
    
    # Create second client (should load persisted data)
    client2 = chromadb.PersistentClient(
        path=temp_chromadb_dir,
        settings=Settings(anonymized_telemetry=False)
    )
    
    collection2 = client2.get_collection(name="persistence_test")
    
    # Verify data persisted
    result = collection2.get(
        ids=[event["id"]],
        include=["documents", "metadatas"]
    )
    
    assert len(result["ids"]) == 1
    assert result["documents"][0] == event["document"]


# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

def test_duplicate_id_handling(events_collection):
    """Test handling of duplicate document IDs."""
    # Add initial document
    events_collection.add(
        ids=["duplicate_test"],
        documents=["Original document"],
        metadatas=[{"version": "1"}]
    )
    
    # Try to add with same ID - should handle gracefully
    try:
        events_collection.add(
            ids=["duplicate_test"],
            documents=["Duplicate document"],
            metadatas=[{"version": "2"}]
        )
        # If it doesn't raise an exception, that's fine too
    except Exception as e:
        # Should be a reasonable exception type
        assert "already exists" in str(e).lower() or "duplicate" in str(e).lower()


def test_empty_collection_operations(events_collection):
    """Test operations on empty collection."""
    # Search in empty collection
    results = events_collection.query(
        query_texts=["test query"],
        n_results=5
    )
    
    assert len(results["ids"][0]) == 0
    
    # Get non-existent document
    result = events_collection.get(ids=["nonexistent"])
    assert len(result["ids"]) == 0
    
    # Count empty collection
    count = events_collection.count()
    assert count == 0


# ============================================================================
# EMBEDDING QUALITY TESTS
# ============================================================================

def test_embedding_similarity(events_collection):
    """Test that similar content produces similar search results."""
    # Add similar and dissimilar events
    events_collection.add(
        ids=["jazz_1", "jazz_2", "rock_1"],
        documents=[
            "Jazz concert with saxophone and piano",
            "Jazz performance featuring sax and piano music", 
            "Rock concert with electric guitars and drums"
        ],
        metadatas=[
            {"genre": "jazz", "instruments": "sax,piano"},
            {"genre": "jazz", "instruments": "sax,piano"},
            {"genre": "rock", "instruments": "guitar,drums"}
        ]
    )
    
    # Search for jazz-related content
    results = events_collection.query(
        query_texts=["jazz saxophone piano"],
        n_results=10,
        include=["documents", "distances"]
    )
    
    # Jazz events should be more similar (smaller distances)
    assert len(results["ids"][0]) >= 2
    
    # Find jazz results
    jazz_distances = []
    rock_distances = []
    
    for i, doc_id in enumerate(results["ids"][0]):
        distance = results["distances"][0][i]
        if "jazz" in doc_id:
            jazz_distances.append(distance)
        elif "rock" in doc_id:
            rock_distances.append(distance)
    
    # Jazz events should have smaller distances (higher similarity)
    if jazz_distances and rock_distances:
        avg_jazz_distance = sum(jazz_distances) / len(jazz_distances)
        avg_rock_distance = sum(rock_distances) / len(rock_distances)
        assert avg_jazz_distance < avg_rock_distance


def test_multilingual_content_handling(events_collection):
    """Test ChromaDB handling of multilingual content."""
    # Add events in different languages
    events_collection.add(
        ids=["en_event", "nl_event", "fr_event"],
        documents=[
            "Jazz concert at the Blue Note featuring talented musicians",
            "Jazz concert in de Blue Note met getalenteerde muzikanten",
            "Concert de jazz au Blue Note avec des musiciens talentueux"
        ],
        metadatas=[
            {"language": "en", "venue": "Blue Note"},
            {"language": "nl", "venue": "Blue Note"}, 
            {"language": "fr", "venue": "Blue Note"}
        ]
    )
    
    # Search should find relevant content regardless of language
    results = events_collection.query(
        query_texts=["jazz concert Blue Note"],
        n_results=5,
        include=["documents", "metadatas"]
    )
    
    assert len(results["ids"][0]) >= 3
    # Should find events in all languages
    found_languages = [meta["language"] for meta in results["metadatas"][0]]
    assert len(set(found_languages)) >= 2  # At least 2 different languages


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

def test_complete_workflow(events_collection):
    """Test complete workflow: add, search, update, delete."""
    # 1. Add event
    events_collection.add(
        ids=["workflow_test"],
        documents=["Complete workflow test event at Amsterdam venue"],
        metadatas={"venue": "Test Venue", "date": "2024-04-01", "price": "20"}
    )
    
    # 2. Verify searchable
    search_results = events_collection.query(
        query_texts=["workflow test Amsterdam"],
        n_results=5,
        include=["documents", "metadatas"]
    )
    assert len(search_results["ids"][0]) > 0
    assert search_results["ids"][0][0] == "workflow_test"
    
    # 3. Update metadata
    events_collection.update(
        ids=["workflow_test"],
        metadatas=[{"venue": "Test Venue", "date": "2024-04-01", "price": "25", "status": "updated"}]
    )
    
    # 4. Verify update
    updated_result = events_collection.get(
        ids=["workflow_test"],
        include=["metadatas"]
    )
    assert updated_result["metadatas"][0]["price"] == "25"
    assert updated_result["metadatas"][0]["status"] == "updated"
    
    # 5. Delete event
    events_collection.delete(ids=["workflow_test"])
    
    # 6. Verify deletion
    deleted_result = events_collection.get(ids=["workflow_test"])
    assert len(deleted_result["ids"]) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
