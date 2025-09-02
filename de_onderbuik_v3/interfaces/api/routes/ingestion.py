"""
Ingestion API routes.

This module provides REST endpoints for poster ingestion,
including single and batch upload capabilities.
"""

import logging
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, File, UploadFile, HTTPException, Depends, Form, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ....ai.graphs import IngestionGraph, IngestionResult
from ..dependencies.graph_factory import get_ingestion_graph

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(
    prefix="/api/v1/ingestion",
    tags=["ingestion"],
    responses={404: {"description": "Not found"}},
)


class IngestionRequest(BaseModel):
    """
    Request model for ingestion metadata.
    
    @field source_type: Type of image source
    @type source_type: str
    @field user_id: Optional user identifier
    @type user_id: Optional[str]
    @field priority: Processing priority
    @type priority: str
    """
    source_type: str = Field(
        default="poster",
        description="Source type: poster, scrape, or manual"
    )
    user_id: Optional[str] = Field(
        default=None,
        description="User ID for authenticated requests"
    )
    priority: str = Field(
        default="medium",
        description="Processing priority: urgent, high, medium, low"
    )


class BatchIngestionResult(BaseModel):
    """
    Result of batch ingestion operation.
    
    @field total: Total number of images processed
    @type total: int
    @field successful: Number of successful ingestions
    @type successful: int
    @field failed: Number of failed ingestions
    @type failed: int
    @field results: Individual results for each image
    @type results: List[IngestionResult]
    @field processing_time_ms: Total processing time
    @type processing_time_ms: int
    """
    total: int
    successful: int
    failed: int
    results: List[IngestionResult]
    processing_time_ms: int


@router.post("/upload", response_model=IngestionResult)
async def upload_poster(
    file: UploadFile = File(..., description="Image file to ingest"),
    source_type: str = Form(default="poster", description="Source type"),
    user_id: Optional[str] = Form(default=None, description="User ID"),
    graph: IngestionGraph = Depends(get_ingestion_graph)
) -> IngestionResult:
    """
    Upload and process a single poster image.
    
    This endpoint accepts an image file and processes it through the
    complete ingestion pipeline including extraction, deduplication,
    storage, and enrichment queueing.
    
    @param file: Image file to upload
    @type file: UploadFile
    @param source_type: Type of image source
    @type source_type: str
    @param user_id: Optional user identifier
    @type user_id: Optional[str]
    @param graph: Ingestion graph dependency
    @type graph: IngestionGraph
    @return: Ingestion result with processing details
    @rtype: IngestionResult
    """
    try:
        # Validate file type
        if not file.content_type or not file.content_type.startswith("image/"):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type: {file.content_type}. Must be an image."
            )
        
        # Read file contents
        image_bytes = await file.read()
        
        # Validate file size (max 10MB)
        if len(image_bytes) > 10 * 1024 * 1024:
            raise HTTPException(
                status_code=400,
                detail="File too large. Maximum size is 10MB."
            )
        
        logger.info(
            f"Processing upload: filename={file.filename}, "
            f"size={len(image_bytes)}, source={source_type}, user={user_id}"
        )
        
        # Process through ingestion graph
        result = await graph.process(
            image_bytes=image_bytes,
            source_type=source_type,
            user_id=user_id
        )
        
        if not result.success:
            logger.warning(f"Ingestion failed: {result.errors}")
            
            # Return 422 for processing errors
            if result.requires_review:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "message": "Image requires manual review",
                        "errors": result.errors
                    }
                )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error during ingestion: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.post("/batch", response_model=BatchIngestionResult)
async def upload_batch(
    files: List[UploadFile] = File(..., description="Image files to ingest"),
    source_type: str = Form(default="poster", description="Source type"),
    user_id: Optional[str] = Form(default=None, description="User ID"),
    graph: IngestionGraph = Depends(get_ingestion_graph)
) -> BatchIngestionResult:
    """
    Upload and process multiple poster images.
    
    This endpoint accepts multiple image files and processes them
    concurrently through the ingestion pipeline.
    
    @param files: List of image files to upload
    @type files: List[UploadFile]
    @param source_type: Type of image source
    @type source_type: str
    @param user_id: Optional user identifier
    @type user_id: Optional[str]
    @param graph: Ingestion graph dependency
    @type graph: IngestionGraph
    @return: Batch ingestion results
    @rtype: BatchIngestionResult
    """
    try:
        # Validate batch size (max 20 images)
        if len(files) > 20:
            raise HTTPException(
                status_code=400,
                detail="Too many files. Maximum batch size is 20 images."
            )
        
        # Read all files
        images = []
        for file in files:
            # Validate file type
            if not file.content_type or not file.content_type.startswith("image/"):
                logger.warning(f"Skipping non-image file: {file.filename}")
                continue
            
            image_bytes = await file.read()
            
            # Skip if too large
            if len(image_bytes) > 10 * 1024 * 1024:
                logger.warning(f"Skipping large file: {file.filename}")
                continue
            
            images.append(image_bytes)
        
        if not images:
            raise HTTPException(
                status_code=400,
                detail="No valid images found in batch"
            )
        
        logger.info(
            f"Processing batch: count={len(images)}, "
            f"source={source_type}, user={user_id}"
        )
        
        # Process batch
        import time
        start_time = time.time()
        
        results = await graph.process_batch(
            images=images,
            source_type=source_type,
            user_id=user_id
        )
        
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        # Count successes
        successful = sum(1 for r in results if r.success)
        failed = len(results) - successful
        
        return BatchIngestionResult(
            total=len(results),
            successful=successful,
            failed=failed,
            results=results,
            processing_time_ms=processing_time_ms
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error during batch ingestion: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.get("/status/{context_id}")
async def get_ingestion_status(
    context_id: str,
    graph: IngestionGraph = Depends(get_ingestion_graph)
) -> dict:
    """
    Get the status of an ingested document.
    
    @param context_id: Context document ID
    @type context_id: str
    @param graph: Ingestion graph dependency
    @type graph: IngestionGraph
    @return: Status information
    @rtype: dict
    """
    try:
        # Check if document exists in storage
        # This would query the actual storage backend
        
        # For now, return mock status
        return {
            "context_id": context_id,
            "status": "completed",
            "created_at": datetime.now().isoformat(),
            "enrichment_status": "pending"
        }
        
    except Exception as e:
        logger.error(f"Error getting status: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving status: {str(e)}"
        )


@router.get("/queue/stats")
async def get_queue_stats(
    graph: IngestionGraph = Depends(get_ingestion_graph)
) -> dict:
    """
    Get queue statistics.
    
    @param graph: Ingestion graph dependency
    @type graph: IngestionGraph
    @return: Queue statistics
    @rtype: dict
    """
    try:
        stats = graph.queue_manager.queue.get_stats()
        return {
            "queue_stats": stats,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting queue stats: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving queue stats: {str(e)}"
        )
