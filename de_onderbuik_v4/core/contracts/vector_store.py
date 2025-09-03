"""
PURPOSE: Contract for vector storage operations
CRITICAL COMPONENTS: VectorStore abstract class, VectorDocument dataclass
NAVIGATION: Defines interface for all vector databases (Pinecone, Weaviate, etc.)
DESIGN DECISIONS: 
    - Async-first for performance
    - Metadata support for filtering
    - Batch operations for efficiency
DEPENDENCIES: None (pure contract)
EXAMPLE USAGE:
    store: VectorStore = PineconeVectorStore(...)
    results = await store.search(embeddings, top_k=10)
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from enum import Enum

class VectorStoreStatus(Enum):
    """Vector store operational status."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"

@dataclass
class VectorDocument:
    """Document for vector storage."""
    id: str
    vector: List[float]
    content: str  # Original text in English
    metadata: Dict[str, Any]

@dataclass 
class VectorSearchResult:
    """Result from vector search."""
    id: str
    content: str
    score: float
    metadata: Dict[str, Any]

class VectorStore(ABC):
    """
    Abstract interface for vector storage systems.
    
    CONTRACT:
    - Must store and retrieve vectors with metadata
    - Must support filtered search
    - Must handle failures gracefully
    - Must work with English content only
    """
    
    @abstractmethod
    async def upsert(
        self,
        documents: List[VectorDocument],
        correlation_id: str = ""
    ) -> bool:
        """Store or update documents. Returns success status."""
        pass
    
    @abstractmethod
    async def search(
        self,
        vector: List[float],
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        correlation_id: str = ""
    ) -> List[VectorSearchResult]:
        """Search for similar vectors. Returns empty list on failure."""
        pass
    
    @abstractmethod
    async def delete(
        self,
        ids: List[str],
        correlation_id: str = ""
    ) -> bool:
        """Delete documents by ID. Returns success status."""
        pass
    
    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """Check store health and connectivity."""
        pass
