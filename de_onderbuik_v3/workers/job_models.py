"""
Job model definitions for background processing.

This module defines the structure of background jobs,
particularly for enrichment tasks.
"""

from enum import Enum
from datetime import datetime
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
import uuid


class JobStatus(str, Enum):
    """
    Job status enumeration.
    
    Tracks the lifecycle of background jobs.
    """
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRYING = "retrying"


class JobPriority(int, Enum):
    """
    Job priority levels.
    
    Lower numbers indicate higher priority.
    """
    URGENT = 1
    HIGH = 2
    MEDIUM = 5
    LOW = 8
    BACKGROUND = 10


class EnrichmentJob(BaseModel):
    """
    Enrichment job model.
    
    Represents a background job for enriching extracted content
    with additional data from external sources.
    
    @field id: Unique job identifier
    @type id: str
    
    @field context_id: ID of the context document to enrich
    @type context_id: str
    
    @field priority: Job priority level
    @type priority: JobPriority
    
    @field status: Current job status
    @type status: JobStatus
    
    @field metadata: Additional job metadata
    @type metadata: Dict[str, Any]
    
    @field created_at: Job creation timestamp
    @type created_at: datetime
    
    @field started_at: Job start timestamp
    @type started_at: Optional[datetime]
    
    @field completed_at: Job completion timestamp
    @type completed_at: Optional[datetime]
    
    @field retry_count: Number of retry attempts
    @type retry_count: int
    
    @field error: Error message if job failed
    @type error: Optional[str]
    
    @field result: Job result data
    @type result: Optional[Dict[str, Any]]
    """
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    context_id: str
    priority: JobPriority = JobPriority.MEDIUM
    status: JobStatus = JobStatus.PENDING
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    retry_count: int = 0
    error: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    
    class Config:
        """Pydantic configuration."""
        use_enum_values = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    
    def start(self) -> None:
        """
        Mark job as started.
        
        Updates status and timestamp when job begins processing.
        """
        self.status = JobStatus.RUNNING
        self.started_at = datetime.now()
    
    def complete(self, result: Optional[Dict[str, Any]] = None) -> None:
        """
        Mark job as completed.
        
        @param result: Job result data
        @type result: Optional[Dict[str, Any]]
        """
        self.status = JobStatus.COMPLETED
        self.completed_at = datetime.now()
        self.result = result
    
    def fail(self, error: str) -> None:
        """
        Mark job as failed.
        
        @param error: Error message
        @type error: str
        """
        self.status = JobStatus.FAILED
        self.completed_at = datetime.now()
        self.error = error
    
    def retry(self) -> None:
        """
        Mark job for retry.
        
        Increments retry count and resets status.
        """
        self.retry_count += 1
        self.status = JobStatus.RETRYING
        self.started_at = None
        self.completed_at = None
        self.error = None


class JobRetryPolicy(BaseModel):
    """
    Retry policy for jobs.
    
    Defines how jobs should be retried on failure.
    
    @field max_attempts: Maximum retry attempts
    @type max_attempts: int
    
    @field backoff_multiplier: Exponential backoff multiplier
    @type backoff_multiplier: float
    
    @field max_delay: Maximum delay between retries in seconds
    @type max_delay: int
    """
    
    max_attempts: int = 3
    backoff_multiplier: float = 2.0
    max_delay: int = 300  # 5 minutes
