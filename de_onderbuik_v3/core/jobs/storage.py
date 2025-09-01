"""Job storage backends.

@module: storage
@requires: asyncio, redis (optional)
"""

from abc import ABC, abstractmethod
from typing import Dict, Optional, List, Any
from datetime import datetime, timedelta
import json
import logging

from .manager import Job, JobStatus

logger = logging.getLogger(__name__)


class JobStorage(ABC):
    """Abstract base class for job storage.
    
    @type JobStorage: ABC
    """
    
    @abstractmethod
    async def save_job(self, job: Job) -> None:
        """Save job to storage.
        
        @param job: Job to save
        @type job: Job
        """
        pass
    
    @abstractmethod
    async def get_job(self, job_id: str) -> Optional[Job]:
        """Get job by ID.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Job if found
        @rtype: Optional[Job]
        """
        pass
    
    @abstractmethod
    async def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        job_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Job]:
        """List jobs with filtering.
        
        @param status: Filter by status
        @type status: Optional[JobStatus]
        @param job_type: Filter by type
        @type job_type: Optional[str]
        @param limit: Maximum results
        @type limit: int
        @return: List of jobs
        @rtype: List[Job]
        """
        pass
    
    @abstractmethod
    async def delete_job(self, job_id: str) -> bool:
        """Delete job from storage.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Whether job was deleted
        @rtype: bool
        """
        pass
    
    @abstractmethod
    async def cleanup_old_jobs(self, days: int = 7) -> int:
        """Clean up old jobs.
        
        @param days: Days to keep
        @type days: int
        @return: Number of jobs deleted
        @rtype: int
        """
        pass


class InMemoryJobStorage(JobStorage):
    """In-memory job storage for development.
    
    @type InMemoryJobStorage: JobStorage
    @ivar jobs: Dictionary of jobs
    
    @warning: This storage is not persistent and will lose data on restart
    """
    
    def __init__(self):
        """Initialize in-memory storage."""
        self.jobs: Dict[str, Job] = {}
        logger.info("InMemoryJobStorage initialized")
    
    async def save_job(self, job: Job) -> None:
        """Save job to memory.
        
        @param job: Job to save
        @type job: Job
        """
        self.jobs[job.id] = job
        logger.debug("Saved job %s to memory", job.id)
    
    async def get_job(self, job_id: str) -> Optional[Job]:
        """Get job from memory.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Job if found
        @rtype: Optional[Job]
        """
        return self.jobs.get(job_id)
    
    async def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        job_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Job]:
        """List jobs from memory.
        
        @param status: Filter by status
        @type status: Optional[JobStatus]
        @param job_type: Filter by type
        @type job_type: Optional[str]
        @param limit: Maximum results
        @type limit: int
        @return: List of jobs
        @rtype: List[Job]
        """
        jobs = list(self.jobs.values())
        
        # Apply filters
        if status:
            jobs = [j for j in jobs if j.status == status]
        
        if job_type:
            jobs = [j for j in jobs if j.type == job_type]
        
        # Sort by creation time (newest first)
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        
        # Apply limit
        return jobs[:limit]
    
    async def delete_job(self, job_id: str) -> bool:
        """Delete job from memory.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Whether job was deleted
        @rtype: bool
        """
        if job_id in self.jobs:
            del self.jobs[job_id]
            logger.debug("Deleted job %s from memory", job_id)
            return True
        return False
    
    async def cleanup_old_jobs(self, days: int = 7) -> int:
        """Clean up old jobs from memory.
        
        @param days: Days to keep
        @type days: int
        @return: Number of jobs deleted
        @rtype: int
        """
        cutoff = datetime.now() - timedelta(days=days)
        old_jobs = [
            job_id for job_id, job in self.jobs.items()
            if job.created_at < cutoff and job.status in [JobStatus.COMPLETE, JobStatus.ERROR]
        ]
        
        for job_id in old_jobs:
            del self.jobs[job_id]
        
        logger.info("Cleaned up %d old jobs from memory", len(old_jobs))
        return len(old_jobs)


class RedisJobStorage(JobStorage):
    """Redis-based job storage for production.
    
    @type RedisJobStorage: JobStorage
    @ivar redis: Redis client
    @ivar key_prefix: Redis key prefix
    @ivar ttl: Time-to-live for completed jobs
    """
    
    def __init__(self, redis_client, key_prefix: str = "job:", ttl: int = 86400):
        """Initialize Redis storage.
        
        @param redis_client: Redis client instance
        @type redis_client: Any
        @param key_prefix: Prefix for Redis keys
        @type key_prefix: str
        @param ttl: TTL for completed jobs in seconds
        @type ttl: int
        """
        self.redis = redis_client
        self.key_prefix = key_prefix
        self.ttl = ttl
        logger.info("RedisJobStorage initialized with prefix: %s", key_prefix)
    
    def _get_key(self, job_id: str) -> str:
        """Get Redis key for job.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Redis key
        @rtype: str
        """
        return f"{self.key_prefix}{job_id}"
    
    def _serialize_job(self, job: Job) -> str:
        """Serialize job to JSON.
        
        @param job: Job to serialize
        @type job: Job
        @return: JSON string
        @rtype: str
        """
        data = job.to_dict()
        return json.dumps(data, default=str)
    
    def _deserialize_job(self, data: str) -> Job:
        """Deserialize job from JSON.
        
        @param data: JSON string
        @type data: str
        @return: Job instance
        @rtype: Job
        """
        job_dict = json.loads(data)
        
        # Convert string dates back to datetime
        job_dict['created_at'] = datetime.fromisoformat(job_dict['created_at'])
        job_dict['updated_at'] = datetime.fromisoformat(job_dict['updated_at'])
        
        # Convert status string to enum
        job_dict['status'] = JobStatus(job_dict['status'])
        
        return Job(**job_dict)
    
    async def save_job(self, job: Job) -> None:
        """Save job to Redis.
        
        @param job: Job to save
        @type job: Job
        """
        key = self._get_key(job.id)
        data = self._serialize_job(job)
        
        # Set TTL for completed jobs
        if job.status in [JobStatus.COMPLETE, JobStatus.ERROR]:
            await self.redis.setex(key, self.ttl, data)
        else:
            await self.redis.set(key, data)
        
        # Add to job index
        await self.redis.sadd(f"{self.key_prefix}index", job.id)
        
        logger.debug("Saved job %s to Redis", job.id)
    
    async def get_job(self, job_id: str) -> Optional[Job]:
        """Get job from Redis.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Job if found
        @rtype: Optional[Job]
        """
        key = self._get_key(job_id)
        data = await self.redis.get(key)
        
        if data:
            return self._deserialize_job(data)
        
        return None
    
    async def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        job_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Job]:
        """List jobs from Redis.
        
        @param status: Filter by status
        @type status: Optional[JobStatus]
        @param job_type: Filter by type
        @type job_type: Optional[str]
        @param limit: Maximum results
        @type limit: int
        @return: List of jobs
        @rtype: List[Job]
        """
        # Get all job IDs from index
        job_ids = await self.redis.smembers(f"{self.key_prefix}index")
        
        jobs = []
        for job_id in job_ids:
            job = await self.get_job(job_id.decode() if isinstance(job_id, bytes) else job_id)
            if job:
                # Apply filters
                if status and job.status != status:
                    continue
                if job_type and job.type != job_type:
                    continue
                
                jobs.append(job)
        
        # Sort by creation time (newest first)
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        
        # Apply limit
        return jobs[:limit]
    
    async def delete_job(self, job_id: str) -> bool:
        """Delete job from Redis.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Whether job was deleted
        @rtype: bool
        """
        key = self._get_key(job_id)
        
        # Delete from storage
        deleted = await self.redis.delete(key)
        
        # Remove from index
        await self.redis.srem(f"{self.key_prefix}index", job_id)
        
        logger.debug("Deleted job %s from Redis", job_id)
        return bool(deleted)
    
    async def cleanup_old_jobs(self, days: int = 7) -> int:
        """Clean up old jobs from Redis.
        
        @param days: Days to keep
        @type days: int
        @return: Number of jobs deleted
        @rtype: int
        """
        cutoff = datetime.now() - timedelta(days=days)
        deleted_count = 0
        
        # Get all job IDs
        job_ids = await self.redis.smembers(f"{self.key_prefix}index")
        
        for job_id in job_ids:
            job = await self.get_job(job_id.decode() if isinstance(job_id, bytes) else job_id)
            if job and job.created_at < cutoff and job.status in [JobStatus.COMPLETE, JobStatus.ERROR]:
                if await self.delete_job(job.id):
                    deleted_count += 1
        
        logger.info("Cleaned up %d old jobs from Redis", deleted_count)
        return deleted_count
