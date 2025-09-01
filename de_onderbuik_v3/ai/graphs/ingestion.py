"""
Main ingestion graph for poster processing.

This module implements the LangGraph-based ingestion pipeline
that orchestrates extraction, deduplication, storage, and job queueing.
"""

import logging
import time
from typing import Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from langgraph.graph import StateGraph, END

from .states.ingestion_state import IngestionState
from .nodes import (
    PreprocessingNodes,
    ExtractionNodes,
    EmbeddingNodes,
    DeduplicationNodes,
    StorageNodes,
    ErrorNodes
)
from .conditions import (
    should_check_duplicates,
    duplicate_decision,
    error_recovery_decision,
    should_queue_enrichment
)
from ..extractors.hybrid_extractor import HybridExtractor
from ..deduplication.hash_generator import ImageHashGenerator as HashGenerator
from ...core.interfaces.storage import StorageInterface
from ...core.interfaces.embedding import EmbeddingInterface
from ...core.config.settings import Settings
from ...workers import QueueManager, EnrichmentJob, JobPriority

logger = logging.getLogger(__name__)


class IngestionResult(BaseModel):
    """
    Result of ingestion pipeline execution.
    
    @field success: Whether ingestion succeeded
    @type success: bool
    
    @field context_id: ID of stored context document
    @type context_id: Optional[str]
    
    @field enrichment_job_id: ID of queued enrichment job
    @type enrichment_job_id: Optional[str]
    
    @field processing_time_ms: Processing time in milliseconds
    @type processing_time_ms: int
    
    @field errors: List of errors encountered
    @type errors: list
    
    @field requires_review: Whether manual review is needed
    @type requires_review: bool
    
    @field is_duplicate: Whether content was duplicate
    @type is_duplicate: bool
    
    @field similarity_score: Similarity score if duplicate
    @type similarity_score: Optional[float]
    """
    
    success: bool
    context_id: Optional[str] = None
    enrichment_job_id: Optional[str] = None
    processing_time_ms: int = 0
    errors: list = Field(default_factory=list)
    requires_review: bool = False
    is_duplicate: bool = False
    similarity_score: Optional[float] = None
    narrative_context: Optional[str] = None
    extracted_metadata: Optional[dict] = None
    context_document_id: Optional[str] = None


class IngestionGraph:
    """
    LangGraph-based ingestion pipeline.
    
    Orchestrates the complete ingestion flow from image processing
    through extraction, deduplication, storage, and job queueing.
    """
    
    def __init__(
        self,
        settings: Optional[Settings] = None,
        extractor: Optional[HybridExtractor] = None,
        storage: Optional[StorageInterface] = None,
        embedding_service: Optional[EmbeddingInterface] = None,
        queue_manager: Optional[QueueManager] = None
    ):
        """
        Initialize the ingestion graph.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        @param extractor: Hybrid extractor for content extraction
        @type extractor: Optional[HybridExtractor]
        @param storage: Storage interface
        @type storage: Optional[StorageInterface]
        @param embedding_service: Embedding generation service
        @type embedding_service: Optional[EmbeddingInterface]
        @param queue_manager: Queue manager for background jobs
        @type queue_manager: Optional[QueueManager]
        """
        self.settings = settings or Settings()
        self.extractor = extractor or HybridExtractor(self.settings)
        self.storage = storage
        self.embedding_service = embedding_service
        self.queue_manager = queue_manager or QueueManager()
        
        # Initialize components
        self.hash_generator = HashGenerator()
        
        # Initialize nodes
        self.preprocessing_nodes = PreprocessingNodes(self.hash_generator)
        self.extraction_nodes = ExtractionNodes(self.extractor)
        self.embedding_nodes = EmbeddingNodes(self.embedding_service)
        self.deduplication_nodes = DeduplicationNodes(
            self.hash_generator,
            self.storage,
            similarity_threshold=0.95
        )
        self.storage_nodes = StorageNodes(self.storage)
        self.error_nodes = ErrorNodes(max_retries=3)
        
        # Build and compile graph
        self.compiled_graph = self._build_graph()
        
        logger.info("Initialized IngestionGraph")
    
    def _build_graph(self) -> StateGraph:
        """
        Build and compile the ingestion graph.
        
        @return: Compiled graph ready for execution
        @rtype: StateGraph
        """
        logger.info("Building ingestion graph")
        
        # Create state graph
        workflow = StateGraph(IngestionState)
        
        # Add nodes
        workflow.add_node("validate_input", self.preprocessing_nodes.validate_input_node)
        workflow.add_node("preprocess", self.preprocessing_nodes.preprocess_node)
        workflow.add_node("extract", self.extraction_nodes.extract_node)
        workflow.add_node("fallback_extraction", self.extraction_nodes.fallback_extraction_node)
        workflow.add_node("generate_embeddings", self.embedding_nodes.embedding_node)
        workflow.add_node("check_duplicates", self.deduplication_nodes.dedup_node)
        workflow.add_node("store", self.storage_nodes.store_node)
        workflow.add_node("merge_contexts", self.storage_nodes.merge_contexts_node)
        workflow.add_node("queue_enrichment", self._queue_enrichment_node)
        workflow.add_node("error_handler", self.error_nodes.error_handler_node)
        workflow.add_node("validation_error", self.error_nodes.validation_error_node)
        
        # Set entry point
        workflow.set_entry_point("validate_input")
        
        # Define sequential flow
        workflow.add_edge("validate_input", "preprocess")
        workflow.add_edge("preprocess", "extract")
        
        # Conditional routing after extraction
        workflow.add_conditional_edges(
            "extract",
            should_check_duplicates,
            {
                "generate_embeddings": "generate_embeddings",
                "fallback_extraction": "fallback_extraction",
                "error_handler": "error_handler",
                "validation_error": "validation_error"
            }
        )
        
        # Continue flow after embeddings
        workflow.add_edge("generate_embeddings", "check_duplicates")
        
        # Fallback extraction can continue to embeddings
        workflow.add_edge("fallback_extraction", "generate_embeddings")
        
        # Conditional routing after deduplication
        workflow.add_conditional_edges(
            "check_duplicates",
            duplicate_decision,
            {
                "store_new": "store",
                "return_existing": END,
                "merge_contexts": "merge_contexts"
            }
        )
        
        # Storage leads to enrichment queue check
        workflow.add_conditional_edges(
            "store",
            should_queue_enrichment,
            {
                "queue_enrichment": "queue_enrichment",
                END: END
            }
        )
        
        # Merge contexts also leads to enrichment queue check
        workflow.add_conditional_edges(
            "merge_contexts",
            should_queue_enrichment,
            {
                "queue_enrichment": "queue_enrichment",
                END: END
            }
        )
        
        # Error handler can retry or end
        workflow.add_conditional_edges(
            "error_handler",
            error_recovery_decision,
            {
                "extract": "extract",
                "fallback_extraction": "fallback_extraction",
                "store": "store",
                END: END
            }
        )
        
        # Validation error ends the flow
        workflow.add_edge("validation_error", END)
        
        # Queue enrichment ends the flow
        workflow.add_edge("queue_enrichment", END)
        
        # Compile the graph
        compiled = workflow.compile()
        
        logger.info("Graph compilation successful")
        return compiled
    
    async def _queue_enrichment_node(self, state: IngestionState) -> IngestionState:
        """
        Queue enrichment job for background processing.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with job ID
        @rtype: IngestionState
        """
        logger.info("Queueing enrichment job")
        state["updated_at"] = datetime.now()
        
        try:
            if not state.get("context_document_id"):
                logger.warning("No context document to enrich")
                return state
            
            # Create enrichment job
            job = EnrichmentJob(
                context_id=state["context_document_id"],
                priority=self._calculate_priority(state),
                metadata={
                    "source_type": state.get("source_type", "poster"),
                    "user_id": state.get("user_id"),
                    "has_venue": bool(
                        state.get("extracted_metadata", {}).get("venue_name")
                    ),
                    "has_participants": bool(
                        state.get("extracted_metadata", {}).get("participants") or 
                        state.get("extracted_metadata", {}).get("artist_names")  # Legacy support
                    ),
                    "is_duplicate": state.get("is_duplicate", False)
                }
            )
            
            # Queue with delay for rate limiting
            job_id = await self.queue_manager.queue.enqueue(
                job,
                delay_seconds=30,  # Allow time for initial queries to settle
                retry_policy={
                    "max_attempts": 3,
                    "backoff_multiplier": 2
                }
            )
            
            state["enrichment_job_id"] = job_id
            logger.info(f"Queued enrichment job {job_id}")
            
        except Exception as e:
            logger.error(f"Failed to queue enrichment: {e}")
            
            if not state.get("errors"):
                state["errors"] = []
            
            state["errors"].append({
                "node": "queue_enrichment",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
        
        return state
    
    def _calculate_priority(self, state: IngestionState) -> JobPriority:
        """
        Calculate enrichment job priority.
        
        @param state: Ingestion state
        @type state: IngestionState
        @return: Job priority
        @rtype: JobPriority
        """
        priority = JobPriority.MEDIUM
        
        # Higher priority for authenticated users
        if state.get("user_id"):
            priority = JobPriority.HIGH
        
        # Lower priority for duplicates
        if state.get("is_duplicate"):
            priority = JobPriority.LOW
        
        # Higher priority if missing key information
        metadata = state.get("extracted_metadata", {})
        has_participants = metadata.get("participants") or metadata.get("artist_names")
        if not metadata.get("venue_name") or not has_participants:
            priority = min(priority, JobPriority.HIGH)
        
        return priority
    
    async def process(
        self,
        image_bytes: bytes,
        source_type: str = "poster",
        user_id: Optional[str] = None,
        **kwargs
    ) -> IngestionResult:
        """
        Process an image through the ingestion pipeline.
        
        @param image_bytes: Raw image data
        @type image_bytes: bytes
        @param source_type: Source of the image
        @type source_type: str
        @param user_id: Optional user identifier
        @type user_id: Optional[str]
        @param kwargs: Additional parameters
        @type kwargs: dict
        @return: Ingestion result
        @rtype: IngestionResult
        """
        logger.info(f"Starting ingestion: source={source_type}, user={user_id}")
        
        # Initialize state
        initial_state = IngestionState(
            image_bytes=image_bytes,
            source_type=source_type,
            user_id=user_id,
            # Processing fields initialized as None/empty
            image_hash="",
            narrative_context=None,
            extracted_metadata=None,
            embeddings=None,
            # Deduplication fields
            is_duplicate=False,
            existing_context_id=None,
            similarity_score=None,
            # Output fields
            context_document_id=None,
            enrichment_job_id=None,
            # Error handling
            fallback_mode=False,
            requires_manual_review=False,
            errors=[],
            retry_count=0,
            processing_time_ms=0,
            # Timestamps
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        
        # Execute graph
        start_time = time.time()
        
        try:
            final_state = await self.compiled_graph.ainvoke(initial_state)
        except Exception as e:
            logger.error(f"Graph execution failed: {e}")
            return IngestionResult(
                success=False,
                errors=[{"error": str(e), "node": "graph"}],
                processing_time_ms=int((time.time() - start_time) * 1000),
                requires_review=True
            )
        
        # Calculate processing time
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        # Build result
        result = IngestionResult(
            success=(
                not final_state.get("errors") 
                and not final_state.get("requires_manual_review")
                and final_state.get("context_document_id") is not None
            ),
            context_id=final_state.get("context_document_id"),
            enrichment_job_id=final_state.get("enrichment_job_id"),
            processing_time_ms=processing_time_ms,
            errors=final_state.get("errors", []),
            requires_review=final_state.get("requires_manual_review", False),
            is_duplicate=final_state.get("is_duplicate", False),
            similarity_score=final_state.get("similarity_score"),
            narrative_context=final_state.get("narrative_context"),
            extracted_metadata=final_state.get("extracted_metadata"),
            context_document_id=final_state.get("context_document_id")
        )
        
        logger.info(
            f"Ingestion completed: success={result.success}, "
            f"context_id={result.context_id}, "
            f"time={result.processing_time_ms}ms"
        )
        
        return result
    
    async def process_batch(
        self,
        images: list,
        source_type: str = "poster",
        user_id: Optional[str] = None
    ) -> list:
        """
        Process multiple images in batch.
        
        @param images: List of image bytes
        @type images: list
        @param source_type: Source of the images
        @type source_type: str
        @param user_id: Optional user identifier
        @type user_id: Optional[str]
        @return: List of ingestion results
        @rtype: list
        """
        logger.info(f"Processing batch of {len(images)} images")
        
        # Process images concurrently with controlled parallelism
        import asyncio
        
        semaphore = asyncio.Semaphore(5)  # Limit concurrent processing
        
        async def process_with_semaphore(image_bytes):
            async with semaphore:
                return await self.process(image_bytes, source_type, user_id)
        
        results = await asyncio.gather(
            *[process_with_semaphore(img) for img in images],
            return_exceptions=True
        )
        
        # Convert exceptions to failed results
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append(
                    IngestionResult(
                        success=False,
                        errors=[{"error": str(result), "image_index": i}],
                        requires_review=True
                    )
                )
            else:
                processed_results.append(result)
        
        successful = sum(1 for r in processed_results if r.success)
        logger.info(f"Batch processing complete: {successful}/{len(images)} successful")
        
        return processed_results
