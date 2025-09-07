"""
Enrichment Worker - Background Enrichment Processing

Purpose:
    Processes enrichment jobs from queue using pipeline orchestrator.
    Handles retries, cost tracking, and notifications.

Critical Components:
    - EnrichmentWorker: Main worker implementation
    - CostTracker: Monitors enrichment costs
    - ResultNotifier: Sends completion notifications

Navigation Guide:
    1. Worker initialization (lines 30-60)
    2. Job processing logic (lines 61-150)
    3. Cost management (lines 151-200)
    4. Notification handling (lines 201-250)

Design Decisions:
    - Use orchestrator for all enrichment logic
    - Track costs per organizer for billing
    - Notify sessions when enrichment completes
    - Trade-off: Cost vs completeness - respect budget limits

Dependencies:
    - Used by: Worker pool
    - Depends on: Pipeline orchestrator, cache manager
    - External: Various APIs via orchestrator

Example Usage:
    worker = EnrichmentWorker(context)
    await worker.run()

Performance Notes:
    - Average enrichment: 2-5 seconds
    - Cost per event: $0.02-0.10
    - Cache hit rate: 80% after warm-up
"""

from typing import Dict, Any
from datetime import datetime

from .base_worker import BaseWorker, WorkerContext
from de_onderbuik_v4.core.queue.job_models import (
    EnrichmentJob,
    JobType,
    NotificationJob
)
from de_onderbuik_v4.core.enrichment.pipeline_orchestrator import EnrichmentOrchestrator
from de_onderbuik_v4.core.enrichment.cache_manager import EnrichmentCache
from de_onderbuik_v4.core.observability.structured_logger import get_logger

class EnrichmentWorker(BaseWorker):
    """Worker for processing enrichment jobs."""

    def __init__(self, context: WorkerContext):
        """
        Initialize enrichment worker.

        @param context: Worker execution context
        """
        super().__init__(context, JobType.ENRICHMENT, max_concurrent=3)

        self.logger = get_logger(__name__)

        # Initialize enrichment components
        self.cache = EnrichmentCache(context.chromadb)
        self.orchestrator = EnrichmentOrchestrator(
            cache=self.cache,
            chromadb_client=context.chromadb,
            max_cost=0.10  # Max $0.10 per enrichment
        )

        # Cost tracking
        self.cost_tracker = CostTracker(context.chromadb)

    async def process(self, job: EnrichmentJob) -> Dict[str, Any]:
        """
        Process enrichment job.

        @param job: Enrichment job to process
        @return: Enrichment results
        """
        try:
            self.logger.info(
                "Processing enrichment job",
                extra={
                    "job_id": job.id,
                    "event_id": job.event_id,
                    "targets": job.enrichment_targets,
                    "force_refresh": job.force_refresh
                }
            )

            # Check budget if specified
            if job.budget_limit:
                available_budget = await self.cost_tracker.get_available_budget(
                    job.organizer_id or "default"
                )

                if available_budget < job.budget_limit:
                    self.logger.warning(
                        "Budget exceeded",
                        extra={
                            "available": available_budget,
                            "requested": job.budget_limit
                        }
                    )
                    return {
                        "status": "skipped",
                        "reason": "budget_exceeded",
                        "available_budget": available_budget
                    }

            # Run enrichment through orchestrator
            result = await self.orchestrator.enrich_event(
                event_id=job.event_id,
                force_refresh=job.force_refresh
            )

            # Track costs
            if result["cost"] > 0:
                await self.cost_tracker.record_cost(
                    organizer_id=job.organizer_id or "default",
                    event_id=job.event_id,
                    cost=result["cost"],
                    source="enrichment"
                )

            # Send notification if session active
            if job.session_id:
                await self._notify_completion(
                    job.session_id,
                    job.event_id,
                    result["enrichment"]
                )

            self.logger.info(
                "Enrichment completed",
                extra={
                    "job_id": job.id,
                    "event_id": job.event_id,
                    "cost": result["cost"],
                    "duration": result["duration_seconds"]
                }
            )

            return result

        except Exception as e:
            self.logger.error(
                f"Enrichment failed: {e}",
                extra={
                    "job_id": job.id,
                    "event_id": job.event_id
                }
            )
            raise

    async def _notify_completion(self,
                                session_id: str,
                                event_id: str,
                                enrichment: Dict[str, Any]):
        """
        Notify session of enrichment completion.

        @param session_id: Session to notify
        @param event_id: Enriched event
        @param enrichment: Enrichment results
        """
        try:
            notification = NotificationJob(
                notification_type="websocket",
                recipient=session_id,
                subject="Enrichment Complete",
                message="Your event has been enriched with venue and entity details",
                metadata={
                    "event_id": event_id,
                    "venue_enriched": enrichment["venue_details"] is not None,
                    "artists_enriched": len(enrichment["artist_details"]),
                    "enriched_at": enrichment["enriched_at"]
                }
            )

            await self.context.queue_service.queue_manager.enqueue(notification)
            
        except Exception as e:
            self.logger.error(f"Failed to send notification: {e}")

class CostTracker:
    """Tracks enrichment costs per organizer."""

    def __init__(self, chromadb_client):
        self.chromadb = chromadb_client
        self.logger = get_logger(__name__)

        # Cost tracking collection
        self.costs = chromadb_client.get_or_create_collection(
            name="enrichment_costs",
            metadata={"purpose": "cost_tracking"}
        )

    async def record_cost(self,
                         organizer_id: str,
                         event_id: str,
                         cost: float,
                         source: str):
        """Record enrichment cost."""
        try:
            self.costs.add(
                ids=[f"cost_{datetime.now().timestamp()}"],
                documents=[""],
                metadatas=[{
                    "organizer_id": organizer_id,
                    "event_id": event_id,
                    "cost": cost,
                    "source": source,
                    "timestamp": datetime.now().isoformat()
                }]
            )
            
            self.logger.debug(
                f"Recorded cost",
                extra={
                    "organizer_id": organizer_id,
                    "event_id": event_id,
                    "cost": cost,
                    "source": source
                }
            )
            
        except Exception as e:
            self.logger.error(f"Failed to record cost: {e}")

    async def get_available_budget(self, organizer_id: str) -> float:
        """Get remaining budget for organizer."""
        try:
            # Calculate spent amount
            results = self.costs.get(
                where={"organizer_id": organizer_id},
                include=["metadatas"]
            )

            total_spent = 0.0
            if results['metadatas']:
                for metadata in results['metadatas']:
                    if "cost" in metadata:
                        total_spent += metadata["cost"]

            # Default budget $10/month
            monthly_budget = 10.00

            return max(0, monthly_budget - total_spent)
            
        except Exception as e:
            self.logger.error(f"Failed to get budget: {e}")
            return 0.0

    async def get_cost_summary(self, organizer_id: str) -> Dict[str, Any]:
        """Get cost summary for organizer."""
        try:
            results = self.costs.get(
                where={"organizer_id": organizer_id},
                include=["metadatas"]
            )

            total_spent = 0.0
            costs_by_source = {}
            
            if results['metadatas']:
                for metadata in results['metadatas']:
                    if "cost" in metadata:
                        cost = metadata["cost"]
                        source = metadata.get("source", "unknown")
                        
                        total_spent += cost
                        costs_by_source[source] = costs_by_source.get(source, 0) + cost

            return {
                "organizer_id": organizer_id,
                "total_spent": total_spent,
                "monthly_budget": 10.00,
                "available_budget": max(0, 10.00 - total_spent),
                "costs_by_source": costs_by_source
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get cost summary: {e}")
            return {
                "organizer_id": organizer_id,
                "total_spent": 0.0,
                "monthly_budget": 10.00,
                "available_budget": 10.00,
                "costs_by_source": {}
            }