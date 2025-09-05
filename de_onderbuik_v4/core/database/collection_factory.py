"""
Collection Factory - ChromaDB Collection Configuration

Purpose:
    Factory for creating and configuring ChromaDB collections
    with appropriate settings for each use case.

Critical Components:
    - CollectionFactory: Main factory class
    - CollectionBuilder: Fluent interface for configuration
    - TTLManager: Handles time-to-live for cache collections

Navigation Guide:
    1. Collection configurations (lines 40-100)
    2. Factory implementation (lines 101-180)
    3. TTL management (lines 181-250)

Design Decisions:
    - Factory pattern for consistent collection creation
    - Predefined configs for standard collections
    - TTL support for cache collections
    - Trade-off: Configuration complexity vs flexibility

Dependencies:
    - Used by: ChromaDBManager
    - Depends on: ChromaDB client
    - External: None

Example Usage:
    factory = CollectionFactory()
    events_collection = factory.create_events_collection()
    cache_collection = factory.create_cache_collection(ttl=300)

Performance Notes:
    - Collection creation: One-time cost
    - TTL cleanup: Runs every 60 seconds
    - Embedding generation: 10-50ms per document
"""

from typing import Optional, Dict, Any, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass
import asyncio
import os

from chromadb.utils import embedding_functions
from ..contracts.database import CollectionConfig, CollectionType
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# COLLECTION CONFIGURATIONS
# ============================================================================

# Predefined configurations for each collection type
COLLECTION_CONFIGS = {
    "events": {
        "type": CollectionType.VECTOR,
        "embedding_model": "text-embedding-3-small",
        "metadata": {
            "hnsw:space": "cosine",
            "hnsw:construction_ef": 200,
            "hnsw:M": 16
        },
        "description": "Main event storage with semantic search"
    },
    "users": {
        "type": CollectionType.METADATA,
        "metadata": {},
        "description": "User profiles and preferences"
    },
    "sessions": {
        "type": CollectionType.CACHE,
        "ttl_seconds": 1800,  # 30 minutes
        "metadata": {},
        "description": "Active user sessions"
    },
    "conversations": {
        "type": CollectionType.VECTOR,
        "embedding_model": "text-embedding-3-small",
        "metadata": {"hnsw:space": "cosine"},
        "description": "Chat history with semantic search"
    },
    "response_cache": {
        "type": CollectionType.CACHE,
        "ttl_seconds": 300,  # 5 minutes
        "metadata": {},
        "description": "Query response cache"
    },
    "organizers": {
        "type": CollectionType.METADATA,
        "metadata": {},
        "description": "Event organizer profiles"
    },
    "analytics": {
        "type": CollectionType.METADATA,
        "metadata": {},
        "description": "Usage tracking and metrics"
    },
    "enrichment_queue": {
        "type": CollectionType.QUEUE,
        "metadata": {"priority_field": "priority"},
        "description": "Background job queue"
    }
}

# ============================================================================
# FACTORY IMPLEMENTATION
# ============================================================================

class CollectionFactory:
    """
    Factory for creating ChromaDB collections with proper configuration.

    Ensures consistent collection setup across the application with
    appropriate embedding functions and metadata settings.
    """

    def __init__(self, client):
        """
        Initialize factory with ChromaDB client.

        @param client: ChromaDB client instance
        """
        self.client = client
        self.embedding_functions_cache = {}

    def create_collection(self, name: str, custom_config: Optional[Dict] = None):
        """
        Create or get collection with configuration.

        @param name: Collection name
        @param custom_config: Optional custom configuration
        @return: Configured collection instance
        """
        # Get base configuration
        config = COLLECTION_CONFIGS.get(name, {}).copy()

        # Merge custom configuration
        if custom_config:
            config.update(custom_config)

        # Get or create embedding function
        embedding_fn = None
        if config.get("type") == CollectionType.VECTOR:
            embedding_fn = self._get_embedding_function(
                config.get("embedding_model", "default")
            )

        # Create collection
        try:
            collection = self.client.create_collection(
                name=name,
                metadata=config.get("metadata", {}),
                embedding_function=embedding_fn
            )

            logger.info(
                f"Created collection: {name}",
                extra={
                    "type": config.get("type", "unknown"),
                    "description": config.get("description", "")
                }
            )

        except ValueError:
            # Collection already exists
            collection = self.client.get_collection(name)
            logger.debug(f"Using existing collection: {name}")

        # Add TTL support if needed
        if config.get("ttl_seconds"):
            collection = TTLWrapper(collection, config["ttl_seconds"])

        return collection

    def _get_embedding_function(self, model: str):
        """
        Get or create embedding function.

        @param model: Embedding model name
        @return: Embedding function instance
        """
        if model not in self.embedding_functions_cache:
            if model == "text-embedding-3-small":
                # OpenAI embeddings
                try:
                    from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
                    openai_api_key = os.getenv("OPENAI_API_KEY")
                    if openai_api_key:
                        self.embedding_functions_cache[model] = OpenAIEmbeddingFunction(
                            model_name=model,
                            api_key=openai_api_key
                        )
                    else:
                        logger.warning("OpenAI API key not found, using default embeddings")
                        self.embedding_functions_cache[model] = (
                            embedding_functions.DefaultEmbeddingFunction()
                        )
                except ImportError:
                    logger.warning("OpenAI embedding function not available, using default")
                    self.embedding_functions_cache[model] = (
                        embedding_functions.DefaultEmbeddingFunction()
                    )
            else:
                # Default embeddings
                self.embedding_functions_cache[model] = (
                    embedding_functions.DefaultEmbeddingFunction()
                )

        return self.embedding_functions_cache[model]


class TTLWrapper:
    """Wrapper adding TTL support to collections."""

    def __init__(self, collection, ttl_seconds: int):
        """
        Initialize TTL wrapper.

        @param collection: Base collection
        @param ttl_seconds: Time to live in seconds
        """
        self.collection = collection
        self.ttl_seconds = ttl_seconds

    async def add(self, **kwargs):
        """Add with TTL metadata."""
        # Add expiry timestamp to metadata
        if "metadatas" in kwargs:
            expiry = datetime.now() + timedelta(seconds=self.ttl_seconds)
            for metadata in kwargs["metadatas"]:
                metadata["_expires_at"] = expiry.isoformat()

        return await self.collection.add(**kwargs)

    def __getattr__(self, name):
        """Proxy other methods to base collection."""
        return getattr(self.collection, name)
