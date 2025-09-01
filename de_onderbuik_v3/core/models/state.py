"""
Graph state models for LangGraph workflows

This module defines state models used in LangGraph workflows for
managing extraction pipelines and enrichment processes.

Key Features:
- ExtractionState for managing extraction workflow
- EnrichmentState for context enrichment pipelines
- ProcessingMetrics for performance tracking
- Error handling and retry management

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ProcessingStatus(str, Enum):
    """Status of a processing step."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class ProcessingStep(BaseModel):
    """
    Individual processing step in a workflow.
    
    Tracks the status, timing, and results of each step
    in the extraction or enrichment pipeline.
    """
    
    name: str = Field(
        ...,
        description="Name of the processing step"
    )
    
    status: ProcessingStatus = Field(
        default=ProcessingStatus.PENDING,
        description="Current status of the step"
    )
    
    started_at: Optional[datetime] = Field(
        default=None,
        description="When the step started processing"
    )
    
    completed_at: Optional[datetime] = Field(
        default=None,
        description="When the step completed"
    )
    
    duration_ms: Optional[int] = Field(
        default=None,
        ge=0,
        description="Processing duration in milliseconds"
    )
    
    error: Optional[str] = Field(
        default=None,
        description="Error message if step failed"
    )
    
    retry_count: int = Field(
        default=0,
        ge=0,
        description="Number of retry attempts"
    )
    
    output: Optional[Any] = Field(
        default=None,
        description="Output from this step"
    )
    
    def start(self) -> None:
        """Mark step as started."""
        self.status = ProcessingStatus.IN_PROGRESS
        self.started_at = datetime.utcnow()
    
    def complete(self, output: Any = None) -> None:
        """Mark step as completed with optional output."""
        self.status = ProcessingStatus.COMPLETED
        self.completed_at = datetime.utcnow()
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = int(delta.total_seconds() * 1000)
        self.output = output
    
    def fail(self, error: str) -> None:
        """Mark step as failed with error message."""
        self.status = ProcessingStatus.FAILED
        self.completed_at = datetime.utcnow()
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = int(delta.total_seconds() * 1000)
        self.error = error
    
    def skip(self, reason: str = "Skipped") -> None:
        """Mark step as skipped."""
        self.status = ProcessingStatus.SKIPPED
        self.error = reason


class ExtractionState(BaseModel):
    """
    State model for extraction workflow in LangGraph.
    
    Manages the state of an image extraction pipeline including
    preprocessing, narrative generation, metadata extraction,
    and deduplication.
    """
    
    # Input data
    image_bytes: bytes = Field(
        ...,
        description="Raw image bytes to process"
    )
    
    image_hash: Optional[str] = Field(
        default=None,
        description="Perceptual hash of the image"
    )
    
    # Processing steps
    steps: Dict[str, ProcessingStep] = Field(
        default_factory=dict,
        description="Processing steps and their status"
    )
    
    # Intermediate results
    preprocessed_image: Optional[bytes] = Field(
        default=None,
        description="Preprocessed image bytes"
    )
    
    ocr_text: Optional[str] = Field(
        default=None,
        description="Extracted OCR text if available"
    )
    
    narrative_context: Optional[str] = Field(
        default=None,
        description="Generated narrative context"
    )
    
    structured_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Extracted structured metadata"
    )
    
    # Final results
    extraction_result: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Final hybrid extraction result"
    )
    
    embeddings: Optional[List[float]] = Field(
        default=None,
        description="Generated embeddings for the narrative"
    )
    
    # Deduplication info
    is_duplicate: bool = Field(
        default=False,
        description="Whether this is a duplicate"
    )
    
    duplicate_id: Optional[str] = Field(
        default=None,
        description="ID of original if duplicate"
    )
    
    # Error handling
    errors: List[str] = Field(
        default_factory=list,
        description="List of errors encountered"
    )
    
    retry_attempts: int = Field(
        default=0,
        ge=0,
        description="Number of retry attempts"
    )
    
    # Metadata
    correlation_id: str = Field(
        ...,
        description="Correlation ID for tracing"
    )
    
    started_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When processing started"
    )
    
    completed_at: Optional[datetime] = Field(
        default=None,
        description="When processing completed"
    )
    
    def add_step(self, name: str) -> ProcessingStep:
        """
        Add a new processing step.
        
        @param name: Name of the step
        @return: The created ProcessingStep
        """
        step = ProcessingStep(name=name)
        self.steps[name] = step
        return step
    
    def get_step(self, name: str) -> Optional[ProcessingStep]:
        """
        Get a processing step by name.
        
        @param name: Name of the step
        @return: The step if found, None otherwise
        """
        return self.steps.get(name)
    
    def mark_complete(self) -> None:
        """Mark the entire workflow as complete."""
        self.completed_at = datetime.utcnow()
    
    def add_error(self, error: str) -> None:
        """
        Add an error to the state.
        
        @param error: Error message to add
        """
        self.errors.append(error)
    
    def get_total_duration_ms(self) -> Optional[int]:
        """
        Get total processing duration in milliseconds.
        
        @return: Duration in ms if complete, None otherwise
        """
        if self.completed_at and self.started_at:
            delta = self.completed_at - self.started_at
            return int(delta.total_seconds() * 1000)
        return None
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        Get processing metrics for monitoring.
        
        @return: Dictionary of metrics
        """
        completed_steps = [
            s for s in self.steps.values() 
            if s.status == ProcessingStatus.COMPLETED
        ]
        failed_steps = [
            s for s in self.steps.values() 
            if s.status == ProcessingStatus.FAILED
        ]
        
        return {
            "correlation_id": self.correlation_id,
            "total_steps": len(self.steps),
            "completed_steps": len(completed_steps),
            "failed_steps": len(failed_steps),
            "total_duration_ms": self.get_total_duration_ms(),
            "is_duplicate": self.is_duplicate,
            "has_errors": len(self.errors) > 0,
            "retry_attempts": self.retry_attempts,
            "step_durations": {
                name: step.duration_ms
                for name, step in self.steps.items()
                if step.duration_ms is not None
            }
        }


class EnrichmentState(BaseModel):
    """
    State model for context enrichment workflow.
    
    Manages the state of enriching existing contexts with
    additional information from external sources.
    """
    
    # Input
    context_id: str = Field(
        ...,
        description="ID of the context to enrich"
    )
    
    original_content: str = Field(
        ...,
        description="Original context content"
    )
    
    # Enrichment sources
    enrichment_sources: List[str] = Field(
        default_factory=list,
        description="Sources to use for enrichment"
    )
    
    # Processing steps
    steps: Dict[str, ProcessingStep] = Field(
        default_factory=dict,
        description="Enrichment steps and their status"
    )
    
    # Collected information
    venue_info: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Enriched venue information"
    )
    
    artist_info: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Enriched artist information"
    )
    
    additional_context: Optional[str] = Field(
        default=None,
        description="Additional context gathered"
    )
    
    # Final result
    enriched_content: Optional[str] = Field(
        default=None,
        description="Final enriched content"
    )
    
    enrichment_count: int = Field(
        default=0,
        ge=0,
        description="Number of enrichments applied"
    )
    
    # Quality metrics
    quality_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Quality score of enrichment"
    )
    
    information_gain: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Measure of information added"
    )
    
    # Error handling
    errors: List[str] = Field(
        default_factory=list,
        description="Errors encountered during enrichment"
    )
    
    # Metadata
    correlation_id: str = Field(
        ...,
        description="Correlation ID for tracing"
    )
    
    started_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When enrichment started"
    )
    
    completed_at: Optional[datetime] = Field(
        default=None,
        description="When enrichment completed"
    )
    
    def add_venue_info(self, info: Dict[str, Any]) -> None:
        """
        Add venue information to enrichment.
        
        @param info: Venue information to add
        """
        if self.venue_info is None:
            self.venue_info = {}
        self.venue_info.update(info)
        self.enrichment_count += 1
    
    def add_artist_info(self, info: Dict[str, Any]) -> None:
        """
        Add artist information to enrichment.
        
        @param info: Artist information to add
        """
        if self.artist_info is None:
            self.artist_info = {}
        self.artist_info.update(info)
        self.enrichment_count += 1
    
    def calculate_information_gain(self) -> float:
        """
        Calculate information gain from enrichment.
        
        @return: Information gain score
        """
        if not self.enriched_content:
            return 0.0
        
        original_len = len(self.original_content)
        enriched_len = len(self.enriched_content)
        
        # Simple calculation based on content length increase
        gain = (enriched_len - original_len) / original_len
        self.information_gain = max(0.0, gain)
        
        return self.information_gain
    
    def mark_complete(self) -> None:
        """Mark enrichment as complete."""
        self.completed_at = datetime.utcnow()
        self.calculate_information_gain()


class BatchProcessingState(BaseModel):
    """
    State model for batch processing multiple items.
    
    Manages the state when processing multiple images or contexts
    in a batch operation.
    """
    
    # Input
    batch_id: str = Field(
        ...,
        description="Unique identifier for this batch"
    )
    
    total_items: int = Field(
        ...,
        ge=1,
        description="Total number of items in batch"
    )
    
    # Processing status
    processed_items: int = Field(
        default=0,
        ge=0,
        description="Number of items processed"
    )
    
    successful_items: int = Field(
        default=0,
        ge=0,
        description="Number of successfully processed items"
    )
    
    failed_items: int = Field(
        default=0,
        ge=0,
        description="Number of failed items"
    )
    
    # Item states
    item_states: Dict[str, Dict[str, Any]] = Field(
        default_factory=dict,
        description="Individual item processing states"
    )
    
    # Results
    results: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Processing results for each item"
    )
    
    # Performance
    items_per_second: Optional[float] = Field(
        default=None,
        ge=0,
        description="Processing throughput"
    )
    
    estimated_completion_time: Optional[datetime] = Field(
        default=None,
        description="Estimated time of completion"
    )
    
    # Metadata
    started_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When batch processing started"
    )
    
    completed_at: Optional[datetime] = Field(
        default=None,
        description="When batch processing completed"
    )
    
    def update_progress(self, item_id: str, success: bool, result: Dict[str, Any] = None) -> None:
        """
        Update progress for a processed item.
        
        @param item_id: ID of the processed item
        @param success: Whether processing was successful
        @param result: Processing result if available
        """
        self.processed_items += 1
        
        if success:
            self.successful_items += 1
        else:
            self.failed_items += 1
        
        if result:
            self.results.append(result)
        
        # Update throughput
        if self.processed_items > 0:
            elapsed = (datetime.utcnow() - self.started_at).total_seconds()
            if elapsed > 0:
                self.items_per_second = self.processed_items / elapsed
                
                # Estimate completion time
                remaining_items = self.total_items - self.processed_items
                if self.items_per_second > 0:
                    remaining_seconds = remaining_items / self.items_per_second
                    self.estimated_completion_time = datetime.utcnow() + \
                        datetime.timedelta(seconds=remaining_seconds)
    
    def is_complete(self) -> bool:
        """Check if batch processing is complete."""
        return self.processed_items >= self.total_items
    
    def get_success_rate(self) -> float:
        """
        Get the success rate of processed items.
        
        @return: Success rate (0-1)
        """
        if self.processed_items == 0:
            return 0.0
        return self.successful_items / self.processed_items
    
    def mark_complete(self) -> None:
        """Mark batch processing as complete."""
        self.completed_at = datetime.utcnow()
