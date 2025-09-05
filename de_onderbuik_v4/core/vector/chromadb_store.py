"""
ChromaDB Vector Store - Unified Storage with Built-in Embeddings

Purpose:
    Provides vector storage and search using ChromaDB's built-in embeddings.
    Eliminates need for external embedding services (OpenAI) saving costs.

Critical Components:
    - ChromaDBVectorStore: Main vector store implementation
    - Uses ChromaDB's default embeddings (all-MiniLM-L6-v2) - FREE
    - Unified storage for vectors and metadata
    - Semantic + metadata hybrid search

Navigation Guide:
    1. __init__: Initialize ChromaDB client and collections
    2. add_event(): Store event with auto-generated embeddings
    3. search(): Semantic search with metadata filters
    4. get_by_id(): Direct retrieval

Design Decisions:
    - Use ChromaDB's default embeddings (free) vs OpenAI ($0.0001/query)
    - Single database for vectors + metadata (simpler architecture)
    - Collection per data type (events, users, sessions)
    - Trade-off: Slightly lower quality embeddings for zero cost

Dependencies:
    - Used by: Search engines, API endpoints
    - Depends on: ChromaDB
    - External: None (all local/embedded)

Example Usage:
    store = ChromaDBVectorStore()
    
    # Add event - ChromaDB generates embeddings automatically!
    store.add_event(
        event_id="evt_123",
        content="Jazz concert at Paradiso featuring Miles Davis tribute",
        metadata={"venue": "Paradiso", "date": "2024-03-22"}
    )
    
    # Search - ChromaDB handles query embedding too!
    results = store.search(
        query="jazz music tonight",
        filters={"date": "2024-03-22"},
        limit=10
    )

Performance Notes:
    - Add event: ~50ms (includes embedding generation)
    - Search: ~100ms (includes query embedding + search)
    - Storage: ~1KB per event
    - Scales to millions of events
"""

import time
import json
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta

import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions

from ..observability.structured_logger import get_logger

logger = get_logger(__name__)


class ChromaDBVectorStore:
    """
    Unified vector store using ChromaDB with built-in embeddings.
    
    Key features:
    - FREE embeddings (no API costs)
    - Unified vector + metadata storage
    - Multiple collections for different data types
    - Semantic search with metadata filtering
    """
    
    def __init__(
        self,
        persist_directory: str = "./chromadb_data"
    ):
        """
        Initialize ChromaDB vector store with built-in FREE embeddings.
        
        @param persist_directory: Directory for ChromaDB persistence
        """
        self.logger = logger
        
        # Initialize ChromaDB client
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(
                anonymized_telemetry=False,
                persist_directory=persist_directory,
                is_persistent=True
            )
        )
        
        # Use ChromaDB's FREE default embeddings (all-MiniLM-L6-v2)
        # No external API needed, no costs!
        self.embedding_function = None  # ChromaDB will use default when None
        self.logger.info("Using ChromaDB default embeddings (FREE all-MiniLM-L6-v2)")
        
        # Initialize collections with chosen embedding function
        self._init_collections()
        
        self.logger.info(
            "ChromaDB vector store initialized",
            extra={"persist_dir": persist_directory}
        )
    
    def _init_collections(self):
        """Initialize all required collections."""
        
        # Events collection - main data
        # ChromaDB will use default embedding function (all-MiniLM-L6-v2) when None
        self.events = self.client.get_or_create_collection(
            name="events",
            metadata={"description": "Event data with semantic search"}
        )
        
        # Users collection - user profiles
        self.users = self.client.get_or_create_collection(
            name="users",
            metadata={"description": "User profiles and preferences"}
        )
        
        # Sessions collection - active sessions
        self.sessions = self.client.get_or_create_collection(
            name="sessions",
            metadata={"description": "Active user sessions"}
        )
        
        # Conversations collection - chat history
        self.conversations = self.client.get_or_create_collection(
            name="conversations",
            metadata={"description": "Conversation history"}
        )
        
        # Response cache collection
        self.response_cache = self.client.get_or_create_collection(
            name="response_cache",
            metadata={"description": "Cached query responses"}
        )
        
        # Analytics collection
        self.analytics = self.client.get_or_create_collection(
            name="analytics",
            metadata={"description": "Usage analytics and metrics"}
        )
        
        self.logger.info("All collections initialized")
    
    def add_event(
        self,
        event_id: str,
        content: str,
        metadata: Dict[str, Any]
    ) -> None:
        """
        Add event to vector store.
        
        ChromaDB automatically generates embeddings!
        
        @param event_id: Unique event identifier
        @param content: Event description/narrative for embedding
        @param metadata: Event metadata (venue, date, price, etc.)
        """
        try:
            # Ensure all metadata values are strings
            clean_metadata = {}
            for key, value in metadata.items():
                if isinstance(value, (list, dict)):
                    clean_metadata[key] = json.dumps(value)
                elif value is None:
                    clean_metadata[key] = ""
                else:
                    clean_metadata[key] = str(value)
            
            # Add timestamp
            clean_metadata['indexed_at'] = datetime.now().isoformat()
            
            # ChromaDB handles embedding generation automatically!
            self.events.add(
                ids=[event_id],
                documents=[content],  # ChromaDB embeds this for FREE!
                metadatas=clean_metadata
            )
            
            self.logger.info(
                f"Event added to vector store: {event_id}",
                extra={"event_id": event_id}
            )
            
        except Exception as e:
            self.logger.error(
                f"Failed to add event: {e}",
                extra={"event_id": event_id, "error": str(e)}
            )
            raise
    
    def search(
        self,
        query: str,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search events using semantic similarity and metadata filters.
        
        ChromaDB handles query embedding automatically!
        
        @param query: Search query text
        @param filters: Metadata filters (e.g., {"venue": "Paradiso"})
        @param limit: Maximum results to return
        @return: List of matching events with scores
        """
        try:
            # Build where clause from filters
            where_clause = None
            if filters:
                where_clause = {}
                for key, value in filters.items():
                    if isinstance(value, list):
                        where_clause[key] = {"$in": [str(v) for v in value]}
                    elif isinstance(value, dict):
                        # Handle range queries
                        if "$gte" in value or "$lte" in value:
                            where_clause[key] = value
                        else:
                            where_clause[key] = json.dumps(value)
                    else:
                        where_clause[key] = str(value)
            
            # ChromaDB handles query embedding automatically!
            results = self.events.query(
                query_texts=[query],  # ChromaDB embeds this for FREE!
                where=where_clause,
                n_results=limit,
                include=["metadatas", "documents", "distances"]
            )
            
            # Format results
            formatted_results = []
            if results['ids'][0]:  # Check if we have results
                for i, event_id in enumerate(results['ids'][0]):
                    formatted_results.append({
                        'event_id': event_id,
                        'content': results['documents'][0][i],
                        'metadata': results['metadatas'][0][i],
                        'score': 1.0 - results['distances'][0][i],  # Convert distance to similarity
                        'distance': results['distances'][0][i]
                    })
            
            self.logger.info(
                f"Search completed: {len(formatted_results)} results",
                extra={
                    "query_length": len(query),
                    "num_results": len(formatted_results),
                    "has_filters": filters is not None
                }
            )
            
            return formatted_results
            
        except Exception as e:
            self.logger.error(
                f"Search failed: {e}",
                extra={"query": query[:100], "error": str(e)}
            )
            return []
    
    def get_by_id(self, event_id: str) -> Optional[Dict[str, Any]]:
        """
        Get event by ID.
        
        @param event_id: Event ID to retrieve
        @return: Event data or None if not found
        """
        try:
            result = self.events.get(
                ids=[event_id],
                include=["metadatas", "documents"]
            )
            
            if result['ids']:
                return {
                    'event_id': event_id,
                    'content': result['documents'][0],
                    'metadata': result['metadatas'][0]
                }
            
            return None
            
        except Exception as e:
            self.logger.error(
                f"Failed to get event: {e}",
                extra={"event_id": event_id, "error": str(e)}
            )
            return None
    
    def update_event(
        self,
        event_id: str,
        metadata_updates: Dict[str, Any]
    ) -> bool:
        """
        Update event metadata.
        
        @param event_id: Event ID to update
        @param metadata_updates: Metadata fields to update
        @return: True if successful
        """
        try:
            # Clean metadata
            clean_updates = {}
            for key, value in metadata_updates.items():
                if isinstance(value, (list, dict)):
                    clean_updates[key] = json.dumps(value)
                elif value is None:
                    clean_updates[key] = ""
                else:
                    clean_updates[key] = str(value)
            
            clean_updates['updated_at'] = datetime.now().isoformat()
            
            self.events.update(
                ids=[event_id],
                metadatas=clean_updates
            )
            
            self.logger.info(
                f"Event updated: {event_id}",
                extra={"event_id": event_id}
            )
            
            return True
            
        except Exception as e:
            self.logger.error(
                f"Failed to update event: {e}",
                extra={"event_id": event_id, "error": str(e)}
            )
            return False
    
    def delete_event(self, event_id: str) -> bool:
        """
        Delete event from store.
        
        @param event_id: Event ID to delete
        @return: True if successful
        """
        try:
            self.events.delete(ids=[event_id])
            
            self.logger.info(
                f"Event deleted: {event_id}",
                extra={"event_id": event_id}
            )
            
            return True
            
        except Exception as e:
            self.logger.error(
                f"Failed to delete event: {e}",
                extra={"event_id": event_id, "error": str(e)}
            )
            return False
    
    def add_to_cache(
        self,
        cache_key: str,
        response: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Add response to cache.
        
        @param cache_key: Cache key
        @param response: Response content
        @param metadata: Additional metadata
        """
        try:
            cache_metadata = metadata or {}
            cache_metadata['cached_at'] = datetime.now().isoformat()
            cache_metadata['cache_key'] = cache_key
            
            self.response_cache.add(
                ids=[cache_key],
                documents=[response],
                metadatas=cache_metadata
            )
            
        except Exception as e:
            self.logger.error(f"Failed to cache response: {e}")
    
    def get_from_cache(self, cache_key: str) -> Optional[str]:
        """
        Get response from cache.
        
        @param cache_key: Cache key
        @return: Cached response or None
        """
        try:
            result = self.response_cache.get(
                ids=[cache_key],
                include=["documents", "metadatas"]
            )
            
            if result['ids']:
                # Check if cache is still valid (1 hour TTL)
                cached_at = result['metadatas'][0].get('cached_at')
                if cached_at:
                    cache_time = datetime.fromisoformat(cached_at)
                    if datetime.now() - cache_time < timedelta(hours=1):
                        return result['documents'][0]
            
            return None
            
        except Exception as e:
            self.logger.error(f"Cache retrieval failed: {e}")
            return None
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get storage statistics.
        
        @return: Statistics about stored data
        """
        try:
            stats = {
                'events_count': self.events.count(),
                'users_count': self.users.count(),
                'sessions_count': self.sessions.count(),
                'conversations_count': self.conversations.count(),
                'cache_entries': self.response_cache.count(),
                'analytics_entries': self.analytics.count()
            }
            
            return stats
            
        except Exception as e:
            self.logger.error(f"Failed to get stats: {e}")
            return {}
