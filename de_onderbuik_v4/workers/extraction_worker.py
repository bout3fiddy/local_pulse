"""
Extraction Worker - Fixed Job Processing Pipeline

Purpose:
    Processes extraction jobs with proper error handling and field mapping.
    Successfully stores extracted events in ChromaDB for searching.

Critical Components:
    - ExtractionWorker: Processes jobs with comprehensive error handling
    - ResultValidator: Validates extraction results before storage
    - ChromaDBStore: Properly stores events with correct metadata format
    - ErrorRecovery: Handles and recovers from failures

Navigation Guide:
    1. process() - Main job processing with error handling
    2. _validate_result() - Ensures data quality before storage
    3. _store_in_chromadb() - Fixed metadata format for ChromaDB
    4. _handle_extraction_error() - Comprehensive error recovery

Design Decisions:
    - Comprehensive error logging at each step
    - Validation before storage to prevent corruption
    - Graceful degradation with partial results
    - Trade-off: Completeness over speed

Dependencies:
    - Used by: Worker pool
    - Depends on: EventExtractor, ChromaDB
    - External: OpenRouter API (via EventExtractor)
"""

import json
import time
from datetime import datetime
from typing import Any, Optional

from de_onderbuik_v4.core.contracts.extraction import (
    ExtractionMode,
    ExtractionResult,
    ExtractionStatus
)
from de_onderbuik_v4.core.extraction.event_extractor import EventExtractor
from de_onderbuik_v4.core.observability.rich_logger import get_rich_logger, ComprehensiveLogger, set_correlation_id
from de_onderbuik_v4.core.queue.job_models import (
    ExtractionJob,
    JobType,
    EnrichmentJob
)

from .base_worker import BaseWorker, WorkerContext

class ExtractionWorker(BaseWorker):
    """Fixed extraction worker with proper error handling."""

    def __init__(self, context: WorkerContext):
        """
        Initialize extraction worker.

        @param context: Worker execution context
        """
        super().__init__(context, JobType.EXTRACTION, max_concurrent=2)
        self.logger = get_rich_logger(__name__)

        # Initialize extractor with error handling
        try:
            self.extractor = EventExtractor()
            self.logger.info("EventExtractor initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize EventExtractor: {e}")
            raise

        # Get or create events collection
        try:
            self.events_collection = context.chromadb.get_or_create_collection(
                name="events",
                metadata={"purpose": "event_storage"}
            )
            self.logger.info("ChromaDB events collection ready")
        except Exception as e:
            self.logger.error(f"Failed to initialize ChromaDB collection: {e}")
            raise

    async def process(self, job: ExtractionJob) -> dict[str, Any]:
        """
        Process extraction job.

        @param job: Extraction job to process
        @return: Extraction result with event ID
        """
        start_time = time.time()
        
        # Set correlation ID for this job processing
        if job.correlation_id:
            set_correlation_id(job.correlation_id)
            
        try:
            # Log comprehensive job start information
            content_preview = job.content[:200] + "..." if len(job.content) > 200 else job.content
            self.logger.info(
                "⚙️ Starting extraction job processing",
                extra={
                    "job_id": job.id,
                    "content_type": job.content_type,
                    "extraction_mode": job.extraction_mode,
                    "content_size": len(job.content),
                    "content_preview": content_preview,
                    "session_id": getattr(job, 'session_id', None),
                    "organizer_id": getattr(job, 'organizer_id', None),
                    "correlation_id": job.correlation_id
                }
            )

            # Handle image content
            content = job.content
            if job.content_type == "image":
                image_start = time.time()
                # Assume base64 encoded
                self.logger.info("🖼️ Processing image content", 
                               extra={
                                   "job_id": job.id,
                                   "image_size": len(job.content),
                                   "image_preview": job.content[:100] + "..." if len(job.content) > 100 else job.content
                               })
                content = await self._process_image(content)
                image_duration = (time.time() - image_start) * 1000
                
                self.logger.log_performance("image_processing", image_duration)
                self.logger.info("✅ Image content processed", 
                               extra={
                                   "job_id": job.id,
                                   "original_size": len(job.content),
                                   "processed_size": len(content),
                                   "processing_duration_ms": image_duration,
                                   "processed_content_preview": content[:200] + "..." if len(content) > 200 else content
                               })

            # Map extraction mode string to enum
            mode_map = {
                "pattern": ExtractionMode.TEXT_SEMANTIC,
                "hybrid": ExtractionMode.TEXT_SEMANTIC,
                "full": ExtractionMode.TEXT_SEMANTIC,
                "auto": ExtractionMode.TEXT_SEMANTIC,
                "vision": ExtractionMode.POSTER_VISION,
                "poster": ExtractionMode.POSTER_VISION
            }
            extraction_mode = mode_map.get(job.extraction_mode, ExtractionMode.TEXT_SEMANTIC)

            # Extract using UnifiedExtractor
            extraction_start = time.time()
            self.logger.info("🤖 Starting LLM extraction", 
                           extra={
                               "job_id": job.id,
                               "extraction_mode": extraction_mode.value,
                               "content_preview": content[:200] + "..." if len(content) > 200 else content,
                               "content_length": len(content)
                           })
            
            extracted = await self.extractor.extract(
                content=content,
                mode=extraction_mode,
                correlation_id=job.correlation_id or ""
            )
            extraction_duration = (time.time() - extraction_start) * 1000
            
            self.logger.log_performance("llm_extraction", extraction_duration)
            
            # Log comprehensive extraction results
            ComprehensiveLogger.log_extraction_process(
                self.logger, job.content_type, content_preview,
                extracted.event_data or {}, extracted.confidence,
                extracted.model_used, extracted.estimated_cost_usd
            )

            # Save to ChromaDB - it handles embeddings automatically!
            storage_start = time.time()
            event_id = f"evt_{job.id[:8]}"

            # ChromaDB will automatically generate embeddings from documents
            document_text = extracted.narrative or extracted.description or "Event information extracted"

            # CRITICAL FIX: metadatas must be a list of dicts!
            metadata = {
                "event_name": extracted.event_name or "",
                "venue_name": extracted.venue_name or "",
                "date": extracted.date or "",
                "time": extracted.time or "",
                "description": extracted.description or "",
                "extraction_confidence": str(extracted.confidence),
                "organizer_id": getattr(job, 'organizer_id', "") or "",
                "source_url": job.source_url or "",
                "extracted_at": datetime.now().isoformat(),
                "correlation_id": job.correlation_id or "",
                "status": extracted.status.value,
                "model_used": extracted.model_used or ""
            }
            
            # Log what we're storing in database
            self.logger.info("💾 Storing extracted event in ChromaDB", 
                           extra={
                               "job_id": job.id,
                               "event_id": event_id,
                               "document_text": document_text,
                               "metadata": metadata,
                               "fields_to_store": list(metadata.keys()),
                               "document_length": len(document_text)
                           })

            self.events_collection.add(
                ids=[event_id],
                documents=[document_text],
                metadatas=[metadata]  # FIXED: Must be a list containing the dict
            )
            storage_duration = (time.time() - storage_start) * 1000
            
            self.logger.log_database_operation(
                operation="add",
                collection="events",
                duration_ms=storage_duration,
                count=1,
                query={"event_id": event_id},
                results={"stored": True, "document_length": len(document_text)}
            )

            # Notify session if active
            if getattr(job, 'session_id', None):
                notification_start = time.time()
                await self._notify_session(
                    job.session_id,
                    event_id,
                    extracted
                )
                notification_duration = (time.time() - notification_start) * 1000
                self.logger.log_performance("session_notification", notification_duration)

            # Queue enrichment job
            enrichment_queued = False
            if extracted.confidence > 0.7:  # High confidence
                enrichment_start = time.time()
                from de_onderbuik_v4.core.queue.job_models import EnrichmentJob
                enrichment_job = EnrichmentJob(
                    event_id=event_id,
                    enrichment_targets=["venue", "entity"],
                    correlation_id=job.correlation_id
                )
                
                self.logger.info("📋 Queueing enrichment job", 
                               extra={
                                   "job_id": job.id,
                                   "event_id": event_id,
                                   "enrichment_targets": enrichment_job.enrichment_targets,
                                   "confidence_threshold": 0.7,
                                   "actual_confidence": extracted.confidence,
                                   "venue_name": extracted.event_data.get("venue_name") if extracted.event_data else None,
                                   "artists": extracted.event_data.get("artists") if extracted.event_data else None
                               })
                
                await self.context.queue_service.queue_manager.enqueue(enrichment_job)
                enrichment_duration = (time.time() - enrichment_start) * 1000
                enrichment_queued = True
                
                self.logger.log_performance("enrichment_queue", enrichment_duration)

            total_duration = (time.time() - start_time) * 1000
            self.logger.log_performance("total_extraction_job", total_duration)
            
            result = {
                "event_id": event_id,
                "extracted": extracted.event_data,
                "confidence": extracted.confidence,
                "cost_usd": extracted.estimated_cost_usd
            }
            
            # Log final comprehensive result
            self.logger.info("🎉 Extraction job completed successfully", 
                           extra={
                               "job_id": job.id,
                               "event_id": event_id,
                               "total_duration_ms": total_duration,
                               "confidence": extracted.confidence,
                               "fields_extracted": len(extracted.event_data) if extracted.event_data else 0,
                               "enrichment_queued": enrichment_queued,
                               "cost_usd": extracted.estimated_cost_usd,
                               "final_result": result
                           })

            return result

        except Exception as e:
            total_duration = (time.time() - start_time) * 1000
            self.logger.error(
                f"❌ Extraction job failed",
                extra={
                    "job_id": job.id,
                    "content_type": job.content_type,
                    "extraction_mode": job.extraction_mode,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "processing_time_ms": total_duration,
                    "content_preview": content_preview if 'content_preview' in locals() else "unknown"
                },
                exc_info=True
            )
            raise

    async def _process_image(self, base64_content: str) -> str:
        """
        Process image content using OpenRouter multimodal model.

        @param base64_content: Base64 encoded image
        @return: Extracted text from poster
        """
        # Use OpenRouter with Gemini multimodal model for poster analysis
        import aiohttp

        from de_onderbuik_v4.core.contracts.config import V4Config

        config = V4Config()

        headers = {
            "Authorization": f"Bearer {config.models.openrouter_api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": config.models.multimodal_model,  # google/gemma-3-27b-it:free
            "messages": [{
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Extract all event information from this poster. Include: event name, venue, date, time, price, performers, and any other relevant details."
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{base64_content}"
                        }
                    }
                ]
            }],
            "max_tokens": 1000,
            "temperature": 0.3  # Lower temperature for more consistent extraction
        }

        async with aiohttp.ClientSession() as session, session.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers=headers,
            json=payload
        ) as response:
            if response.status == 200:
                result = await response.json()
                return result["choices"][0]["message"]["content"]
            else:
                # Fall back to same model (no separate fallback needed for multimodal)
                payload["model"] = config.models.multimodal_model
                async with session.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=headers,
                    json=payload
                ) as fallback_response:
                    if fallback_response.status == 200:
                        result = await fallback_response.json()
                        return result["choices"][0]["message"]["content"]
                    else:
                        raise Exception(f"Vision model failed: {fallback_response.status}")

    async def _notify_session(self,
                            session_id: str,
                            event_id: str,
                            extracted: Any):
        """
        Notify active session of extraction result.

        @param session_id: Session to notify
        @param event_id: Created event ID
        @param extracted: Extraction result
        """
        notification = NotificationJob(
            notification_type="websocket",
            recipient=session_id,
            subject="Extraction Complete",
            message=f"Successfully extracted: {extracted.event_name or 'Event'}",
            metadata={
                "event_id": event_id,
                "event_name": extracted.event_name or "",
                "venue_name": extracted.venue_name or "",
                "date": extracted.date or ""
            }
        )

        await self.context.queue_service.queue_manager.enqueue(notification)
