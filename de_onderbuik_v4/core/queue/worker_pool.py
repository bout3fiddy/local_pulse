"""
Worker Pool - Background Job Processing with ChromaDB Queue

Purpose:
    Manages a pool of workers that process jobs from the ChromaDB queue.
    Each worker specializes in specific job types and processes them asynchronously.

Critical Components:
    - BaseWorker: Abstract base class for all workers
    - ExtractionWorker: Processes content extraction jobs
    - EnrichmentWorker: Enriches events with external data
    - WorkerPool: Manages multiple workers and their lifecycle

Navigation Guide:
    1. BaseWorker class: Core worker logic (lines 50-150)
    2. ExtractionWorker: Extraction job processing (lines 151-250)
    3. EnrichmentWorker: Enrichment job processing (lines 251-350)
    4. WorkerPool: Worker management (lines 351-450)

Design Decisions:
    - Workers are stateless for horizontal scaling
    - Each worker handles one job at a time (simplicity over complexity)
    - Graceful shutdown with job completion
    - Trade-off: Single job per worker vs complexity of concurrent jobs

Dependencies:
    - Used by: API ingestion endpoints, background processing
    - Depends on: ChromaDBQueueService, UnifiedExtractor, EnrichmentPipeline
    - External: ChromaDB for queue and storage

Example Usage:
    pool = WorkerPool()
    await pool.start(num_workers=3)
    # Workers now processing jobs in background
    await pool.stop()  # Graceful shutdown

Performance Notes:
    - Worker startup: ~100ms
    - Job processing: Varies by type (extraction: 500ms, enrichment: 2s)
    - Memory per worker: ~50MB
"""

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from datetime import datetime
from enum import Enum

import chromadb

from ..contracts.queue import Job, JobStatus, QueueService as QueueServiceInterface
from .queue_service import QueueService
from ..extraction.unified import UnifiedExtractor
from ..enrichment.resilient_enrichment import ResilientEnrichmentPipeline
from ..contracts.extraction import ExtractionMode
from ..observability.structured_logger import get_logger
# ChromaDBQueueService is now replaced by the layered architecture

logger = get_logger(__name__)


class JobType(Enum):
    """Types of jobs workers can process."""
    EXTRACTION = "extraction"
    ENRICHMENT = "enrichment"
    INGESTION = "ingestion"


class BaseWorker(ABC):
    """
    Abstract base class for all workers.
    
    Provides common functionality:
    - Job polling from queue
    - Error handling and retries
    - Health monitoring
    - Graceful shutdown
    """
    
    def __init__(
        self,
        worker_id: str,
        queue: QueueService,
        job_types: List[str],
        chromadb_client: chromadb.Client
    ):
        """
        Initialize base worker.
        
        @param worker_id: Unique worker identifier
        @param queue: Queue service for job management
        @param job_types: Types of jobs this worker can process
        @param chromadb_client: ChromaDB client for data storage
        """
        self.worker_id = worker_id
        self.queue = queue
        self.job_types = job_types
        self.chromadb = chromadb_client
        self.logger = logger
        self.running = False
        self.current_job: Optional[Job] = None
        
        # Performance tracking
        self.stats = {
            'jobs_processed': 0,
            'jobs_failed': 0,
            'total_processing_time': 0.0,
            'total_cost_usd': 0.0
        }
    
    @abstractmethod
    async def process_job(self, job: Job) -> Dict[str, Any]:
        """
        Process a single job.
        
        @param job: Job to process
        @return: Processing result
        """
        pass
    
    async def run(self) -> None:
        """
        Main worker loop - poll queue and process jobs.
        """
        self.running = True
        self.logger.info(
            f"Worker {self.worker_id} started",
            extra={"worker_id": self.worker_id, "job_types": self.job_types}
        )
        
        while self.running:
            try:
                # Poll for next job
                job = await self.queue.dequeue(self.worker_id, self.job_types)
                
                if job:
                    self.current_job = job
                    start_time = time.time()
                    
                    try:
                        # Process the job
                        result = await self.process_job(job)
                        
                        # Mark as complete
                        cost = result.get('cost_usd', 0.0)
                        await self.queue.complete(job.id, result, cost)
                        
                        # Update stats
                        processing_time = time.time() - start_time
                        self.stats['jobs_processed'] += 1
                        self.stats['total_processing_time'] += processing_time
                        self.stats['total_cost_usd'] += cost
                        
                        self.logger.info(
                            f"Job processed successfully: {job.id}",
                            extra={
                                "job_id": job.id,
                                "worker_id": self.worker_id,
                                "processing_time": processing_time,
                                "cost_usd": cost
                            }
                        )
                        
                    except Exception as e:
                        # Job processing failed
                        self.stats['jobs_failed'] += 1
                        error_msg = str(e)
                        
                        self.logger.error(
                            f"Job processing failed: {job.id}",
                            extra={
                                "job_id": job.id,
                                "worker_id": self.worker_id,
                                "error": error_msg
                            }
                        )
                        
                        await self.queue.fail(job.id, error_msg, retry=True)
                    
                    finally:
                        self.current_job = None
                else:
                    # No jobs available, wait before polling again
                    await asyncio.sleep(1)
                    
            except Exception as e:
                self.logger.error(
                    f"Worker error: {e}",
                    extra={"worker_id": self.worker_id, "error": str(e)}
                )
                await asyncio.sleep(5)  # Back off on errors
    
    async def stop(self) -> None:
        """Stop worker gracefully."""
        self.running = False
        
        # Wait for current job to complete
        if self.current_job:
            self.logger.info(
                f"Worker {self.worker_id} waiting for current job to complete",
                extra={"job_id": self.current_job.id}
            )
            
            # Wait max 30 seconds for job to complete
            for _ in range(30):
                if not self.current_job:
                    break
                await asyncio.sleep(1)
        
        self.logger.info(
            f"Worker {self.worker_id} stopped",
            extra={"stats": self.stats}
        )
    
    async def health_check(self) -> Dict[str, Any]:
        """Check worker health."""
        return {
            "worker_id": self.worker_id,
            "status": "healthy" if self.running else "stopped",
            "current_job": self.current_job.id if self.current_job else None,
            "stats": self.stats
        }


class ExtractionWorker(BaseWorker):
    """
    Worker specialized in content extraction.
    
    Processes extraction jobs using UnifiedExtractor and stores
    results in ChromaDB events collection.
    """
    
    def __init__(
        self,
        worker_id: str,
        queue: QueueService,
        chromadb_client: chromadb.Client
    ):
        """Initialize extraction worker."""
        super().__init__(
            worker_id,
            queue,
            [JobType.EXTRACTION.value],
            chromadb_client
        )
        
        self.extractor = UnifiedExtractor()
        
        # Get or create events collection with ChromaDB's default embeddings
        self.events_collection = chromadb_client.get_or_create_collection(
            name="events",
            metadata={"description": "Event data with embeddings"}
            # No embedding_function specified - uses ChromaDB's free default!
        )
    
    async def process_job(self, job: Job) -> Dict[str, Any]:
        """
        Process extraction job.
        
        @param job: Extraction job with content to process
        @return: Extraction results
        """
        content = job.payload.get('content', '')
        mode = job.payload.get('mode', ExtractionMode.TEXT_SEMANTIC)
        source = job.payload.get('source', 'unknown')
        
        # Extract event information
        result = await self.extractor.extract(
            content=content,
            mode=mode,
            correlation_id=job.correlation_id
        )
        
        if result.event_data:
            # Generate unique event ID
            event_id = f"evt_{job.id[:8]}_{int(time.time())}"
            
            # Create searchable narrative
            narrative = result.narrative or self._create_narrative(result.event_data)
            
            # Store in ChromaDB (ChromaDB will generate embeddings automatically!)
            self.events_collection.add(
                ids=[event_id],
                documents=[narrative],  # ChromaDB embeds this for free!
                metadatas={
                    "event_name": result.event_data.get('event_name', ''),
                    "venue": result.event_data.get('venue_name', ''),
                    "date": result.event_data.get('date', ''),
                    "time": result.event_data.get('time', ''),
                    "price": str(result.event_data.get('price', '')),
                    "artists": json.dumps(result.event_data.get('artists', [])),
                    "source": source,
                    "confidence": result.confidence,
                    "extracted_at": datetime.now().isoformat(),
                    "correlation_id": job.correlation_id
                }
            )
            
            self.logger.info(
                f"Event stored in ChromaDB: {event_id}",
                extra={"event_id": event_id, "confidence": result.confidence}
            )
        
        return {
            "event_id": event_id if result.event_data else None,
            "extracted_data": result.event_data,
            "confidence": result.confidence,
            "cost_usd": result.estimated_cost_usd
        }
    
    def _create_narrative(self, event_data: Dict) -> str:
        """Create searchable narrative from event data."""
        parts = []
        
        if event_data.get('event_name'):
            parts.append(event_data['event_name'])
        
        if event_data.get('venue_name'):
            parts.append(f"at {event_data['venue_name']}")
        
        if event_data.get('date'):
            parts.append(f"on {event_data['date']}")
        
        if event_data.get('time'):
            parts.append(f"at {event_data['time']}")
        
        if event_data.get('artists'):
            artists_str = ", ".join(event_data['artists'])
            parts.append(f"featuring {artists_str}")
        
        if event_data.get('price'):
            parts.append(f"Tickets: {event_data['price']}")
        
        return " ".join(parts)


class EnrichmentWorker(BaseWorker):
    """
    Worker specialized in event enrichment.
    
    Enriches events with external data from Google Knowledge Graph,
    Google Places, and Tavily research.
    """
    
    def __init__(
        self,
        worker_id: str,
        queue: QueueService,
        chromadb_client: chromadb.Client
    ):
        """Initialize enrichment worker."""
        super().__init__(
            worker_id,
            queue,
            [JobType.ENRICHMENT.value],
            chromadb_client
        )
        
        self.enricher = ResilientEnrichmentPipeline()
        self.events_collection = chromadb_client.get_or_create_collection(
            name="events"
        )
    
    async def process_job(self, job: Job) -> Dict[str, Any]:
        """
        Process enrichment job.
        
        @param job: Enrichment job with event ID to enrich
        @return: Enrichment results
        """
        event_id = job.payload.get('event_id')
        enrichment_level = job.payload.get('level', 'basic')
        
        # Get event from ChromaDB
        event = self.events_collection.get(
            ids=[event_id],
            include=["metadatas", "documents"]
        )
        
        if not event['ids']:
            raise ValueError(f"Event not found: {event_id}")
        
        metadata = event['metadatas'][0]
        
        # Enrich based on level
        enrichment_data = {}
        total_cost = 0.0
        
        if enrichment_level in ['basic', 'full']:
            # Google Knowledge Graph (free tier)
            if metadata.get('venue'):
                venue_info = await self.enricher.enrich_venue(
                    metadata['venue'],
                    correlation_id=job.correlation_id
                )
                if venue_info:
                    enrichment_data['venue_details'] = venue_info
        
        if enrichment_level == 'full':
            # Google Places ($0.017) and Tavily ($0.008)
            # Only for full enrichment
            place_details = await self.enricher.get_place_details(
                metadata['venue'],
                correlation_id=job.correlation_id
            )
            if place_details:
                enrichment_data['place_details'] = place_details
                total_cost += 0.017
            
            research = await self.enricher.research_event(
                metadata.get('event_name', ''),
                metadata.get('artists', []),
                correlation_id=job.correlation_id
            )
            if research:
                enrichment_data['research'] = research
                total_cost += 0.008
        
        # Update event with enrichment
        if enrichment_data:
            updated_metadata = {**metadata, **enrichment_data}
            self.events_collection.update(
                ids=[event_id],
                metadatas=updated_metadata
            )
            
            self.logger.info(
                f"Event enriched: {event_id}",
                extra={
                    "event_id": event_id,
                    "enrichment_level": enrichment_level,
                    "cost_usd": total_cost
                }
            )
        
        return {
            "event_id": event_id,
            "enrichment_data": enrichment_data,
            "cost_usd": total_cost
        }


class WorkerPool:
    """
    Manages a pool of workers.
    
    Coordinates worker lifecycle, monitoring, and scaling.
    """
    
    def __init__(self, chromadb_persist_dir: str = "./chromadb_data"):
        """Initialize worker pool."""
        self.logger = logger
        self.workers: List[BaseWorker] = []
        self.tasks: List[asyncio.Task] = []
        
        # Initialize shared resources
        self.chromadb = chromadb.PersistentClient(path=chromadb_persist_dir)
        self.queue = QueueService(chromadb_client=self.chromadb)
    
    async def start(
        self,
        num_extraction_workers: int = 2,
        num_enrichment_workers: int = 1
    ) -> None:
        """
        Start worker pool.
        
        @param num_extraction_workers: Number of extraction workers
        @param num_enrichment_workers: Number of enrichment workers
        """
        self.logger.info(
            "Starting worker pool",
            extra={
                "extraction_workers": num_extraction_workers,
                "enrichment_workers": num_enrichment_workers
            }
        )
        
        # Create extraction workers
        for i in range(num_extraction_workers):
            worker = ExtractionWorker(
                worker_id=f"extraction_{i}",
                queue=self.queue,
                chromadb_client=self.chromadb
            )
            self.workers.append(worker)
            task = asyncio.create_task(worker.run())
            self.tasks.append(task)
        
        # Create enrichment workers
        for i in range(num_enrichment_workers):
            worker = EnrichmentWorker(
                worker_id=f"enrichment_{i}",
                queue=self.queue,
                chromadb_client=self.chromadb
            )
            self.workers.append(worker)
            task = asyncio.create_task(worker.run())
            self.tasks.append(task)
        
        self.logger.info(f"Worker pool started with {len(self.workers)} workers")
    
    async def stop(self) -> None:
        """Stop worker pool gracefully."""
        self.logger.info("Stopping worker pool")
        
        # Stop all workers
        for worker in self.workers:
            await worker.stop()
        
        # Cancel tasks
        for task in self.tasks:
            task.cancel()
        
        # Wait for tasks to complete
        await asyncio.gather(*self.tasks, return_exceptions=True)
        
        self.logger.info("Worker pool stopped")
    
    async def get_health(self) -> Dict[str, Any]:
        """Get health status of all workers."""
        health_checks = []
        for worker in self.workers:
            health = await worker.health_check()
            health_checks.append(health)
        
        queue_stats = await self.queue.get_queue_stats()
        
        return {
            "workers": health_checks,
            "queue": queue_stats,
            "total_workers": len(self.workers)
        }


# Import json for narrative creation
import json
