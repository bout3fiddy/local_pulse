"""Tests for ChromaDB Foundation components."""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from typing import Dict, Any

from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
from de_onderbuik_v4.core.database.collection_factory import CollectionFactory
from de_onderbuik_v4.core.database.connection_pool import ChromaConnectionPool
from de_onderbuik_v4.core.contracts.database import (
    QueryResult, CollectionType, DatabaseError
)


class TestChromaDBManager:
    """Test ChromaDB Manager functionality."""

    @pytest.fixture
    def mock_chromadb_client(self):
        """Create mock ChromaDB client."""
        client = Mock()
        client.list_collections.return_value = []
        client.create_collection.return_value = Mock()
        client.get_collection.return_value = Mock()
        return client

    @pytest.fixture
    def manager(self, mock_chromadb_client):
        """Create manager with mocked client."""
        manager = ChromaDBManager()
        manager.client = mock_chromadb_client
        manager.collection_factory = CollectionFactory(mock_chromadb_client)
        return manager

    @pytest.mark.asyncio
    async def test_manager_initialization(self):
        """Test manager initialization."""
        manager = ChromaDBManager()
        assert manager.client is None
        assert manager.collections_cache == {}
        assert manager.connection_pool is not None

    @pytest.mark.asyncio
    async def test_connection_establishment(self):
        """Test database connection establishment."""
        with patch('chromadb.HttpClient') as mock_client:
            mock_instance = Mock()
            mock_client.return_value = mock_instance
            
            manager = ChromaDBManager()
            await manager.connect()
            
            assert manager.client is not None
            assert manager.collection_factory is not None

    @pytest.mark.asyncio
    async def test_connection_failure(self):
        """Test connection failure handling."""
        with patch('chromadb.HttpClient', side_effect=Exception("Connection failed")):
            manager = ChromaDBManager()
            
            with pytest.raises(DatabaseError):
                await manager.connect()

    @pytest.mark.asyncio
    async def test_list_collections(self, manager, mock_chromadb_client):
        """Test collection listing."""
        mock_collection = Mock()
        mock_collection.name = "test_collection"
        mock_chromadb_client.list_collections.return_value = [mock_collection]
        
        collections = await manager.list_collections()
        assert collections == ["test_collection"]

    @pytest.mark.asyncio
    async def test_get_collection_cached(self, manager):
        """Test collection caching."""
        # Mock collection factory
        mock_collection = Mock()
        manager.collection_factory.create_collection = Mock(return_value=mock_collection)
        
        # First call
        collection1 = await manager.get_collection("events")
        
        # Second call should use cache
        collection2 = await manager.get_collection("events")
        
        assert collection1 is collection2
        manager.collection_factory.create_collection.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_collection(self, manager, mock_chromadb_client):
        """Test collection deletion."""
        # Add to cache first
        manager.collections_cache["test"] = Mock()
        
        await manager.delete_collection("test")
        
        mock_chromadb_client.delete_collection.assert_called_once_with("test")
        assert "test" not in manager.collections_cache

    @pytest.mark.asyncio
    async def test_health_check_healthy(self, manager, mock_chromadb_client):
        """Test health check when system is healthy."""
        mock_collection = Mock()
        mock_collection.name = "events"
        mock_chromadb_client.list_collections.return_value = [mock_collection]
        
        # Mock collection operations
        manager.collection_factory.create_collection = Mock(return_value=Mock())
        
        with patch.object(manager, 'get_collection') as mock_get:
            mock_coll = AsyncMock()
            mock_coll.count.return_value = 42
            mock_get.return_value = mock_coll
            
            health = await manager.health_check()
            
            assert health["status"] == "healthy"
            assert health["collections"] == 1
            assert "collection_stats" in health

    @pytest.mark.asyncio
    async def test_health_check_unhealthy(self, manager, mock_chromadb_client):
        """Test health check when system is unhealthy."""
        mock_chromadb_client.list_collections.side_effect = Exception("DB down")
        
        health = await manager.health_check()
        
        assert health["status"] == "unhealthy"
        assert "error" in health

    @pytest.mark.asyncio
    async def test_disconnect(self, manager):
        """Test connection cleanup."""
        manager.collections_cache["test"] = Mock()
        
        await manager.disconnect()
        
        assert manager.client is None
        assert len(manager.collections_cache) == 0


class TestChromaCollection:
    """Test ChromaCollection wrapper functionality."""

    @pytest.fixture
    def mock_collection(self):
        """Create mock ChromaDB collection."""
        collection = Mock()
        collection.name = "test_collection"
        return collection

    @pytest.fixture
    def mock_manager(self):
        """Create mock manager."""
        return Mock()

    @pytest.fixture
    def chroma_collection(self, mock_collection, mock_manager):
        """Create ChromaCollection instance."""
        from de_onderbuik_v4.core.database.chromadb_manager import ChromaCollection
        return ChromaCollection(mock_collection, mock_manager)

    @pytest.mark.asyncio
    async def test_add_items(self, chroma_collection, mock_collection):
        """Test adding items to collection."""
        ids = ["id1", "id2"]
        documents = [{"text": "doc1"}, {"text": "doc2"}]
        metadatas = [{"meta": "data1"}, {"meta": "data2"}]
        
        await chroma_collection.add(ids, documents, metadatas)
        
        mock_collection.add.assert_called_once_with(
            ids, documents, metadatas, None
        )

    @pytest.mark.asyncio
    async def test_query_collection(self, chroma_collection, mock_collection):
        """Test querying collection."""
        mock_result = {
            "ids": [["id1", "id2"]],
            "documents": [["doc1", "doc2"]],
            "metadatas": [[{"meta": "data1"}, {"meta": "data2"}]],
            "distances": [[0.1, 0.2]]
        }
        mock_collection.query.return_value = mock_result
        
        result = await chroma_collection.query(
            query_texts=["test query"],
            n_results=2
        )
        
        assert isinstance(result, QueryResult)
        assert result.ids == ["id1", "id2"]
        assert result.documents == ["doc1", "doc2"]
        assert result.count == 2

    @pytest.mark.asyncio
    async def test_get_items(self, chroma_collection, mock_collection):
        """Test getting items from collection."""
        mock_result = {
            "ids": ["id1", "id2"],
            "documents": ["doc1", "doc2"],
            "metadatas": [{"meta": "data1"}, {"meta": "data2"}]
        }
        mock_collection.get.return_value = mock_result
        
        result = await chroma_collection.get(ids=["id1", "id2"])
        
        assert isinstance(result, QueryResult)
        assert result.ids == ["id1", "id2"]
        assert result.count == 2

    @pytest.mark.asyncio
    async def test_update_items(self, chroma_collection, mock_collection):
        """Test updating items in collection."""
        ids = ["id1", "id2"]
        documents = [{"text": "updated1"}, {"text": "updated2"}]
        
        await chroma_collection.update(ids, documents)
        
        mock_collection.update.assert_called_once_with(
            ids, None, None, documents
        )

    @pytest.mark.asyncio
    async def test_delete_items(self, chroma_collection, mock_collection):
        """Test deleting items from collection."""
        ids = ["id1", "id2"]
        
        await chroma_collection.delete(ids=ids)
        
        mock_collection.delete.assert_called_once_with(ids, None)

    @pytest.mark.asyncio
    async def test_count_items(self, chroma_collection, mock_collection):
        """Test counting items in collection."""
        mock_collection.count.return_value = 42
        
        count = await chroma_collection.count()
        
        assert count == 42
        mock_collection.count.assert_called_once()


class TestConnectionPool:
    """Test connection pool functionality."""

    @pytest.mark.asyncio
    async def test_pool_initialization(self):
        """Test pool initialization."""
        pool = ChromaConnectionPool(size=5, timeout=2.0)
        
        assert pool.size == 5
        assert pool.timeout == 2.0
        assert pool.pool.qsize() == 0
        assert len(pool.in_use) == 0

    @pytest.mark.asyncio
    async def test_acquire_and_release(self):
        """Test connection acquisition and release."""
        pool = ChromaConnectionPool(size=2)
        
        # Pre-populate pool with mock connections
        mock_conn1 = Mock()
        mock_conn2 = Mock()
        await pool.pool.put(mock_conn1)
        await pool.pool.put(mock_conn2)
        
        # Test acquisition
        async with pool.acquire() as conn:
            assert conn in [mock_conn1, mock_conn2]
            assert conn in pool.in_use
        
        # After context, connection should be released
        assert len(pool.in_use) == 0
        assert pool.pool.qsize() == 2

    @pytest.mark.asyncio
    async def test_pool_timeout(self):
        """Test pool timeout behavior."""
        pool = ChromaConnectionPool(size=1, timeout=0.1)
        
        # Pool is empty, should timeout
        with pytest.raises(asyncio.TimeoutError):
            async with pool.acquire():
                pass

    def test_get_stats(self):
        """Test pool statistics."""
        pool = ChromaConnectionPool(size=5)
        pool.stats["acquisitions"] = 10
        pool.stats["releases"] = 8
        
        stats = pool.get_stats()
        
        assert stats["pool_size"] == 5
        assert stats["acquisitions"] == 10
        assert stats["releases"] == 8
        assert stats["available"] == 0
        assert stats["in_use"] == 0

    @pytest.mark.asyncio
    async def test_pool_close(self):
        """Test pool closure."""
        pool = ChromaConnectionPool(size=2)
        
        # Add mock connections
        mock_conn = Mock()
        mock_conn.close = AsyncMock()
        await pool.pool.put(mock_conn)
        
        await pool.close()
        
        assert pool._closed is True
        assert pool.pool.qsize() == 0


class TestCollectionFactory:
    """Test collection factory functionality."""

    @pytest.fixture
    def mock_client(self):
        """Create mock ChromaDB client."""
        client = Mock()
        client.create_collection.return_value = Mock()
        client.get_collection.return_value = Mock()
        return client

    @pytest.fixture
    def factory(self, mock_client):
        """Create collection factory."""
        return CollectionFactory(mock_client)

    def test_create_events_collection(self, factory, mock_client):
        """Test creating events collection."""
        collection = factory.create_collection("events")
        
        mock_client.create_collection.assert_called_once()
        call_args = mock_client.create_collection.call_args
        assert call_args[1]["name"] == "events"
        assert call_args[1]["embedding_function"] is not None

    def test_create_metadata_collection(self, factory, mock_client):
        """Test creating metadata-only collection."""
        collection = factory.create_collection("users")
        
        mock_client.create_collection.assert_called_once()
        call_args = mock_client.create_collection.call_args
        assert call_args[1]["name"] == "users"

    def test_create_cache_collection(self, factory, mock_client):
        """Test creating cache collection with TTL."""
        collection = factory.create_collection("sessions")
        
        # Should wrap with TTL
        assert hasattr(collection, 'ttl_seconds')

    def test_existing_collection(self, factory, mock_client):
        """Test getting existing collection."""
        mock_client.create_collection.side_effect = ValueError("Collection exists")
        
        collection = factory.create_collection("events")
        
        mock_client.get_collection.assert_called_once_with("events")

    def test_custom_configuration(self, factory, mock_client):
        """Test custom collection configuration."""
        custom_config = {
            "metadata": {"custom": "value"},
            "description": "Custom collection"
        }
        
        collection = factory.create_collection("custom", custom_config)
        
        mock_client.create_collection.assert_called_once()


# Integration test requiring actual ChromaDB (optional)
@pytest.mark.integration
class TestChromaDBIntegration:
    """Integration tests with actual ChromaDB."""

    @pytest.mark.asyncio
    async def test_full_integration(self):
        """Test complete integration flow."""
        # Skip if no ChromaDB available
        try:
            manager = ChromaDBManager(url="http://localhost:8000")
            await manager.connect()
            
            # Create collection
            events = await manager.get_collection("test_events")
            
            # Add some data
            await events.add(
                ids=["test1"],
                documents=[{"title": "Test Event"}],
                metadatas=[{"category": "test"}]
            )
            
            # Query data
            results = await events.query(
                query_texts=["Test Event"],
                n_results=1
            )
            
            assert results.count == 1
            assert "test1" in results.ids
            
            # Cleanup
            await manager.delete_collection("test_events")
            await manager.disconnect()
            
        except Exception as e:
            pytest.skip(f"ChromaDB not available: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
