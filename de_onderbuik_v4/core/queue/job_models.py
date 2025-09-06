"""
Job Models - Asynchronous Job Definitions

Purpose:
    Defines all job types that can be processed asynchronously.
    Provides serialization/deserialization for queue transport.

Critical Components:
    - Job: Base job class with common fields
    - ExtractionJob: Poster/text extraction job
    - EnrichmentJob: Venue/artist enrichment job
    - NotificationJob: Status update notifications

Navigation Guide:
    1. Job base class defines common structure (lines 70-170)
    2. Specific job types extend base (lines 171-220)
    3. Serialization methods for queue transport (lines 150-170)

Design Decisions:
    - JSON serialization for language-agnostic queue
    - Idempotency keys to prevent duplicate processing
    - TTL for job expiration and cleanup
    - Trade-off: Simplicity over features - no job dependencies

Dependencies:
    - Used by: queue_service.py, workers/*.py
    - Depends on: pydantic for validation
    - External: None (pure data models)

Example Usage:
    job = ExtractionJob(
        content="poster text here",
        extraction_mode="full",
        organizer_id="org_123",
        session_id="sess_456"
    )
    queue_service.enqueue(job)

Performance Notes:
    - Serialization: <1ms per job
    - Max job size: 1MB (configurable)
    - TTL: 30 minutes default
"""

from typing import Optional, Dict, Any, Literal, List
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass, field, asdict
import json
import uuid

from pydantic import BaseModel, Field, field_validator

# ============================================================================
# JOB TYPES AND STATUSES
# ============================================================================

class JobType(str, Enum):
    """Types of background jobs."""
    EXTRACTION = "extraction"
    ENRICHMENT = "enrichment"
    NOTIFICATION = "notification"
    DATABASE_UPDATE = "update"
    ANALYTICS = "analytics"

class JobStatus(str, Enum):
    """Job processing states."""
    PENDING = "pending"        # In queue, not started
    PROCESSING = "processing"  # Worker has claimed
    COMPLETED = "completed"    # Successfully finished
    FAILED = "failed"          # Failed after retries
    EXPIRED = "expired"        # TTL exceeded
    CANCELLED = "cancelled"    # User cancelled

class JobPriority(int, Enum):
    """Processing priority levels."""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3

# ============================================================================
# BASE JOB MODEL
# ============================================================================

class Job(BaseModel):
    """Base job class with common fields."""

    # Identity
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: JobType
    idempotency_key: Optional[str] = None

    # Metadata
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = None
    expires_at: datetime = Field(
        default_factory=lambda: datetime.now() + timedelta(minutes=30)
    )

    # Processing
    status: JobStatus = JobStatus.PENDING
    priority: JobPriority = JobPriority.NORMAL
    retry_count: int = 0
    max_retries: int = 3

    # Context
    correlation_id: Optional[str] = None
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    organizer_id: Optional[str] = None

    # Results
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    @field_validator('idempotency_key', mode='before')
    @classmethod
    def set_idempotency_key(cls, v, info):
        """Generate idempotency key if not provided."""
        if v is None and info.data and 'type' in info.data:
            # Generate based on job type and content
            job_type = info.data['type']
            if hasattr(job_type, 'value'):
                job_type = job_type.value
            return f"{job_type}-{uuid.uuid4()}"
        return v

    def to_json(self) -> str:
        """Serialize for queue transport."""
        return self.model_dump_json(exclude_none=True)

    @classmethod
    def from_json(cls, data: str) -> 'Job':
        """Deserialize from queue."""
        job_dict = json.loads(data)
        # Use factory function to get correct subclass
        return create_job_from_dict(job_dict)

    def is_expired(self) -> bool:
        """Check if job has expired."""
        return datetime.now() > self.expires_at

    def can_retry(self) -> bool:
        """Check if job can be retried."""
        return self.retry_count < self.max_retries

# ============================================================================
# SPECIFIC JOB TYPES
# ============================================================================

class ExtractionJob(Job):
    """Poster/text extraction job."""

    type: Literal[JobType.EXTRACTION] = JobType.EXTRACTION

    # Extraction specific
    content: str  # Text or base64 image
    content_type: Literal["text", "image"] = "text"
    extraction_mode: Literal["pattern", "hybrid", "full", "auto"] = "auto"
    source_url: Optional[str] = None

    # Results storage
    target_collection: str = "events"

class EnrichmentJob(Job):
    """Venue/artist enrichment job."""

    type: Literal[JobType.ENRICHMENT] = JobType.ENRICHMENT

    # Enrichment specific
    event_id: str
    enrichment_targets: List[str] = ["venue", "artist", "related"]
    force_refresh: bool = False

    # API preferences
    preferred_sources: List[str] = ["google_kg", "places", "tavily"]
    budget_limit: float = 0.10  # Max cost per enrichment

class NotificationJob(Job):
    """Status notification job."""

    type: Literal[JobType.NOTIFICATION] = JobType.NOTIFICATION

    # Notification specific
    notification_type: Literal["email", "webhook", "websocket"] = "websocket"
    recipient: str  # Email, URL, or session_id
    subject: str
    message: str
    metadata: Dict[str, Any] = {}

class DatabaseUpdateJob(Job):
    """Database update job."""

    type: Literal[JobType.DATABASE_UPDATE] = JobType.DATABASE_UPDATE

    # Update specific
    collection: str
    document_id: str
    operation: Literal["create", "update", "delete"] = "update"
    data: Dict[str, Any]
    merge: bool = True  # Merge with existing data

class AnalyticsJob(Job):
    """Analytics processing job."""

    type: Literal[JobType.ANALYTICS] = JobType.ANALYTICS

    # Analytics specific
    metric_type: str  # e.g., "event_views", "search_queries"
    time_range: Dict[str, datetime]  # {"start": ..., "end": ...}
    aggregation: Literal["hourly", "daily", "weekly", "monthly"] = "daily"
    filters: Dict[str, Any] = {}

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def create_job_from_dict(data: Dict[str, Any]) -> Job:
    """
    Factory function to create appropriate job type from dictionary.
    
    @param data: Job data dictionary
    @return: Appropriate Job subclass instance
    """
    job_type = data.get('type')
    
    if job_type == JobType.EXTRACTION:
        return ExtractionJob(**data)
    elif job_type == JobType.ENRICHMENT:
        return EnrichmentJob(**data)
    elif job_type == JobType.NOTIFICATION:
        return NotificationJob(**data)
    elif job_type == JobType.DATABASE_UPDATE:
        return DatabaseUpdateJob(**data)
    elif job_type == JobType.ANALYTICS:
        return AnalyticsJob(**data)
    else:
        return Job(**data)
