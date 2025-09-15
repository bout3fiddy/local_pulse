"""
ChromaDB Manager - Unified Database Operations

Purpose:
    Provides unified interface for ChromaDB operations across the application.
    Handles connection management, collection creation, and basic CRUD operations.

Critical Components:
    - ChromaDBManager: Main database interface
    - ConnectionManager: Connection pooling and health checks
    - CollectionManager: Collection lifecycle management
    - QueryBuilder: Query construction utilities

Navigation Guide:
    1. Start with ChromaDBManager for main operations
    2. See get_or_create_collection() for collection management
    3. Check health_check() for monitoring
    4. Review connection handling in _ensure_connection()

Design Decisions:
    - Single connection per manager instance
    - Lazy connection initialization
    - Collection caching for performance
    - Trade-off: Simplicity over complex pooling

Dependencies:
    - Used by: Collections, analytics, services
    - Depends on: ChromaDB client
    - External: ChromaDB

Example Usage:
    manager = ChromaDBManager()
    collection = manager.get_or_create_collection("events")
    await manager.health_check()
"""

import logging
from typing import Any, Optional, Dict, List

import chromadb
from chromadb.config import Settings
from chromadb.api.models.Collection import Collection

from ..observability.rich_logger import get_rich_logger, ComprehensiveLogger


class ChromaDBManager:
    """
    Unified ChromaDB operations manager.
    
    Provides consistent interface for database operations
    across the application.
    """

    def __init__(self, persist_directory: Optional[str] = None):
        """
        Initialize ChromaDB manager.
        
        @param persist_directory: Optional directory for persistent storage
        """
        self.logger = get_rich_logger(__name__)
        self._client = None
        self._collections_cache = {}
        
        # Configuration
        self.settings = Settings(
            is_persistent=persist_directory is not None,
            persist_directory=persist_directory,
            anonymized_telemetry=False
        )

    @property
    def client(self) -> chromadb.Client:
        """Get or create ChromaDB client."""
        if self._client is None:
            self._client = chromadb.Client(self.settings)
            self.logger.info("ChromaDB client initialized")
        return self._client

    def get_or_create_collection(
        self, 
        name: str, 
        metadata: Optional[Dict[str, Any]] = None
    ) -> Collection:
        """
        Get or create a ChromaDB collection.
        
        @param name: Collection name
        @param metadata: Optional collection metadata
        @return: ChromaDB collection
        """
        import time
        operation_start = time.time()
        
        if name in self._collections_cache:
            self.logger.debug(
                f"🗄️ Collection cache hit: {name}",
                extra={
                    "collection_name": name,
                    "cache_hit": True,
                    "cached_collections": len(self._collections_cache)
                }
            )
            return self._collections_cache[name]

        try:
            self.logger.info(
                f"🗄️ Getting or creating collection: {name}",
                extra={
                    "collection_name": name,
                    "metadata": metadata or {},
                    "cache_miss": True
                }
            )
            
            collection = self.client.get_or_create_collection(
                name=name,
                metadata=metadata or {}
            )
            self._collections_cache[name] = collection
            
            operation_duration = (time.time() - operation_start) * 1000
            
            # Log comprehensive collection information
            collection_info = {
                "collection_name": name,
                "metadata": metadata or {},
                "operation_duration_ms": operation_duration,
                "cache_size": len(self._collections_cache)
            }
            
            # Try to get collection count if available
            try:
                count = collection.count()
                collection_info["document_count"] = count
            except:
                collection_info["document_count"] = "unknown"
            
            self.logger.info(
                f"✅ Collection '{name}' ready",
                extra=collection_info
            )
            
            ComprehensiveLogger.log_database_query(
                self.logger, "get_or_create_collection", name,
                {"name": name, "metadata": metadata}, 
                {"success": True, "cached": False}, operation_duration, 1
            )
            
            return collection
            
        except Exception as e:
            operation_duration = (time.time() - operation_start) * 1000
            self.logger.error(
                f"❌ Failed to get/create collection '{name}': {e}",
                extra={
                    "collection_name": name, 
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "operation_duration_ms": operation_duration,
                    "metadata": metadata or {}
                },
                exc_info=True
            )
            raise

    def get_collection(self, name: str) -> Optional[Collection]:
        """
        Get existing collection.
        
        @param name: Collection name
        @return: Collection if exists, None otherwise
        """
        try:
            if name in self._collections_cache:
                return self._collections_cache[name]
                
            collection = self.client.get_collection(name)
            self._collections_cache[name] = collection
            return collection
            
        except Exception:
            return None

    def list_collections(self) -> List[str]:
        """List all collection names."""
        try:
            collections = self.client.list_collections()
            return [col.name for col in collections]
        except Exception as e:
            self.logger.error(f"Failed to list collections: {e}")
            return []

    def delete_collection(self, name: str) -> bool:
        """
        Delete a collection.
        
        @param name: Collection name
        @return: True if deleted successfully
        """
        try:
            self.client.delete_collection(name)
            if name in self._collections_cache:
                del self._collections_cache[name]
            
            self.logger.info(f"Collection '{name}' deleted")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to delete collection '{name}': {e}")
            return False

    def reset(self) -> bool:
        """
        Reset the database (delete all collections).
        
        @return: True if reset successfully
        """
        try:
            self.client.reset()
            self._collections_cache.clear()
            
            self.logger.warning("Database reset - all collections deleted")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to reset database: {e}")
            return False

    async def health_check(self) -> Dict[str, Any]:
        """
        Check database health.
        
        @return: Health status information
        """
        try:
            # Test basic operations
            collections = self.list_collections()
            
            return {
                "status": "healthy",
                "collections_count": len(collections),
                "collections": collections,
                "client_type": type(self.client).__name__
            }
            
        except Exception as e:
            self.logger.error(f"Health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e)
            }

    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics."""
        try:
            collections = self.list_collections()
            stats = {
                "collections_count": len(collections),
                "collections": collections,
                "cached_collections": len(self._collections_cache)
            }
            
            # Get collection stats if available
            for name in collections[:5]:  # Limit to first 5 for performance
                try:
                    collection = self.get_collection(name)
                    if collection:
                        count = collection.count()
                        stats[f"{name}_count"] = count
                except Exception:
                    pass
                    
            return stats
            
        except Exception as e:
            self.logger.error(f"Failed to get stats: {e}")
            return {"error": str(e)}

    def close(self):
        """Close database connection."""
        if self._client:
            self._collections_cache.clear()
            self._client = None
            self.logger.info("ChromaDB connection closed")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
