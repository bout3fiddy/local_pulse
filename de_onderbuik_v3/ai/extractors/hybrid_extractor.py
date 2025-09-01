"""
Hybrid extraction orchestrator for parallel processing

This module implements the parallel extraction orchestrator that runs
both narrative generation and metadata extraction concurrently for
optimal performance.

Key Features:
- Truly parallel extraction using asyncio
- Validation of context with metadata
- Deduplication checking
- Error handling with fallbacks
- Performance monitoring

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
import hashlib
import time
import uuid
from typing import Optional, Tuple

import structlog

from ...core.config.settings import Settings
from ...core.models.extraction import HybridExtractionResult
from ...core.models.state import ExtractionState
from ..deduplication.hash_generator import ImageHashGenerator
from .metadata_extractor import MetadataExtractor
from .narrative_generator import NarrativeGenerator


logger = structlog.get_logger(__name__)


class HybridExtractor:
    """
    Orchestrates parallel extraction of narrative context and structured metadata.
    
    This service manages the concurrent extraction process, validates results,
    checks for duplicates, and ensures high-quality output.
    """
    
    def __init__(self, settings: Settings):
        """
        Initialize the hybrid extractor.
        
        @param settings: Application settings
        @type settings: Settings
        """
        self.settings = settings
        self.narrative_generator = NarrativeGenerator(settings)
        self.metadata_extractor = MetadataExtractor(settings)
        self.hash_generator = ImageHashGenerator()
        
        self.logger = logger.bind(
            service="hybrid_extractor"
        )
        
        # Concurrency control
        self.narrative_semaphore = asyncio.Semaphore(5)
        self.extraction_semaphore = asyncio.Semaphore(3)
    
    async def extract(
        self,
        image_bytes: bytes,
        check_duplicate: bool = True
    ) -> HybridExtractionResult:
        """
        Perform hybrid extraction on an image.
        
        @param image_bytes: The image to process
        @type image_bytes: bytes
        @param check_duplicate: Whether to check for duplicates
        @type check_duplicate: bool
        @return: Combined extraction result
        @rtype: HybridExtractionResult
        @raises: Exception if extraction fails
        """
        start_time = time.time()
        correlation_id = str(uuid.uuid4())
        
        # Create extraction state
        state = ExtractionState(
            image_bytes=image_bytes,
            correlation_id=correlation_id
        )
        
        try:
            self.logger.info(
                "Starting hybrid extraction",
                correlation_id=correlation_id,
                image_size=len(image_bytes)
            )
            
            # Step 1: Generate image hash
            hash_step = state.add_step("generate_hash")
            hash_step.start()
            try:
                image_hash = await self.hash_generator.generate_hash(image_bytes)
                state.image_hash = image_hash
                hash_step.complete(image_hash)
            except Exception as e:
                hash_step.fail(str(e))
                # Use fallback hash
                image_hash = hashlib.sha256(image_bytes).hexdigest()
                state.image_hash = image_hash
            
            # Step 2: Check for duplicates if enabled
            if check_duplicate and self.settings.enable_deduplication:
                dedup_step = state.add_step("check_duplicate")
                dedup_step.start()
                
                duplicate_id = await self._check_duplicate(image_hash)
                if duplicate_id:
                    state.is_duplicate = True
                    state.duplicate_id = duplicate_id
                    dedup_step.complete({"is_duplicate": True, "id": duplicate_id})
                    
                    self.logger.info(
                        "Duplicate detected",
                        correlation_id=correlation_id,
                        duplicate_of=duplicate_id
                    )
                    
                    # Return early with duplicate info
                    state.mark_complete()
                    return await self._create_duplicate_result(duplicate_id, image_hash, state)
                else:
                    dedup_step.complete({"is_duplicate": False})
            
            # Step 3: Parallel extraction
            extraction_step = state.add_step("parallel_extraction")
            extraction_step.start()
            
            # Launch both extractions concurrently
            narrative_task = asyncio.create_task(
                self._extract_narrative(image_bytes, state)
            )
            metadata_task = asyncio.create_task(
                self._extract_metadata(image_bytes, state)
            )
            
            # Wait for both to complete
            narrative_context, extracted_metadata = await asyncio.gather(
                narrative_task,
                metadata_task,
                return_exceptions=True
            )
            
            # Handle extraction failures
            if isinstance(narrative_context, Exception):
                state.add_error(f"Narrative generation failed: {str(narrative_context)}")
                narrative_context = await self._fallback_narrative(image_bytes)
            
            if isinstance(extracted_metadata, Exception):
                state.add_error(f"Metadata extraction failed: {str(extracted_metadata)}")
                extracted_metadata = await self._fallback_metadata(image_bytes)
            
            state.narrative_context = narrative_context.content if narrative_context else None
            state.structured_metadata = extracted_metadata.dict() if extracted_metadata else None
            extraction_step.complete()
            
            # Step 4: Validate and enhance
            validation_step = state.add_step("validation")
            validation_step.start()
            
            if narrative_context and extracted_metadata:
                # Validate that context contains key entities
                validated_content = await self.narrative_generator.validate_with_metadata(
                    narrative_context.content,
                    extracted_metadata.dict()
                )
                
                # Update narrative if enhanced
                if validated_content != narrative_context.content:
                    narrative_context.content = validated_content
                    narrative_context.word_count = len(validated_content.split())
            
            validation_step.complete()
            
            # Calculate total processing time
            total_time_ms = int((time.time() - start_time) * 1000)
            
            # Create final result
            result = HybridExtractionResult(
                narrative_context=narrative_context,
                structured_metadata=extracted_metadata,
                image_hash=image_hash,
                total_processing_time_ms=total_time_ms,
                parallel_execution=True,
                is_duplicate=False
            )
            
            # Mark state as complete
            state.extraction_result = result.dict()
            state.mark_complete()
            
            self.logger.info(
                "Hybrid extraction completed",
                correlation_id=correlation_id,
                total_time_ms=total_time_ms,
                validation_status=result.validation_status,
                metrics=state.get_metrics()
            )
            
            return result
            
        except Exception as e:
            state.add_error(f"Extraction failed: {str(e)}")
            state.mark_complete()
            
            self.logger.error(
                "Hybrid extraction failed",
                correlation_id=correlation_id,
                error=str(e),
                error_type=type(e).__name__,
                metrics=state.get_metrics()
            )
            raise
    
    async def _extract_narrative(self, image_bytes: bytes, state: ExtractionState):
        """
        Extract narrative context with semaphore control.
        
        @param image_bytes: Image to process
        @param state: Extraction state
        @return: Narrative context
        """
        async with self.narrative_semaphore:
            step = state.add_step("narrative_generation")
            step.start()
            try:
                result = await self.narrative_generator.generate(image_bytes)
                step.complete()
                return result
            except Exception as e:
                step.fail(str(e))
                raise
    
    async def _extract_metadata(self, image_bytes: bytes, state: ExtractionState):
        """
        Extract structured metadata with semaphore control.
        
        @param image_bytes: Image to process
        @param state: Extraction state
        @return: Extracted metadata
        """
        async with self.extraction_semaphore:
            step = state.add_step("metadata_extraction")
            step.start()
            try:
                result = await self.metadata_extractor.extract(image_bytes)
                step.complete()
                return result
            except Exception as e:
                step.fail(str(e))
                raise
    
    async def _check_duplicate(self, image_hash: str) -> Optional[str]:
        """
        Check if image is a duplicate.
        
        @param image_hash: Hash of the image
        @return: ID of duplicate if found, None otherwise
        """
        # This would integrate with deduplication service
        # For now, return None (no duplicate)
        return None
    
    async def _create_duplicate_result(
        self,
        duplicate_id: str,
        image_hash: str,
        state: ExtractionState
    ) -> HybridExtractionResult:
        """
        Create result for duplicate image.
        
        @param duplicate_id: ID of the original
        @param image_hash: Hash of this image
        @param state: Extraction state
        @return: Duplicate result
        """
        # This would fetch the original extraction
        # For now, create a minimal result
        from ...core.models.extraction import NarrativeContext, ExtractedMetadata
        
        return HybridExtractionResult(
            narrative_context=NarrativeContext(
                content="Duplicate image detected. Original extraction available.",
                word_count=8,
                generation_model="none",
                generation_time_ms=0
            ),
            structured_metadata=ExtractedMetadata(
                overall_confidence=1.0,
                extraction_model="none",
                extraction_time_ms=0
            ),
            image_hash=image_hash,
            total_processing_time_ms=state.get_total_duration_ms() or 0,
            parallel_execution=False,
            is_duplicate=True,
            duplicate_of=duplicate_id,
            similarity_score=1.0
        )
    
    async def _fallback_narrative(self, image_bytes: bytes):
        """
        Generate fallback narrative when main extraction fails.
        
        @param image_bytes: Image to process
        @return: Basic narrative context
        """
        try:
            # Try a simpler extraction
            from ...core.models.extraction import NarrativeContext
            
            self.logger.info("Using fallback narrative generation")
            
            # Could use OCR here as fallback
            return NarrativeContext(
                content="Event poster image. Detailed extraction temporarily unavailable. The poster contains event information that requires manual review for accurate details.",
                word_count=15,
                generation_model="fallback",
                generation_time_ms=0
            )
        except Exception as e:
            self.logger.error(
                "Fallback narrative failed",
                error=str(e)
            )
            return None
    
    async def _fallback_metadata(self, image_bytes: bytes):
        """
        Generate fallback metadata when main extraction fails.
        
        @param image_bytes: Image to process
        @return: Basic metadata
        """
        try:
            from ...core.models.extraction import ExtractedMetadata
            
            self.logger.info("Using fallback metadata extraction")
            
            # Return minimal metadata
            return ExtractedMetadata(
                overall_confidence=0.0,
                extraction_model="fallback",
                extraction_time_ms=0
            )
        except Exception as e:
            self.logger.error(
                "Fallback metadata failed",
                error=str(e)
            )
            return None
    
    async def process_batch(
        self,
        images: list[bytes],
        max_concurrent: int = 10
    ) -> list[HybridExtractionResult]:
        """
        Process multiple images in batch with concurrency control.
        
        @param images: List of image bytes to process
        @param max_concurrent: Maximum concurrent extractions
        @return: List of extraction results
        """
        from ...core.models.state import BatchProcessingState
        
        batch_state = BatchProcessingState(
            batch_id=str(uuid.uuid4()),
            total_items=len(images)
        )
        
        self.logger.info(
            "Starting batch extraction",
            batch_id=batch_state.batch_id,
            total_items=len(images),
            max_concurrent=max_concurrent
        )
        
        # Process in chunks to respect concurrency limits
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def process_with_semaphore(idx: int, img: bytes):
            async with semaphore:
                try:
                    result = await self.extract(img)
                    batch_state.update_progress(f"image_{idx}", True, result.dict())
                    return result
                except Exception as e:
                    batch_state.update_progress(f"image_{idx}", False)
                    self.logger.error(
                        "Batch item failed",
                        batch_id=batch_state.batch_id,
                        item_index=idx,
                        error=str(e)
                    )
                    return None
        
        # Create tasks for all images
        tasks = [
            process_with_semaphore(i, img)
            for i, img in enumerate(images)
        ]
        
        # Execute all tasks
        results = await asyncio.gather(*tasks)
        
        batch_state.mark_complete()
        
        self.logger.info(
            "Batch extraction completed",
            batch_id=batch_state.batch_id,
            success_rate=batch_state.get_success_rate(),
            items_per_second=batch_state.items_per_second
        )
        
        # Filter out None results from failures
        return [r for r in results if r is not None]
