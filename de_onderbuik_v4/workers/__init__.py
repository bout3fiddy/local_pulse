"""
Workers Package - Background Job Processing

Purpose:
    Contains all worker implementations for asynchronous job processing.
    Workers handle extraction, enrichment, and notification tasks.

Available Workers:
    - BaseWorker: Abstract base class with common functionality
    - ExtractionWorker: Processes poster/text extraction jobs
    - EnrichmentWorker: Enriches events with external data
    - NotificationWorker: Sends notifications via various channels

Usage:
    from workers.base_worker import BaseWorker, WorkerContext
    from workers.extraction_worker import ExtractionWorker
    from workers.enrichment_worker import EnrichmentWorker
    from workers.notification_worker import NotificationWorker

Dependencies:
    - core.queue: Job models and queue service
    - core.extraction: UnifiedExtractor for content extraction
    - core.enrichment: ResilientEnrichmentPipeline for data enrichment
    - core.observability: Logging and metrics
"""

from .base_worker import BaseWorker, WorkerContext
from .enrichment_worker import EnrichmentWorker
from .extraction_worker import ExtractionWorker
from .notification_worker import NotificationWorker

__all__ = [
    'BaseWorker',
    'WorkerContext',
    'ExtractionWorker',
    'EnrichmentWorker',
    'NotificationWorker'
]
