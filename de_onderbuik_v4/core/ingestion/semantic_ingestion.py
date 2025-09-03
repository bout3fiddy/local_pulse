"""
PURPOSE: Document ingestion pipeline with semantic enrichment
CRITICAL COMPONENTS: SemanticIngestionPipeline handling poster/chat input
NAVIGATION: Processes event data and stores in both Pinecone and Firestore
DESIGN DECISIONS:
    - English normalization for all content
    - Parallel storage to both databases
    - Chat context accumulation
    - Background enrichment
DEPENDENCIES: vector_store, embedding_service, firestore, enrichment
EXAMPLE USAGE:
    pipeline = SemanticIngestionPipeline(...)
    await pipeline.ingest_poster(image_data, metadata)
    await pipeline.add_chat_context(event_id, "Miles Davis tribute band")
"""

import asyncio
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
import json

from core.contracts.vector_store import VectorStore, VectorDocument
from core.contracts.embeddings import EmbeddingService
from core.enrichment import DualPathEnricher

logger = logging.getLogger(__name__)

@dataclass
class IngestionResult:
    """Result of document ingestion."""
    event_id: str
    success: bool
    firestore_stored: bool
    pinecone_stored: bool
    enrichment_queued: bool
    narrative: str
    embeddings_generated: bool
    cost_usd: float

class SemanticIngestionPipeline:
    """
    Ingestion pipeline with semantic enrichment.
    
    FLOW:
    1. Extract structured data from poster/chat
    2. Generate English narrative for semantic search
    3. Create embeddings from English content
    4. Store in parallel to Pinecone and Firestore
    5. Queue background enrichment
    
    TRADE-OFFS:
    - English-only storage (cross-language search vs storage complexity)
    - Parallel storage (consistency vs performance)
    - Background enrichment (immediate availability vs completeness)
    """
    
    def __init__(
        self,
        vector_store: VectorStore,
        embedding_service: EmbeddingService,
        firestore_client,  # Assume initialized Firestore
        enrichment_service: EnrichmentService,
        unified_extractor  # From unified extraction pipeline
    ):
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self.firestore = firestore_client
        self.enrichment = enrichment_service
        self.extractor = unified_extractor
        
        # Ingestion statistics
        self.stats = {
            'posters_processed': 0,
            'chat_updates': 0,
            'embeddings_generated': 0,
            'total_cost_usd': 0.0
        }
    
    async def ingest_poster(
        self,
        image_data: bytes,
        metadata: Dict[str, Any],
        correlation_id: str = ""
    ) -> IngestionResult:
        """
        Ingest event poster with semantic enrichment.
        
        All content normalized to English for storage.
        """
        
        logger.info(
            "Starting poster ingestion",
            extra={"correlation_id": correlation_id}
        )
        
        # Extract structured data and narrative
        extraction = await self.extractor.extract_from_image(
            image_data,
            normalize_to_english=True,  # Critical for semantic search
            correlation_id=correlation_id
        )
        
        if not extraction.success:
            return IngestionResult(
                event_id="",
                success=False,
                firestore_stored=False,
                pinecone_stored=False,
                enrichment_queued=False,
                narrative="",
                embeddings_generated=False,
                cost_usd=extraction.cost_usd
            )
        
        event_id = extraction.event_id
        
        # Generate English narrative for semantic search
        narrative = self._generate_narrative(extraction.data)
        
        # Generate embeddings from English narrative
        embedding_result = await self.embedding_service.generate(
            narrative,
            correlation_id
        )
        
        embeddings_generated = bool(embedding_result)
        total_cost = extraction.cost_usd
        
        if embedding_result:
            total_cost += embedding_result.cost_usd
        
        # Parallel storage
        storage_tasks = []
        
        # Firestore storage
        storage_tasks.append(
            self._store_firestore(event_id, extraction.data, correlation_id)
        )
        
        # Pinecone storage (if embeddings available)
        if embeddings_generated:
            storage_tasks.append(
                self._store_pinecone(
                    event_id,
                    narrative,
                    embedding_result.embeddings,
                    extraction.data,
                    correlation_id
                )
            )
        
        # Execute storage in parallel
        storage_results = await asyncio.gather(
            *storage_tasks,
            return_exceptions=True
        )
        
        firestore_stored = not isinstance(storage_results[0], Exception) and storage_results[0]
        pinecone_stored = False
        
        if embeddings_generated:
            pinecone_stored = (
                len(storage_results) > 1 and
                not isinstance(storage_results[1], Exception) and
                storage_results[1]
            )
        
        # Queue enrichment
        enrichment_queued = await self._queue_enrichment(
            event_id,
            extraction.data,
            correlation_id
        )
        
        # Update stats
        self.stats['posters_processed'] += 1
        self.stats['total_cost_usd'] += total_cost
        if embeddings_generated:
            self.stats['embeddings_generated'] += 1
        
        return IngestionResult(
            event_id=event_id,
            success=True,
            firestore_stored=firestore_stored,
            pinecone_stored=pinecone_stored,
            enrichment_queued=enrichment_queued,
            narrative=narrative,
            embeddings_generated=embeddings_generated,
            cost_usd=total_cost
        )
    
    async def add_chat_context(
        self,
        event_id: str,
        chat_text: str,
        correlation_id: str = ""
    ) -> bool:
        """
        Add chat context to existing event.
        
        Updates both narrative and metadata with new information.
        """
        
        logger.info(
            f"Adding chat context to event {event_id}",
            extra={"correlation_id": correlation_id}
        )
        
        # Extract additional context from chat
        # Assume chat is already in English (translated upstream)
        additional_context = await self.extractor.extract_from_text(
            chat_text,
            correlation_id=correlation_id
        )
        
        # Update Firestore metadata
        firestore_updated = await self._update_firestore_context(
            event_id,
            additional_context,
            correlation_id
        )
        
        # Regenerate narrative with new context
        if firestore_updated:
            # Get existing data
            existing_data = await self._get_event_data(event_id)
            
            if existing_data:
                # Merge context
                merged_data = {**existing_data, **additional_context}
                
                # Generate new narrative
                new_narrative = self._generate_narrative(merged_data)
                
                # Update embeddings and Pinecone
                embedding_result = await self.embedding_service.generate(
                    new_narrative,
                    correlation_id
                )
                
                if embedding_result:
                    await self._update_pinecone(
                        event_id,
                        new_narrative,
                        embedding_result.embeddings,
                        merged_data,
                        correlation_id
                    )
        
        self.stats['chat_updates'] += 1
        
        return firestore_updated
    
    def _generate_narrative(self, data: Dict[str, Any]) -> str:
        """
        Generate English narrative from structured data.
        
        Creates rich description for semantic search.
        """
        
        parts = []
        
        # Event type and genre
        if data.get('genre'):
            parts.append(f"{data['genre']} event")
        
        # Venue atmosphere
        if data.get('venue_name'):
            parts.append(f"at {data['venue_name']}")
        
        # Artists
        if data.get('artists'):
            artists_str = ", ".join(data['artists'][:3])
            parts.append(f"featuring {artists_str}")
        
        # Date and time
        if data.get('date'):
            parts.append(f"on {data['date']}")
        
        # Special features from description
        if data.get('description'):
            parts.append(data['description'])
        
        # Atmosphere keywords
        if data.get('atmosphere'):
            parts.append(f"Atmosphere: {data['atmosphere']}")
        
        # Additional context
        if data.get('special_features'):
            features = ", ".join(data['special_features'])
            parts.append(f"Special features: {features}")
        
        return " ".join(parts)
    
    async def _store_firestore(
        self,
        event_id: str,
        data: Dict[str, Any],
        correlation_id: str
    ) -> bool:
        """Store structured data in Firestore."""
        
        try:
            await self.firestore.collection('events').document(event_id).set(data)
            logger.info(f"Stored event {event_id} in Firestore")
            return True
        except Exception as e:
            logger.error(f"Firestore storage failed: {e}")
            return False
    
    async def _store_pinecone(
        self,
        event_id: str,
        narrative: str,
        embeddings: List[float],
        metadata: Dict[str, Any],
        correlation_id: str
    ) -> bool:
        """Store vector and narrative in Pinecone."""
        
        document = VectorDocument(
            id=event_id,
            vector=embeddings,
            content=narrative,  # English narrative
            metadata=metadata
        )
        
        return await self.vector_store.upsert(
            [document],
            correlation_id
        )
    
    async def _queue_enrichment(
        self,
        event_id: str,
        data: Dict[str, Any],
        correlation_id: str
    ) -> bool:
        """Queue background enrichment."""
        
        try:
            await self.enrichment.enqueue_enrichment(
                event_id,
                data,
                correlation_id
            )
            return True
        except Exception as e:
            logger.error(f"Failed to queue enrichment: {e}")
            return False
    
    async def _get_event_data(self, event_id: str) -> Optional[Dict[str, Any]]:
        """Get existing event data from Firestore."""
        
        try:
            doc = await self.firestore.collection('events').document(event_id).get()
            return doc.to_dict() if doc.exists else None
        except Exception as e:
            logger.error(f"Failed to get event data: {e}")
            return None
    
    async def _update_firestore_context(
        self,
        event_id: str,
        additional_context: Dict[str, Any],
        correlation_id: str
    ) -> bool:
        """Update Firestore with additional context."""
        
        try:
            await self.firestore.collection('events').document(event_id).update(
                additional_context
            )
            return True
        except Exception as e:
            logger.error(f"Failed to update Firestore: {e}")
            return False
    
    async def _update_pinecone(
        self,
        event_id: str,
        narrative: str,
        embeddings: List[float],
        metadata: Dict[str, Any],
        correlation_id: str
    ) -> bool:
        """Update Pinecone with new narrative and embeddings."""
        
        # Pinecone upsert will update existing document
        return await self._store_pinecone(
            event_id,
            narrative,
            embeddings,
            metadata,
            correlation_id
        )
