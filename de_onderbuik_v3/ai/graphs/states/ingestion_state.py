"""
Ingestion state definition for the LangGraph ingestion pipeline.

This module defines the state structure that flows through the ingestion graph,
tracking all necessary data for poster processing, extraction, deduplication,
and storage.
"""

from typing import TypedDict, Optional, List, Dict, Any
from datetime import datetime


class IngestionState(TypedDict, total=False):
    """
    State definition for the ingestion pipeline.
    
    This TypedDict represents the complete state that flows through
    the ingestion graph, from initial image processing through
    extraction, deduplication, storage, and job queueing.
    
    @field image_bytes: Raw image data to process
    @type image_bytes: bytes
    
    @field source_type: Source of the image (poster, scrape, manual)
    @type source_type: str
    
    @field user_id: Optional user identifier for prioritization
    @type user_id: Optional[str]
    
    @field image_hash: Perceptual hash computed from image
    @type image_hash: str
    
    @field narrative_context: Natural language context extracted
    @type narrative_context: Optional[str]
    
    @field extracted_metadata: Structured metadata from extraction
    @type extracted_metadata: Optional[Dict[str, Any]]
    
    @field embeddings: Vector embeddings of the narrative context
    @type embeddings: Optional[List[float]]
    
    @field is_duplicate: Whether image is duplicate
    @type is_duplicate: bool
    
    @field existing_context_id: ID of existing context if duplicate
    @type existing_context_id: Optional[str]
    
    @field similarity_score: Similarity score with existing content
    @type similarity_score: Optional[float]
    
    @field context_document_id: ID of stored context document
    @type context_document_id: Optional[str]
    
    @field enrichment_job_id: ID of queued enrichment job
    @type enrichment_job_id: Optional[str]
    
    @field fallback_mode: Whether using fallback extraction
    @type fallback_mode: bool
    
    @field requires_manual_review: Whether needs manual review
    @type requires_manual_review: bool
    
    @field errors: List of errors encountered during processing
    @type errors: List[Dict[str, Any]]
    
    @field retry_count: Number of retry attempts
    @type retry_count: int
    
    @field processing_time_ms: Total processing time in milliseconds
    @type processing_time_ms: int
    
    @field created_at: Timestamp when processing started
    @type created_at: Optional[datetime]
    
    @field updated_at: Timestamp of last state update
    @type updated_at: Optional[datetime]
    """
    
    # Input fields
    image_bytes: bytes
    source_type: str  # "poster", "scrape", "manual"
    user_id: Optional[str]
    
    # Processing fields
    image_hash: str  # pHash computed from image_bytes
    narrative_context: Optional[str]
    extracted_metadata: Optional[Dict[str, Any]]
    embeddings: Optional[List[float]]
    
    # Deduplication results
    is_duplicate: bool
    existing_context_id: Optional[str]
    similarity_score: Optional[float]
    
    # Output fields
    context_document_id: Optional[str]
    enrichment_job_id: Optional[str]
    
    # Error handling fields
    fallback_mode: bool
    requires_manual_review: bool
    
    # Error tracking
    errors: List[Dict[str, Any]]
    retry_count: int
    processing_time_ms: int
    
    # Timestamps
    created_at: Optional[datetime]
    updated_at: Optional[datetime]
