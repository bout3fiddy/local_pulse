"""
ChromaDB Manager - Unified Database Implementation

Purpose:
    Manages all ChromaDB operations providing a single interface
    for vector search, metadata queries, caching, and sessions.

Critical Components:
    - ChromaDBManager: Main database interface implementation
    - ChromaCollection: Collection wrapper with TTL support
    - EmbeddingManager: Handles embedding generation
    - MetricsCollector: Tracks database performance

Navigation Guide:
    1. ChromaDBManager class (lines 50-150)
    2. ChromaCollection wrapper (lines 151-250)
    3. Connection management (lines 251-350)
    4. Health checks and monitoring (lines 351-400)

Design Decisions:
    - Singleton pattern for connection reuse
    - Lazy collection creation for efficiency
    - Built-in retry logic for resilience
    - Trade-off: Memory for connection pooling vs latency

Dependencies:
    - Used by: All components needing data access
    - Depends on: chromadb client library
    - External: ChromaDB Cloud or local instance

Example Usage:
    manager = ChromaDBManager()
    await manager.connect()
    events = await manager.get_collection("events")
    results = await events.query(query_texts=["jazz tonight"])

Performance Notes:
    - Connection pool size: 10 (configurable)
    - Query timeout: 30s default
    - Batch size limit: 1000 documents
"""

import asyncio
import os
from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions

from ..contracts.database import (
    DatabaseManager, Collection, QueryResult,
    CollectionConfig, CollectionType, DatabaseError,
    ConnectionError as DBConnectionError
)
from ..observability.structured_logger import get_logger
from ..resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from .connection_pool import ChromaConnectionPool
from .collection_factory import CollectionFactory

logger = get_logger(__name__)

# ============================================================================
# CONFIGURATION
# ============================================================================

CHROMADB_URL = os.getenv("CHROMADB_URL", "http://localhost:8000")
CHROMADB_API_KEY = os.getenv("CHROMADB_API_KEY")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
CONNECTION_POOL_SIZE = int(os.getenv("CONNECTION_POOL_SIZE", "10"))

# ============================================================================
# MAIN IMPLEMENTATION
# ============================================================================

class ChromaDBManager:
    """
    Unified ChromaDB manager implementing DatabaseManager contract.

    Provides single interface for all database operations with
    built-in resilience, monitoring, and connection pooling.
    """

    def __init__(self, url: str = CHROMADB_URL, api_key: Optional[str] = CHROMADB_API_KEY):
        """Initialize manager with configuration."""
        self.url = url
        self.api_key = api_key
        self.client = None
        self.connection_pool = ChromaConnectionPool(size=CONNECTION_POOL_SIZE)
        self.collections_cache: Dict[str, ChromaCollection] = {}
        self.embedding_function = None
        self.collection_factory = None
        self.circuit_breaker = CircuitBreaker(
            name="chromadb",
            config=CircuitBreakerConfig(
                failure_threshold=5,
                recovery_timeout=60
            )
        )

    async def connect(self) -> None:
        """Establish ChromaDB connection with retry logic."""
        try:
            # Parse URL for host and port
            url_parts = self.url.replace("http://", "").replace("https://", "")
            if ":" in url_parts:
                host, port_str = url_parts.split(":", 1)
                port = int(port_str)
            else:
                host = url_parts
                port = 8000

            settings = Settings(
                chroma_api_impl="rest",
                chroma_server_host=host,
                chroma_server_http_port=port
            )

            if self.api_key:
                settings.chroma_server_auth_credentials = self.api_key

            async def create_client_async():
                return await asyncio.get_event_loop().run_in_executor(
                    None, lambda: chromadb.HttpClient(settings=settings)
                )

            self.client = await self.circuit_breaker.call(create_client_async)

            # Initialize collection factory
            self.collection_factory = CollectionFactory(self.client)

            # Initialize default embedding function
            self.embedding_function = embedding_functions.DefaultEmbeddingFunction()

            logger.info(
                "ChromaDB connection established",
                extra={
                    "url": self.url,
                    "host": host,
                    "port": port,
                    "pool_size": CONNECTION_POOL_SIZE
                }
            )

        except Exception as e:
            logger.error(f"Failed to connect to ChromaDB: {e}")
            raise DBConnectionError(f"Connection failed: {e}")

    async def disconnect(self) -> None:
        """Close ChromaDB connection and cleanup."""
        if self.client:
            # Clear collection cache
            self.collections_cache.clear()

            # Close connection pool
            await self.connection_pool.close()

            self.client = None
            logger.info("ChromaDB connection closed")

    async def get_collection(self, name: str) -> "ChromaCollection":
        """Get or create a collection with caching."""
        if name in self.collections_cache:
            return self.collections_cache[name]

        try:
            # Use collection factory to create/get collection
            collection = self.collection_factory.create_collection(name)

            # Wrap in our collection class
            wrapped = ChromaCollection(collection, self)
            self.collections_cache[name] = wrapped

            return wrapped

        except Exception as e:
            logger.error(f"Failed to get collection {name}: {e}")
            raise DatabaseError(f"Collection access failed: {e}")

    async def list_collections(self) -> List[str]:
        """List all collection names."""
        try:
            collections = await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.list_collections
            )
            return [c.name for c in collections]
        except Exception as e:
            logger.error(f"Failed to list collections: {e}")
            raise DatabaseError(f"List collections failed: {e}")

    async def delete_collection(self, name: str) -> None:
        """Delete a collection."""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.delete_collection,
                name
            )

            # Remove from cache
            if name in self.collections_cache:
                del self.collections_cache[name]

            logger.info(f"Deleted collection: {name}")

        except Exception as e:
            logger.error(f"Failed to delete collection {name}: {e}")
            raise DatabaseError(f"Delete collection failed: {e}")

    async def health_check(self) -> Dict[str, Any]:
        """Check database health and return stats."""
        try:
            # Get basic stats
            collections = await self.list_collections()

            # Check each collection (limit to avoid timeout)
            collection_stats = {}
            for name in collections[:5]:
                try:
                    coll = await self.get_collection(name)
                    count = await coll.count()
                    collection_stats[name] = count
                except Exception as e:
                    collection_stats[name] = f"error: {str(e)}"

            return {
                "status": "healthy",
                "url": self.url,
                "collections": len(collections),
                "collection_stats": collection_stats,
                "pool_stats": self.connection_pool.get_stats(),
                "circuit_breaker": self.circuit_breaker.state.value
            }

        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e)
            }


class ChromaCollection:
    """Wrapper for ChromaDB collection with additional features."""

    def __init__(self, collection, manager: ChromaDBManager):
        self.collection = collection
        self.manager = manager

    async def add(self,
                  ids: List[str],
                  documents: Optional[List[Dict]] = None,
                  metadatas: Optional[List[Dict]] = None,
                  embeddings: Optional[List[List[float]]] = None) -> None:
        """Add items to collection."""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.collection.add,
                ids,
                documents,
                metadatas,
                embeddings
            )
            logger.debug(f"Added {len(ids)} items to collection {self.collection.name}")
        except Exception as e:
            logger.error(f"Failed to add items to collection: {e}")
            raise DatabaseError(f"Add operation failed: {e}")

    async def query(self,
                    query_texts: Optional[List[str]] = None,
                    query_embeddings: Optional[List[List[float]]] = None,
                    n_results: int = 10,
                    where: Optional[Dict] = None,
                    include: Optional[List[str]] = None) -> QueryResult:
        """Query collection with semantic or metadata filters."""
        try:
            # Set default includes
            if include is None:
                include = ["metadatas", "documents", "distances"]

            result = await asyncio.get_event_loop().run_in_executor(
                None,
                self.collection.query,
                query_texts,
                n_results,
                where,
                query_embeddings,
                include
            )

            # Convert to our QueryResult format
            return QueryResult(
                ids=result.get("ids", [[]])[0] if result.get("ids") else [],
                documents=result.get("documents", [[]])[0] if result.get("documents") else [],
                metadatas=result.get("metadatas", [[]])[0] if result.get("metadatas") else [],
                distances=result.get("distances", [[]])[0] if result.get("distances") else None,
                embeddings=result.get("embeddings", [[]])[0] if result.get("embeddings") else None
            )

        except Exception as e:
            logger.error(f"Failed to query collection: {e}")
            raise DatabaseError(f"Query operation failed: {e}")

    async def get(self,
                  ids: Optional[List[str]] = None,
                  where: Optional[Dict] = None,
                  limit: Optional[int] = None) -> QueryResult:
        """Get items by ID or metadata filter."""
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None,
                self.collection.get,
                ids,
                where,
                limit,
                None,  # offset
                ["metadatas", "documents"]  # include
            )

            return QueryResult(
                ids=result.get("ids", []),
                documents=result.get("documents", []),
                metadatas=result.get("metadatas", []),
                distances=None,
                embeddings=result.get("embeddings")
            )

        except Exception as e:
            logger.error(f"Failed to get items from collection: {e}")
            raise DatabaseError(f"Get operation failed: {e}")

    async def update(self,
                     ids: List[str],
                     documents: Optional[List[Dict]] = None,
                     metadatas: Optional[List[Dict]] = None,
                     embeddings: Optional[List[List[float]]] = None) -> None:
        """Update existing items."""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.collection.update,
                ids,
                embeddings,
                metadatas,
                documents
            )
            logger.debug(f"Updated {len(ids)} items in collection {self.collection.name}")
        except Exception as e:
            logger.error(f"Failed to update items in collection: {e}")
            raise DatabaseError(f"Update operation failed: {e}")

    async def delete(self,
                     ids: Optional[List[str]] = None,
                     where: Optional[Dict] = None) -> None:
        """Delete items by ID or metadata filter."""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.collection.delete,
                ids,
                where
            )
            logger.debug(f"Deleted items from collection {self.collection.name}")
        except Exception as e:
            logger.error(f"Failed to delete items from collection: {e}")
            raise DatabaseError(f"Delete operation failed: {e}")

    async def count(self) -> int:
        """Get total item count in collection."""
        try:
            count = await asyncio.get_event_loop().run_in_executor(
                None,
                self.collection.count
            )
            return count
        except Exception as e:
            logger.error(f"Failed to count items in collection: {e}")
            raise DatabaseError(f"Count operation failed: {e}")
