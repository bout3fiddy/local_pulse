"""
Progressive enhancement strategy for incremental enrichment.

This module implements the progressive enhancement strategy that enriches
contexts incrementally with optimistic locking to prevent race conditions.

Key Features:
- Progressive multi-round enrichment
- Optimistic locking for concurrency control
- Entity tracking and deduplication
- Quality metrics and information gain

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field

import structlog
from google.cloud import firestore

from ...core.config.settings import Settings
from .entity_extractor import EntityExtractor, Entity
from .tavily_enricher import TavilyEnricher
from .synthesizer import EnrichmentSynthesizer

logger = structlog.get_logger(__name__)


@dataclass
class EnhancementResult:
    """
    Result of progressive enhancement operation.
    
    @param success: Whether enhancement succeeded
    @type success: bool
    @param entities_enriched: Number of entities enriched
    @type entities_enriched: int
    @param new_length: Length of enhanced context
    @type new_length: int
    @param round: Current enrichment round
    @type round: int
    @param skipped: Whether enhancement was skipped
    @type skipped: bool
    @param reason: Reason for skipping if applicable
    @type reason: Optional[str]
    @param information_gain: Measure of information added
    @type information_gain: Optional[float]
    """
    success: bool = False
    entities_enriched: int = 0
    new_length: int = 0
    round: int = 0
    skipped: bool = False
    reason: Optional[str] = None
    information_gain: Optional[float] = None


class ConcurrentModificationError(Exception):
    """Exception raised when concurrent modification is detected."""
    pass


class ProgressiveEnhancer:
    """
    Enhance contexts incrementally with concurrency control.
    
    This service manages the progressive enrichment of contexts,
    handling concurrent modifications and quality control.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize progressive enhancer.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        """
        self.settings = settings or Settings()
        
        # Configuration
        self.max_enrichment_rounds = 3
        self.min_time_between_rounds = 3600  # 1 hour in seconds
        self.max_retry_attempts = 3
        self.max_entities_per_round = 3
        
        # Initialize services
        self.entity_extractor = EntityExtractor(settings)
        self.tavily_enricher = TavilyEnricher(settings)
        self.enrichment_synthesizer = EnrichmentSynthesizer(settings)
        
        # Storage (will be injected)
        self.storage = None
        self.firestore = None
        
        self.logger = logger.bind(service="progressive_enhancer")
    
    def set_storage(self, storage: Any, firestore_client: Any) -> None:
        """
        Set storage dependencies.
        
        @param storage: Storage interface
        @type storage: Any
        @param firestore_client: Firestore client
        @type firestore_client: Any
        """
        self.storage = storage
        self.firestore = firestore_client
    
    async def enhance_context(self, context_id: str) -> EnhancementResult:
        """
        Progressively enrich a context with optimistic locking.
        
        @param context_id: ID of context to enhance
        @type context_id: str
        @return: Enhancement result
        @rtype: EnhancementResult
        """
        self.logger.info(
            "Starting progressive enhancement",
            context_id=context_id
        )
        
        for attempt in range(self.max_retry_attempts):
            try:
                # Load current context with version info
                context_doc = await self._get_context_with_version(context_id)
                if not context_doc:
                    return EnhancementResult(
                        skipped=True,
                        reason="context_not_found"
                    )
                
                metadata = await self._get_metadata(context_id)
                
                # Store the version we're working with
                working_version = context_doc.get("version", 0)
                working_updated_at = context_doc.get("updated_at")
                
                # Check enrichment history
                enrichment_count = metadata.get("enrichment_count", 0)
                if enrichment_count >= self.max_enrichment_rounds:
                    self.logger.info(
                        "Max enrichment rounds reached",
                        context_id=context_id,
                        rounds=enrichment_count
                    )
                    return EnhancementResult(
                        skipped=True,
                        reason="max_rounds"
                    )
                
                # Check time since last enrichment
                last_enriched = metadata.get("last_enriched")
                if last_enriched:
                    if isinstance(last_enriched, str):
                        last_enriched = datetime.fromisoformat(last_enriched)
                    
                    time_since = (datetime.now() - last_enriched).total_seconds()
                    if time_since < self.min_time_between_rounds:
                        self.logger.info(
                            "Too soon since last enrichment",
                            context_id=context_id,
                            time_since=time_since
                        )
                        return EnhancementResult(
                            skipped=True,
                            reason="too_recent"
                        )
                
                # Extract entities not yet enriched
                current_content = context_doc.get("content", "")
                enriched_entities = metadata.get("enriched_entities", [])
                
                entities = await self.entity_extractor.extract_new_entities(
                    current_content,
                    enriched_entities
                )
                
                if not entities:
                    self.logger.info(
                        "No new entities to enrich",
                        context_id=context_id
                    )
                    return EnhancementResult(
                        skipped=True,
                        reason="no_new_entities"
                    )
                
                # Enrich top entities
                enrichments = []
                newly_enriched_entities = []
                
                for entity in entities[:self.max_entities_per_round]:
                    self.logger.info(
                        "Enriching entity",
                        entity_name=entity.name,
                        category=entity.category
                    )
                    
                    # Get enrichment from Tavily
                    enrichment_text = await self.tavily_enricher.enrich_entity(entity)
                    
                    if enrichment_text:
                        # Synthesize into natural addition
                        synthesized = await self.enrichment_synthesizer.synthesize_findings(
                            current_content,
                            entity,
                            [{"snippet": enrichment_text}]  # Wrap for expected format
                        )
                        
                        if synthesized:
                            enrichments.append(synthesized)
                            newly_enriched_entities.append(entity.name)
                            self.logger.info(
                                "Entity enriched successfully",
                                entity_name=entity.name
                            )
                
                if not enrichments:
                    self.logger.warning(
                        "No successful enrichments",
                        context_id=context_id
                    )
                    return EnhancementResult(
                        skipped=True,
                        reason="no_enrichments"
                    )
                
                # Merge enrichments into context
                enhanced_context = await self.enrichment_synthesizer.merge_enrichments(
                    current_content,
                    enrichments
                )
                
                # Calculate information gain
                information_gain = self._calculate_information_gain(
                    current_content,
                    enhanced_context
                )
                
                # Update all enriched entities list
                all_enriched = enriched_entities + newly_enriched_entities
                
                # Atomic update with version check
                update_success = await self._update_context_atomic(
                    context_id=context_id,
                    new_content=enhanced_context,
                    enriched_entities=all_enriched,
                    round=enrichment_count + 1,
                    expected_version=working_version,
                    expected_updated_at=working_updated_at
                )
                
                if update_success:
                    self.logger.info(
                        "Enhancement completed successfully",
                        context_id=context_id,
                        entities_enriched=len(newly_enriched_entities),
                        round=enrichment_count + 1,
                        information_gain=information_gain
                    )
                    
                    return EnhancementResult(
                        success=True,
                        entities_enriched=len(newly_enriched_entities),
                        new_length=len(enhanced_context),
                        round=enrichment_count + 1,
                        information_gain=information_gain
                    )
                else:
                    # Version mismatch - another worker updated the context
                    self.logger.info(
                        f"Version mismatch for context {context_id}, retrying (attempt {attempt + 1})"
                    )
                    await asyncio.sleep(1 * (attempt + 1))  # Brief backoff
                    continue
                    
            except ConcurrentModificationError as e:
                self.logger.warning(
                    f"Concurrent modification detected: {e}",
                    context_id=context_id,
                    attempt=attempt + 1
                )
                if attempt < self.max_retry_attempts - 1:
                    await asyncio.sleep(2 * (attempt + 1))
                    continue
                else:
                    # Max retries reached
                    return EnhancementResult(
                        skipped=True,
                        reason="concurrent_modification"
                    )
                    
            except Exception as e:
                self.logger.error(
                    "Enhancement failed",
                    context_id=context_id,
                    error=str(e),
                    error_type=type(e).__name__
                )
                return EnhancementResult(
                    skipped=True,
                    reason=f"error: {str(e)}"
                )
        
        # Failed after all retries
        return EnhancementResult(
            skipped=True,
            reason="max_retries_exceeded"
        )
    
    async def _get_context_with_version(self, context_id: str) -> Optional[Dict[str, Any]]:
        """
        Get context document with version information.
        
        @param context_id: Context ID
        @type context_id: str
        @return: Context document with version
        @rtype: Optional[Dict[str, Any]]
        """
        if self.storage:
            # Try to get from storage interface
            context = await self.storage.retrieve(context_id)
            if context:
                return {
                    "content": context.content,
                    "version": getattr(context, "version", 0),
                    "updated_at": context.updated_at
                }
        
        # Fallback to direct Firestore query if available
        if self.firestore:
            doc_ref = self.firestore.collection("contexts").document(context_id)
            doc = doc_ref.get()
            if doc.exists:
                return doc.to_dict()
        
        return None
    
    async def _get_metadata(self, context_id: str) -> Dict[str, Any]:
        """
        Get metadata for context.
        
        @param context_id: Context ID
        @type context_id: str
        @return: Metadata dictionary
        @rtype: Dict[str, Any]
        """
        if self.firestore:
            doc_ref = self.firestore.collection("metadata").document(context_id)
            doc = doc_ref.get()
            if doc.exists:
                return doc.to_dict()
        
        return {}
    
    async def _update_context_atomic(
        self,
        context_id: str,
        new_content: str,
        enriched_entities: List[str],
        round: int,
        expected_version: int,
        expected_updated_at: datetime
    ) -> bool:
        """
        Atomically update context with optimistic locking.
        
        @param context_id: Context ID
        @type context_id: str
        @param new_content: New enriched content
        @type new_content: str
        @param enriched_entities: List of all enriched entities
        @type enriched_entities: List[str]
        @param round: Current enrichment round
        @type round: int
        @param expected_version: Expected document version
        @type expected_version: int
        @param expected_updated_at: Expected last update time
        @type expected_updated_at: datetime
        @return: True if update succeeded
        @rtype: bool
        """
        if not self.firestore:
            # Without Firestore, can't do atomic updates
            self.logger.warning("No Firestore client for atomic update")
            return False
        
        try:
            # Use Firestore transaction
            transaction = self.firestore.transaction()
            
            @firestore.transactional
            def update_in_transaction(transaction):
                # Get current document
                doc_ref = self.firestore.collection("contexts").document(context_id)
                doc = doc_ref.get(transaction=transaction)
                
                if not doc.exists:
                    raise ValueError(f"Context {context_id} not found")
                
                current_data = doc.to_dict()
                
                # Check version hasn't changed
                current_version = current_data.get("version", 0)
                current_updated = current_data.get("updated_at")
                
                if current_version != expected_version:
                    # Version mismatch
                    return False
                
                # Perform update with new version
                update_data = {
                    "content": new_content,
                    "version": expected_version + 1,
                    "updated_at": datetime.now(),
                    "enrichment_count": round
                }
                
                transaction.update(doc_ref, update_data)
                
                # Update metadata document
                metadata_ref = self.firestore.collection("metadata").document(context_id)
                metadata_update = {
                    "enriched_entities": enriched_entities,
                    "enrichment_count": round,
                    "last_enriched": datetime.now()
                }
                
                transaction.set(metadata_ref, metadata_update, merge=True)
                
                return True
            
            # Execute transaction
            success = update_in_transaction(transaction)
            return success
            
        except Exception as e:
            self.logger.error(
                "Atomic update failed",
                context_id=context_id,
                error=str(e)
            )
            return False
    
    def _calculate_information_gain(self, original: str, enhanced: str) -> float:
        """
        Calculate information gain from enrichment.
        
        @param original: Original content
        @type original: str
        @param enhanced: Enhanced content
        @type enhanced: str
        @return: Information gain metric
        @rtype: float
        """
        # Simple metric: relative increase in content length
        if not original:
            return 0.0
        
        original_length = len(original)
        enhanced_length = len(enhanced)
        
        if enhanced_length <= original_length:
            return 0.0
        
        gain = (enhanced_length - original_length) / original_length
        
        # Cap at 100% gain
        return min(1.0, gain)
