"""Job queue manager for async operations.

@module: manager
@requires: asyncio, uuid
"""

import asyncio
import uuid
from enum import Enum
from typing import Dict, Any, Optional, Callable, List
from datetime import datetime
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class JobStatus(Enum):
    """Job status enumeration.
    
    @type JobStatus: Enum
    """
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETE = "complete"
    ERROR = "error"
    CANCELLED = "cancelled"


@dataclass
class Job:
    """Job data model.
    
    @type Job: dataclass
    @ivar id: Unique job identifier
    @ivar type: Job type/category
    @ivar status: Current job status
    @ivar progress: Progress percentage (0-100)
    @ivar result: Job result data
    @ivar error: Error message if failed
    @ivar created_at: Job creation timestamp
    @ivar updated_at: Last update timestamp
    @ivar metadata: Additional job metadata
    """
    id: str
    type: str
    status: JobStatus
    progress: int = 0
    result: Optional[Any] = None
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert job to dictionary.
        
        @return: Job as dictionary
        @rtype: Dict[str, Any]
        """
        return {
            "id": self.id,
            "type": self.type,
            "status": self.status.value,
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "metadata": self.metadata
        }


class JobManager:
    """Manages async job execution and tracking.
    
    @type JobManager: class
    @ivar storage: Job storage backend
    @ivar workers: Active worker tasks
    @ivar handlers: Job type handlers
    """
    
    def __init__(self, storage=None):
        """Initialize job manager.
        
        @param storage: Job storage backend
        @type storage: Optional[JobStorage]
        """
        from .storage import InMemoryJobStorage
        
        self.storage = storage or InMemoryJobStorage()
        self.workers: Dict[str, asyncio.Task] = {}
        self.handlers: Dict[str, Callable] = {}
        
        logger.info("JobManager initialized with %s", type(self.storage).__name__)
    
    def register_handler(self, job_type: str, handler: Callable):
        """Register handler for job type.
        
        @param job_type: Job type identifier
        @type job_type: str
        @param handler: Async handler function
        @type handler: Callable
        """
        self.handlers[job_type] = handler
        logger.info("Registered handler for job type: %s", job_type)
    
    async def create_job(
        self,
        job_type: str,
        data: Any = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Create and queue a new job.
        
        @param job_type: Type of job to create
        @type job_type: str
        @param data: Job input data
        @type data: Any
        @param metadata: Additional metadata
        @type metadata: Optional[Dict[str, Any]]
        @return: Job ID
        @rtype: str
        """
        job_id = str(uuid.uuid4())
        
        job = Job(
            id=job_id,
            type=job_type,
            status=JobStatus.PENDING,
            metadata=metadata or {}
        )
        
        # Store job data separately
        job.metadata['input_data'] = data
        
        # Save job to storage
        await self.storage.save_job(job)
        
        # Start processing in background
        task = asyncio.create_task(self._process_job(job_id))
        self.workers[job_id] = task
        
        logger.info(
            "Created job %s of type %s",
            job_id,
            job_type
        )
        
        return job_id
    
    async def _process_job(self, job_id: str):
        """Process a job asynchronously.
        
        @param job_id: Job ID to process
        @type job_id: str
        """
        try:
            # Get job from storage
            job = await self.storage.get_job(job_id)
            if not job:
                logger.error("Job %s not found", job_id)
                return
            
            # Update status to processing
            job.status = JobStatus.PROCESSING
            job.updated_at = datetime.now()
            await self.storage.save_job(job)
            
            # Get handler for job type
            handler = self.handlers.get(job.type)
            if not handler:
                raise ValueError(f"No handler for job type: {job.type}")
            
            # Execute handler with progress callback
            async def update_progress(progress: int):
                job.progress = progress
                job.updated_at = datetime.now()
                await self.storage.save_job(job)
            
            # Run the handler
            input_data = job.metadata.get('input_data')
            logger.info(f"🚀 Executing handler for job {job_id} (type: {job.type})")
            logger.debug(f"Input data available: {input_data is not None}")
            
            result = await handler(input_data, update_progress)
            
            # Update job with result
            job.status = JobStatus.COMPLETE
            job.progress = 100
            job.result = result
            job.updated_at = datetime.now()
            await self.storage.save_job(job)
            
            logger.info(f"✅ Job {job_id} completed successfully")
            logger.debug(f"Result keys: {list(result.keys()) if isinstance(result, dict) else 'Not a dict'}")
            
        except asyncio.CancelledError:
            # Job was cancelled
            job.status = JobStatus.CANCELLED
            job.updated_at = datetime.now()
            await self.storage.save_job(job)
            logger.info("Job %s cancelled", job_id)
            raise
            
        except Exception as e:
            # Job failed
            logger.error("Job %s failed: %s", job_id, str(e))
            job.status = JobStatus.ERROR
            job.error = str(e)
            job.updated_at = datetime.now()
            await self.storage.save_job(job)
            
        finally:
            # Clean up worker
            if job_id in self.workers:
                del self.workers[job_id]
    
    async def get_job(self, job_id: str) -> Optional[Job]:
        """Get job by ID.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Job if found
        @rtype: Optional[Job]
        """
        return await self.storage.get_job(job_id)
    
    async def cancel_job(self, job_id: str) -> bool:
        """Cancel a running job.
        
        @param job_id: Job ID to cancel
        @type job_id: str
        @return: Whether job was cancelled
        @rtype: bool
        """
        # Get worker task
        task = self.workers.get(job_id)
        if task and not task.done():
            task.cancel()
            logger.info("Cancelled job %s", job_id)
            return True
        
        return False
    
    async def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        job_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Job]:
        """List jobs with optional filtering.
        
        @param status: Filter by status
        @type status: Optional[JobStatus]
        @param job_type: Filter by type
        @type job_type: Optional[str]
        @param limit: Maximum results
        @type limit: int
        @return: List of jobs
        @rtype: List[Job]
        """
        return await self.storage.list_jobs(
            status=status,
            job_type=job_type,
            limit=limit
        )
    
    async def cleanup_old_jobs(self, days: int = 7):
        """Clean up old completed jobs.
        
        @param days: Days to keep jobs
        @type days: int
        """
        deleted = await self.storage.cleanup_old_jobs(days)
        logger.info("Cleaned up %d old jobs", deleted)
        return deleted
    
    def get_stats(self) -> Dict[str, Any]:
        """Get job manager statistics.
        
        @return: Statistics dictionary
        @rtype: Dict[str, Any]
        """
        return {
            "active_workers": len(self.workers),
            "registered_handlers": list(self.handlers.keys()),
            "storage_type": type(self.storage).__name__
        }
