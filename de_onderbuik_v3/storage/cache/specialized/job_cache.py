"""
Job and cost tracking cache aligned with Firestore schema for De Onderbuik v3.

This module provides specialized caching for enrichment jobs and cost logs
following the Firestore schema definitions.

Key Features:
- Enrichment job status caching
- Cost log aggregation
- Job queue management
- Schema-compliant data structures

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum

import structlog

from ..tier_manager import CacheTierManager
from ..key_generator import get_key_generator

logger = structlog.get_logger(__name__)


class JobStatus(Enum):
    """Job status enumeration matching Firestore schema."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class EnrichmentJob:
    """
    Enrichment job data as per Firestore 'enrichment_jobs' collection.
    """
    job_id: str
    context_id: str
    status: JobStatus
    created_at: datetime
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    retry_count: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to Firestore-compatible dictionary."""
        result = {
            "job_id": self.job_id,
            "context_id": self.context_id,
            "status": self.status.value if isinstance(self.status, JobStatus) else self.status,
            "created_at": self.created_at,
            "retry_count": self.retry_count
        }
        
        if self.completed_at:
            result["completed_at"] = self.completed_at
        if self.error:
            result["error"] = self.error
            
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EnrichmentJob':
        """Create from Firestore document."""
        status = data.get("status", "pending")
        if isinstance(status, str):
            status = JobStatus(status)
            
        return cls(
            job_id=data["job_id"],
            context_id=data["context_id"],
            status=status,
            created_at=data.get("created_at", datetime.now()),
            completed_at=data.get("completed_at"),
            error=data.get("error"),
            retry_count=data.get("retry_count", 0)
        )


@dataclass
class CostLog:
    """
    Cost log entry as per Firestore 'cost_logs' collection.
    """
    request_id: str
    user_id: str
    provider: str  # openrouter|tavily|pinecone
    operation: str  # embed|complete|search
    cost: float
    tokens: Optional[int] = None
    created_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to Firestore-compatible dictionary."""
        result = {
            "request_id": self.request_id,
            "user_id": self.user_id,
            "provider": self.provider,
            "operation": self.operation,
            "cost": self.cost
        }
        
        if self.tokens is not None:
            result["tokens"] = self.tokens
        if self.created_at:
            result["created_at"] = self.created_at
            
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CostLog':
        """Create from Firestore document."""
        return cls(
            request_id=data["request_id"],
            user_id=data["user_id"],
            provider=data["provider"],
            operation=data["operation"],
            cost=data["cost"],
            tokens=data.get("tokens"),
            created_at=data.get("created_at", datetime.now())
        )


class JobCache:
    """
    Cache for enrichment jobs and cost tracking following Firestore schema.
    
    This cache provides efficient access to job and cost data while maintaining
    schema compliance with the Firestore collections.
    """
    
    def __init__(self, cache_manager: Optional[CacheTierManager] = None):
        """
        Initialize job cache.
        
        @param cache_manager: Cache tier manager instance
        @type cache_manager: Optional[CacheTierManager]
        """
        self.cache = cache_manager or CacheTierManager()
        self.key_generator = get_key_generator()
        
        # TTL settings
        self.job_ttl = 3600  # 1 hour for active jobs
        self.cost_ttl = 86400  # 24 hours for cost aggregations
        
        self.logger = logger.bind(
            service="job_cache",
            job_ttl_minutes=self.job_ttl // 60,
            cost_ttl_hours=self.cost_ttl // 3600
        )
    
    async def get_job(self, job_id: str) -> Optional[EnrichmentJob]:
        """
        Get enrichment job from cache.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Enrichment job if cached
        @rtype: Optional[EnrichmentJob]
        """
        try:
            key = f"v1:jobs:{job_id}"
            cached = await self.cache.get(key)
            
            if cached:
                self.logger.debug(
                    "Job cache hit",
                    job_id=job_id
                )
                return EnrichmentJob.from_dict(cached)
            
            self.logger.debug(
                "Job cache miss",
                job_id=job_id
            )
            return None
            
        except Exception as e:
            self.logger.error(
                "Failed to get job from cache",
                job_id=job_id,
                error=str(e)
            )
            return None
    
    async def store_job(self, job: EnrichmentJob):
        """
        Store enrichment job in cache.
        
        @param job: Enrichment job to cache
        @type job: EnrichmentJob
        """
        try:
            key = f"v1:jobs:{job.job_id}"
            
            # Adjust TTL based on status
            ttl = self.job_ttl
            if job.status in [JobStatus.COMPLETED, JobStatus.FAILED]:
                ttl = 300  # 5 minutes for completed/failed jobs
            
            await self.cache.set(
                key,
                job.to_dict(),
                ttl=ttl
            )
            
            self.logger.info(
                "Job cached",
                job_id=job.job_id,
                context_id=job.context_id,
                status=job.status.value if isinstance(job.status, JobStatus) else job.status,
                ttl_seconds=ttl
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to cache job",
                job_id=job.job_id,
                error=str(e)
            )
    
    async def update_job_status(self, 
                               job_id: str, 
                               status: JobStatus,
                               error: Optional[str] = None):
        """
        Update job status in cache.
        
        @param job_id: Job ID
        @type job_id: str
        @param status: New job status
        @type status: JobStatus
        @param error: Error message if failed
        @type error: Optional[str]
        """
        try:
            job = await self.get_job(job_id)
            
            if job:
                job.status = status
                if status in [JobStatus.COMPLETED, JobStatus.FAILED]:
                    job.completed_at = datetime.now()
                if error:
                    job.error = error
                
                await self.store_job(job)
                
                self.logger.info(
                    "Updated job status",
                    job_id=job_id,
                    status=status.value,
                    has_error=bool(error)
                )
            
        except Exception as e:
            self.logger.error(
                "Failed to update job status",
                job_id=job_id,
                status=status.value,
                error=str(e)
            )
    
    async def get_pending_jobs(self, limit: int = 100) -> List[EnrichmentJob]:
        """
        Get pending jobs from cache (placeholder).
        
        @param limit: Maximum number of jobs to return
        @type limit: int
        @return: List of pending jobs
        @rtype: List[EnrichmentJob]
        """
        try:
            # This would need to maintain a pending jobs index
            # For now, return empty list
            self.logger.debug(
                "Getting pending jobs",
                limit=limit
            )
            
            # In production, this would:
            # 1. Query an index of pending jobs
            # 2. Return up to 'limit' jobs
            # 3. Order by priority/created_at
            
            return []
            
        except Exception as e:
            self.logger.error(
                "Failed to get pending jobs",
                error=str(e)
            )
            return []
    
    async def add_cost_log(self, cost_log: CostLog):
        """
        Add cost log entry to cache.
        
        @param cost_log: Cost log entry
        @type cost_log: CostLog
        """
        try:
            # Store individual log
            key = f"v1:costs:{cost_log.request_id}"
            await self.cache.set(
                key,
                cost_log.to_dict(),
                ttl=self.cost_ttl
            )
            
            # Update aggregated costs
            await self._update_cost_aggregates(cost_log)
            
            self.logger.debug(
                "Cost log cached",
                request_id=cost_log.request_id,
                provider=cost_log.provider,
                cost=cost_log.cost
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to cache cost log",
                request_id=cost_log.request_id,
                error=str(e)
            )
    
    async def _update_cost_aggregates(self, cost_log: CostLog):
        """
        Update cost aggregates in cache.
        
        @param cost_log: Cost log entry
        @type cost_log: CostLog
        """
        try:
            # Daily aggregate key
            date_str = datetime.now().strftime("%Y-%m-%d")
            daily_key = f"v1:costs:daily:{date_str}:{cost_log.provider}"
            
            # Get current aggregate
            current = await self.cache.get(daily_key) or {
                "total_cost": 0.0,
                "total_tokens": 0,
                "request_count": 0
            }
            
            # Update aggregate
            current["total_cost"] += cost_log.cost
            if cost_log.tokens:
                current["total_tokens"] += cost_log.tokens
            current["request_count"] += 1
            
            # Store updated aggregate
            await self.cache.set(daily_key, current, ttl=self.cost_ttl)
            
            self.logger.debug(
                "Updated cost aggregate",
                date=date_str,
                provider=cost_log.provider,
                total_cost=current["total_cost"]
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to update cost aggregate",
                error=str(e)
            )
    
    async def get_daily_costs(self, date: Optional[datetime] = None) -> Dict[str, Any]:
        """
        Get daily cost aggregates from cache.
        
        @param date: Date to get costs for (default: today)
        @type date: Optional[datetime]
        @return: Cost aggregates by provider
        @rtype: Dict[str, Any]
        """
        try:
            date = date or datetime.now()
            date_str = date.strftime("%Y-%m-%d")
            
            providers = ["openrouter", "tavily", "pinecone"]
            costs = {}
            
            for provider in providers:
                daily_key = f"v1:costs:daily:{date_str}:{provider}"
                aggregate = await self.cache.get(daily_key)
                
                if aggregate:
                    costs[provider] = aggregate
            
            total_cost = sum(c.get("total_cost", 0) for c in costs.values())
            
            return {
                "date": date_str,
                "providers": costs,
                "total_cost": total_cost
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to get daily costs",
                date=date,
                error=str(e)
            )
            return {"error": str(e)}
    
    async def cleanup_old_jobs(self, days: int = 30):
        """
        Clean up old completed/failed jobs.
        
        @param days: Days to keep completed jobs
        @type days: int
        """
        try:
            # This would scan for old jobs and remove them
            # For now, just log the intent
            self.logger.info(
                "Cleaning up old jobs",
                days=days
            )
            
            # In production, this would:
            # 1. Scan job keys with pattern matching
            # 2. Check completed_at timestamps
            # 3. Remove jobs older than 'days'
            
        except Exception as e:
            self.logger.error(
                "Failed to cleanup old jobs",
                error=str(e)
            )
