"""
Organizer Tool - Event Ingestion and Management

Purpose:
    Wraps ingestion pipeline for event organizers to submit and manage events.
    Provides LangGraph-compatible interface for content processing and ingestion.

Critical Components:
    - OrganizerTool: Main tool wrapping ingestion pipeline
    - Content processing: Text and image extraction
    - Queue integration: Async enrichment scheduling
    - Preview functionality: Content validation before ingestion

Navigation Guide:
    1. Start with run() for ingestion operations
    2. See _ingest_content() for content processing
    3. Check _preview_content() for validation
    4. Review _queue_enrichment() for background processing

Design Decisions:
    - Wrap existing ingestion without modification
    - Support multiple content types (text/image)
    - Queue enrichment for async processing
    - Preview mode for validation

Dependencies:
    - Used by: ToolExecutor
    - Depends on: SemanticIngestionPipeline, UnifiedExtractor, QueueService
    - External: OpenRouter (via extractor)

Example Usage:
    tool = OrganizerTool(ingestion, extractor, queue)
    result = await tool.run(
        action="ingest",
        content="Concert at Concertgebouw tonight",
        content_type="text"
    )

Performance Notes:
    - Text extraction: 200-500ms
    - Image extraction: 1-3 seconds
    - Database insertion: <100ms
    - Queue submission: <50ms
"""

from typing import Dict, Any, Optional
from datetime import datetime

from ...observability.structured_logger import get_logger


class OrganizerTool:
    """Event organizer tool for ingestion."""

    name = "organizer_tool"
    description = "Submit and manage event information"

    metadata = {
        "cost_per_call": 0.001,  # Extraction cost
        "avg_latency_ms": 1000,
        "requires_auth": True,
        "cacheable": False
    }

    def __init__(self, ingestion_pipeline=None, unified_extractor=None, queue_service=None):
        """
        Initialize organizer tool.
        
        @param ingestion_pipeline: Semantic ingestion pipeline
        @type ingestion_pipeline: Optional[SemanticIngestionPipeline]
        @param unified_extractor: Content extraction service
        @type unified_extractor: Optional[UnifiedExtractor]
        @param queue_service: Background job queue
        @type queue_service: Optional[QueueService]
        """
        self.ingestion = ingestion_pipeline
        self.extractor = unified_extractor
        self.queue = queue_service
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")

    async def run(self, action: str, content: str = None,
                  content_type: str = "text", organizer_id: str = None,
                  **kwargs) -> Dict:
        """
        Execute organizer operations.

        @param action: Action to perform (ingest/preview/status)
        @type action: str
        @param content: Content to process (text or image base64)
        @type content: Optional[str]
        @param content_type: Type of content (text/image)
        @type content_type: str
        @param organizer_id: ID of the organizer
        @type organizer_id: Optional[str]
        @return: Operation result
        @rtype: Dict
        """
        try:
            if action == "ingest":
                return await self._ingest_content(content, content_type, organizer_id)
            elif action == "preview":
                return await self._preview_content(content, content_type)
            elif action == "status":
                return await self._get_ingestion_status(kwargs.get("job_id"))
            else:
                return {
                    "success": False,
                    "error": f"Unknown action: {action}",
                    "metadata": {"tool": self.name}
                }

        except Exception as e:
            self.logger.error(
                f"Organizer operation failed",
                extra={"action": action, "error": str(e)},
                exc_info=True
            )
            return {
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__,
                "metadata": {"tool": self.name}
            }

    async def _ingest_content(self, content: str, content_type: str, 
                             organizer_id: str) -> Dict:
        """Ingest content and schedule enrichment."""
        if not content:
            return {
                "success": False,
                "error": "Content is required for ingestion",
                "metadata": {"tool": self.name}
            }

        try:
            # Extract structured data
            extracted = await self._extract_content(content, content_type)
            if not extracted:
                return {
                    "success": False,
                    "error": "Content extraction failed",
                    "metadata": {"tool": self.name}
                }

            # Ingest into database
            event = await self._store_event(extracted, organizer_id)
            if not event:
                return {
                    "success": False,
                    "error": "Event storage failed",
                    "metadata": {"tool": self.name}
                }

            # Queue for enrichment
            enrichment_job = await self._queue_enrichment(event)

            return {
                "success": True,
                "event_id": getattr(event, 'id', str(event)),
                "enrichment_job_id": getattr(enrichment_job, 'id', str(enrichment_job)) if enrichment_job else None,
                "extracted_data": self._format_extracted_data(extracted),
                "metadata": {
                    "tool": self.name,
                    "content_type": content_type,
                    "organizer_id": organizer_id,
                    "timestamp": datetime.now().isoformat()
                }
            }

        except Exception as e:
            self.logger.error(f"Content ingestion failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "metadata": {"tool": self.name}
            }

    async def _preview_content(self, content: str, content_type: str) -> Dict:
        """Preview content extraction without ingesting."""
        if not content:
            return {
                "success": False,
                "error": "Content is required for preview",
                "metadata": {"tool": self.name}
            }

        try:
            # Just extract without ingesting
            extracted = await self._extract_content(content, content_type)
            if not extracted:
                return {
                    "success": False,
                    "error": "Content extraction failed",
                    "metadata": {"tool": self.name}
                }

            return {
                "success": True,
                "preview": self._format_extracted_data(extracted),
                "metadata": {
                    "tool": self.name,
                    "content_type": content_type,
                    "timestamp": datetime.now().isoformat()
                }
            }

        except Exception as e:
            self.logger.error(f"Content preview failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "metadata": {"tool": self.name}
            }

    async def _get_ingestion_status(self, job_id: str) -> Dict:
        """Get status of ingestion job."""
        if not job_id:
            return {
                "success": False,
                "error": "job_id is required for status check",
                "metadata": {"tool": self.name}
            }

        try:
            if self.queue and hasattr(self.queue, 'get_job_status'):
                status = await self.queue.get_job_status(job_id)
                return {
                    "success": True,
                    "job_id": job_id,
                    "status": status.value if status else "NOT_FOUND",
                    "metadata": {"tool": self.name}
                }
            else:
                return {
                    "success": False,
                    "error": "Queue service not available",
                    "metadata": {"tool": self.name}
                }

        except Exception as e:
            self.logger.error(f"Status check failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "metadata": {"tool": self.name}
            }

    async def _extract_content(self, content: str, content_type: str):
        """Extract structured data from content."""
        if not self.extractor:
            self.logger.warning("No extractor configured")
            return None

        try:
            if content_type == "text":
                if hasattr(self.extractor, 'extract_from_text'):
                    return await self.extractor.extract_from_text(content)
                else:
                    return await self.extractor.extract_query(content)
            elif content_type == "image":
                if hasattr(self.extractor, 'extract_from_image'):
                    return await self.extractor.extract_from_image(content)
                else:
                    self.logger.warning("Image extraction not supported by extractor")
                    return None
            else:
                self.logger.warning(f"Unsupported content type: {content_type}")
                return None

        except Exception as e:
            self.logger.error(f"Content extraction failed: {e}", exc_info=True)
            return None

    async def _store_event(self, extracted_data, organizer_id: str):
        """Store event in database."""
        if not self.ingestion:
            self.logger.warning("No ingestion pipeline configured")
            return None

        try:
            if hasattr(self.ingestion, 'ingest_event'):
                return await self.ingestion.ingest_event(extracted_data, organizer_id)
            else:
                self.logger.warning("Ingestion pipeline has no ingest_event method")
                return None

        except Exception as e:
            self.logger.error(f"Event storage failed: {e}", exc_info=True)
            return None

    async def _queue_enrichment(self, event):
        """Queue event for background enrichment."""
        if not self.queue or not event:
            return None

        try:
            event_id = getattr(event, 'id', str(event))
            event_data = getattr(event, 'model_dump', lambda: {})()
            
            if hasattr(self.queue, 'submit_enrichment'):
                return await self.queue.submit_enrichment(
                    entity_id=event_id,
                    entity_type="event",
                    entity_data=event_data
                )
            elif hasattr(self.queue, 'submit_job'):
                # Generic job submission
                from ...queue.job_models import JobType
                return await self.queue.submit_job(
                    job_type=JobType.ENRICHMENT,
                    payload={
                        "entity_id": event_id,
                        "entity_type": "event",
                        "entity_data": event_data
                    }
                )
            else:
                self.logger.warning("Queue service has no enrichment submission method")
                return None

        except Exception as e:
            self.logger.warning(f"Enrichment queueing failed: {e}")
            return None

    def _format_extracted_data(self, extracted_data) -> Dict:
        """Format extracted data for response."""
        if hasattr(extracted_data, 'model_dump'):
            return extracted_data.model_dump()
        elif hasattr(extracted_data, '__dict__'):
            return extracted_data.__dict__
        else:
            return {"data": str(extracted_data)}

    def is_healthy(self) -> bool:
        """Check if the tool is healthy and ready to use."""
        # Basic health check
        return self.extractor is not None
