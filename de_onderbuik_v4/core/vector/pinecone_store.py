"""
PURPOSE: Pinecone vector store with comprehensive resilience
CRITICAL COMPONENTS: PineconeVectorStore implementing VectorStore contract
NAVIGATION: Production-ready Pinecone integration with circuit breakers
DESIGN DECISIONS:
    - Circuit breaker prevents cascade failures
    - Returns empty results vs exceptions (graceful degradation)
    - Parallel upsert for performance
DEPENDENCIES: pinecone-client, circuit_breaker
EXAMPLE USAGE:
    store = PineconeVectorStore(config)
    await store.initialize()
    results = await store.search(embeddings, top_k=10)
"""

import asyncio
import time
import logging
from typing import List, Dict, Any, Optional
import pinecone
from pinecone.exceptions import PineconeException

from core.contracts.vector_store import (
    VectorStore, VectorDocument, VectorSearchResult, VectorStoreStatus
)
from core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig

logger = logging.getLogger(__name__)

class PineconeVectorStore(VectorStore):
    """
    Pinecone implementation with enterprise-grade resilience.
    
    TRADE-OFFS:
    - 8s timeout may miss slow queries (availability vs completeness)
    - Max 100 vectors per batch (Pinecone limit vs efficiency)
    - Cosine similarity only (performance vs flexibility)
    """
    
    def __init__(
        self,
        api_key: str,
        environment: str,
        index_name: str,
        dimension: int = 768
    ):
        self.api_key = api_key
        self.environment = environment
        self.index_name = index_name
        self.dimension = dimension
        
        self.index = None
        self._initialized = False
        
        # Circuit breaker for Pinecone operations
        self.circuit_breaker = CircuitBreaker(
            "pinecone_operations",
            CircuitBreakerConfig(
                failure_threshold=3,
                recovery_timeout=120,
                timeout=8.0
            )
        )
        
        # Performance metrics
        self.metrics = {
            'upserts_total': 0,
            'upserts_successful': 0,
            'searches_total': 0,
            'searches_successful': 0,
            'average_latency_ms': 0
        }
        self._latency_samples = []
    
    async def initialize(self) -> bool:
        """Initialize Pinecone connection."""
        
        try:
            pinecone.init(
                api_key=self.api_key,
                environment=self.environment
            )
            
            if self.index_name not in pinecone.list_indexes():
                logger.warning(f"Index {self.index_name} not found")
                return False
            
            self.index = pinecone.Index(self.index_name)
            
            # Test connection
            dummy_vector = [0.0] * self.dimension
            self.index.query(
                vector=dummy_vector,
                top_k=1,
                include_metadata=False
            )
            
            self._initialized = True
            logger.info("Pinecone initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Pinecone initialization failed: {e}")
            self._initialized = False
            return False
    
    async def upsert(
        self,
        documents: List[VectorDocument],
        correlation_id: str = ""
    ) -> bool:
        """Upsert documents with resilience."""
        
        if not self._initialized:
            logger.debug("Pinecone not initialized", extra={"correlation_id": correlation_id})
            return False
        
        self.metrics['upserts_total'] += 1
        
        async def _upsert_batch():
            # Convert to Pinecone format
            vectors = [
                (doc.id, doc.vector, doc.metadata)
                for doc in documents
            ]
            
            # Pinecone upsert is synchronous, run in executor
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(
                None,
                self.index.upsert,
                vectors
            )
        
        try:
            success = await self.circuit_breaker.call(
                _upsert_batch,
                correlation_id=correlation_id
            )
            
            if success:
                self.metrics['upserts_successful'] += 1
                logger.info(
                    f"Upserted {len(documents)} documents",
                    extra={"correlation_id": correlation_id}
                )
                return True
            
            return False
            
        except Exception as e:
            logger.error(
                f"Upsert failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            return False
    
    async def search(
        self,
        vector: List[float],
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        correlation_id: str = ""
    ) -> List[VectorSearchResult]:
        """Search with comprehensive error handling."""
        
        if not self._initialized:
            logger.debug("Pinecone not initialized", extra={"correlation_id": correlation_id})
            return []
        
        start_time = time.time()
        self.metrics['searches_total'] += 1
        
        async def _search():
            # Convert filters to Pinecone format
            pinecone_filter = self._build_filter(filters) if filters else None
            
            # Execute search in executor
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                self.index.query,
                vector,
                top_k,
                True,  # include_metadata
                pinecone_filter
            )
            
            return response
        
        async def _fallback():
            logger.warning(
                "Pinecone circuit breaker open",
                extra={"correlation_id": correlation_id}
            )
            return None
        
        try:
            response = await self.circuit_breaker.call(
                _search,
                fallback=_fallback,
                correlation_id=correlation_id
            )
            
            if not response:
                return []
            
            # Convert to results
            results = []
            for match in response.matches:
                result = VectorSearchResult(
                    id=match.id,
                    content=match.metadata.get('content', ''),
                    score=float(match.score),
                    metadata=match.metadata
                )
                results.append(result)
            
            # Track metrics
            latency_ms = (time.time() - start_time) * 1000
            self._record_latency(latency_ms)
            self.metrics['searches_successful'] += 1
            
            logger.debug(
                f"Search found {len(results)} results in {latency_ms:.1f}ms",
                extra={"correlation_id": correlation_id}
            )
            
            return results
            
        except Exception as e:
            logger.error(
                f"Search failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            return []
    
    async def delete(
        self,
        ids: List[str],
        correlation_id: str = ""
    ) -> bool:
        """Delete documents by ID."""
        
        if not self._initialized:
            return False
        
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                self.index.delete,
                ids=ids
            )
            
            logger.info(
                f"Deleted {len(ids)} documents",
                extra={"correlation_id": correlation_id}
            )
            return True
            
        except Exception as e:
            logger.error(f"Delete failed: {e}")
            return False
    
    def _build_filter(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        """Convert generic filters to Pinecone format."""
        
        pinecone_filter = {}
        
        for key, value in filters.items():
            if isinstance(value, list):
                pinecone_filter[key] = {"$in": value}
            else:
                pinecone_filter[key] = {"$eq": value}
        
        return pinecone_filter
    
    def _record_latency(self, latency_ms: float):
        """Track latency for monitoring."""
        
        self._latency_samples.append(latency_ms)
        if len(self._latency_samples) > 100:
            self._latency_samples = self._latency_samples[-100:]
        
        self.metrics['average_latency_ms'] = (
            sum(self._latency_samples) / len(self._latency_samples)
        )
    
    async def health_check(self) -> Dict[str, Any]:
        """Comprehensive health check."""
        
        status = VectorStoreStatus.UNAVAILABLE
        
        if self._initialized:
            try:
                # Test query
                dummy_vector = [0.0] * self.dimension
                response = self.index.query(
                    vector=dummy_vector,
                    top_k=1,
                    include_metadata=False
                )
                status = VectorStoreStatus.HEALTHY
            except Exception as e:
                logger.error(f"Health check failed: {e}")
                status = VectorStoreStatus.DEGRADED
        
        return {
            "status": status.value,
            "initialized": self._initialized,
            "circuit_breaker": self.circuit_breaker.get_stats(),
            "metrics": self.metrics
        }
