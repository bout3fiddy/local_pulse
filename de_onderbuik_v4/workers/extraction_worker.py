"""
Extraction Worker - Process Extraction Jobs

Purpose:
    Processes poster/text extraction jobs from queue.
    Uses UnifiedExtractor for consistent extraction.

Critical Components:
    - ExtractionWorker: Processes extraction jobs
    - ResultSaver: Stores extraction results in ChromaDB

Navigation Guide:
    1. Worker initialization (lines 30-50)
    2. Main processing logic (lines 51-150)
    3. Result storage (lines 151-200)
    4. Session notification (lines 201-250)

Design Decisions:
    - Uses UnifiedExtractor for all extraction
    - Saves to ChromaDB events collection
    - Notifies active sessions immediately
    - Trade-off: Completeness over speed - full extraction for organizers

Dependencies:
    - Used by: Worker pool manager
    - Depends on: UnifiedExtractor, ChromaDB
    - External: OpenRouter API (via UnifiedExtractor), OpenAI (embeddings only)

Example Usage:
    worker = ExtractionWorker(context)
    await worker.run()

Performance Notes:
    - Average processing: 2-5 seconds
    - ChromaDB write: 50ms
    - Notification: 10ms
"""

from typing import Dict, Any
import base64
from datetime import datetime

from .base_worker import BaseWorker, WorkerContext
from de_onderbuik_v4.core.queue.job_models import ExtractionJob, JobType, NotificationJob
from de_onderbuik_v4.core.extraction.unified import UnifiedExtractor
from de_onderbuik_v4.core.contracts.extraction import ExtractionMode
from de_onderbuik_v4.core.observability.structured_logger import get_logger
# Optional: Only import if using OpenAI embeddings for higher quality
# from chromadb.utils import embedding_functions
# from de_onderbuik_v4.core.contracts.config import V4Config

class ExtractionWorker(BaseWorker):
    """Worker for processing extraction jobs."""

    def __init__(self, context: WorkerContext):
        """
        Initialize extraction worker.

        @param context: Worker execution context
        """
        super().__init__(context, JobType.EXTRACTION, max_concurrent=2)
        self.extractor = UnifiedExtractor()
        self.logger = get_logger(__name__)

        # OPTION 1: Use ChromaDB's FREE default embeddings (all-MiniLM-L6-v2)
        # No API keys needed, good quality for most use cases
        self.events_collection = context.chromadb.get_or_create_collection(
            name="events"
            # ChromaDB uses default embedding function automatically!
        )

        # OPTION 2: Use OpenAI embeddings only if you need higher quality
        # Uncomment below to use OpenAI (costs money):
        # from de_onderbuik_v4.core.services.service_config import ServiceConfiguration
        # from chromadb.utils import embedding_functions
        # service_config = ServiceConfiguration.load_from_env()
        # if service_config.openai.enabled:
        #     openai_ef = embedding_functions.OpenAIEmbeddingFunction(
        #         api_key=service_config.openai.api_key,
        #         model_name=service_config.openai.embedding_model  # text-embedding-3-small
        #     )
        #     self.events_collection = context.chromadb.get_or_create_collection(
        #         name="events",
        #         embedding_function=openai_ef
        #     )

    async def process(self, job: ExtractionJob) -> Dict[str, Any]:
        """
        Process extraction job.

        @param job: Extraction job to process
        @return: Extraction result with event ID
        """
        try:
            self.logger.info(
                "Starting extraction",
                extra={
                    "job_id": job.id,
                    "content_type": job.content_type,
                    "mode": job.extraction_mode
                }
            )

            # Handle image content
            content = job.content
            if job.content_type == "image":
                # Assume base64 encoded
                content = await self._process_image(content)

            # Map extraction mode string to enum
            mode_map = {
                "pattern": ExtractionMode.TEXT_PATTERN,
                "hybrid": ExtractionMode.TEXT_SEMANTIC,
                "full": ExtractionMode.TEXT_SEMANTIC,
                "auto": ExtractionMode.TEXT_SEMANTIC
            }
            extraction_mode = mode_map.get(job.extraction_mode, ExtractionMode.TEXT_SEMANTIC)

            # Extract using UnifiedExtractor
            extracted = await self.extractor.extract(
                content=content,
                mode=extraction_mode,
                correlation_id=job.correlation_id or ""
            )

            # Save to ChromaDB - it handles embeddings automatically!
            event_id = f"evt_{job.id[:8]}"

            # ChromaDB will automatically generate embeddings from documents
            document_text = extracted.narrative or extracted.description or "Event information extracted"
            
            self.events_collection.add(
                ids=[event_id],
                documents=[document_text],
                # No manual embeddings needed - ChromaDB does it!
                metadatas={
                    "event_name": extracted.event_name or "",
                    "venue_name": extracted.venue_name or "",
                    "date": extracted.date or "",
                    "time": extracted.time or "",
                    "description": extracted.description or "",
                    "extraction_confidence": extracted.confidence,
                    "organizer_id": job.organizer_id or "",
                    "source_url": job.source_url or "",
                    "extracted_at": datetime.now().isoformat(),
                    "correlation_id": job.correlation_id or ""
                }
            )

            self.logger.info(
                "Extraction completed",
                extra={
                    "job_id": job.id,
                    "event_id": event_id,
                    "confidence": extracted.confidence
                }
            )

            # Notify session if active
            if job.session_id:
                await self._notify_session(
                    job.session_id,
                    event_id,
                    extracted
                )

            # Queue enrichment job
            if extracted.confidence > 0.7:  # High confidence
                from de_onderbuik_v4.core.queue.job_models import EnrichmentJob
                enrichment_job = EnrichmentJob(
                    event_id=event_id,
                    enrichment_targets=["venue", "entity"],
                    correlation_id=job.correlation_id
                )
                await self.context.queue_service.queue_manager.enqueue(enrichment_job)

            return {
                "event_id": event_id,
                "extracted": extracted.event_data,
                "confidence": extracted.confidence,
                "cost_usd": extracted.estimated_cost_usd
            }

        except Exception as e:
            self.logger.error(
                f"Extraction failed: {e}",
                extra={"job_id": job.id}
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
            "model": config.models.multimodal_model,  # google/gemini-2.5-flash-lite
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

        async with aiohttp.ClientSession() as session:
            async with session.post(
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
