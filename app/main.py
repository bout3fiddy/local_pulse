from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
import os
import tempfile
import shutil
from typing import List
import json
import logging
from datetime import datetime

from .pipeline import EventPosterPipeline
from .models.models import EventData, ProcessingResponse, BatchProcessingResponse

from .core.config import get_settings

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Event Poster Processing API",
    description="AI pipeline for extracting event information from poster images using OpenRouter",
    version="2.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Initialize the pipeline
settings = get_settings()
pipeline = EventPosterPipeline(
    enable_segmented_validation=settings.SEGMENTED_POSTER_VALIDATION_CONFIG.get('ENABLE_SEGMENTED_VALIDATION', False)
)

@app.on_event("startup")
async def startup_event():
    """Initialize services on application startup."""
    # Log configuration
    logger.info("🚀 Event Poster Processing API started")
    logger.info("🔍 Object detection: Replicate Grounding DINO (language-based poster detection)")
    logger.info("📊 Multimodal analysis: OpenRouter Gemini 2.5 Flash Lite")

@app.on_event("shutdown")
async def shutdown_event():
    """Stop services on application shutdown."""
    logger.info("🛑 Event Poster Processing API shutting down")

@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Event Poster Processing API",
        "version": "2.0.0",
        "description": "AI-powered event poster processing using OpenRouter and Replicate",
        "architecture": {
            "object_detection": "Replicate Grounding DINO",
            "multimodal_analysis": "OpenRouter Gemini 2.5 Flash Lite"
        },
        "endpoints": {
            "process_image": "/process-image",
            "process_batch": "/process-batch", 
            "health": "/health",
            "web_interface": "/static/web_interface.html",
            "api_docs": "/docs"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    # Get pipeline health status
    pipeline_health = await pipeline.health_check()
    
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "pipeline": pipeline_health["pipeline"],
            "openrouter_gateway": "available",  # OpenRouter for LLM multimodal analysis
            "replicate_api": "available",  # Replicate for object detection
        },
        "components": pipeline_health.get("components", {}),
        "architecture": {
            "object_detection": "Replicate Grounding DINO",
            "multimodal_analysis": "OpenRouter Gemini 2.5 Flash Lite"
        },
        "features": [
            "single_api_key_llm_access",
            "built_in_observability", 
            "cost_optimization",
            "specialized_object_detection",
            "poster_segmentation",
            "perspective_correction",
            "multimodal_content_analysis"
        ]
    }

@app.post("/process-image", response_model=ProcessingResponse)
async def process_single_image(file: UploadFile = File(...)):
    """
    Process a single image to extract event information from posters.
    
    Uses dual AI provider architecture:
    - Replicate Grounding DINO for poster detection and segmentation  
    - OpenRouter Gemini 2.5 Flash Lite for multimodal content analysis
    
    Args:
        file: Image file (JPEG, PNG, etc.)
        
    Returns:
        ProcessingResponse with extracted event data and debug information
    """
    try:
        # Validate file type
        if not file.content_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as temp_file:
            shutil.copyfileobj(file.file, temp_file)
            temp_path = temp_file.name
        
        try:
            # Process the image
            result = await pipeline.process_image(temp_path)
            
            # Convert to response model
            events = []
            for event_dict in result.get('events', []):
                event = EventData(
                    title=event_dict.get('title'),
                    artists=event_dict.get('artists', []),
                    venue=event_dict.get('venue'),
                    date=event_dict.get('date'),
                    time=event_dict.get('time'),
                    language=event_dict.get('language', 'en'),
                    confidence=event_dict.get('confidence', 0.0)
                )
                events.append(event)
            
            return ProcessingResponse(
                events=events,
                total_posters=result.get('total_posters', 0),
                debug_poster_paths=result.get('debug_poster_paths', []),
                processing_time=datetime.now().isoformat(),
                success=True
            )
            
        finally:
            # Clean up temporary file
            os.unlink(temp_path)
            
    except Exception as e:
        return ProcessingResponse(
            events=[],
            total_posters=0,
            debug_poster_paths=[],
            processing_time=datetime.now().isoformat(),
            success=False,
            error=str(e)
        )

@app.post("/process-batch", response_model=BatchProcessingResponse)
async def process_multiple_images(files: List[UploadFile] = File(...)):
    """
    Process multiple images in batch to extract event information.
    
    Args:
        files: List of image files
        
    Returns:
        BatchProcessingResponse with results for each image
    """
    try:
        results = []
        
        for i, file in enumerate(files):
            # Validate file type
            if not file.content_type.startswith('image/'):
                results.append({
                    "filename": file.filename,
                    "success": False,
                    "error": "File must be an image",
                    "events": []
                })
                continue
            
            # Create temporary file
            with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as temp_file:
                shutil.copyfileobj(file.file, temp_file)
                temp_path = temp_file.name
            
            try:
                # Process the image
                result = await pipeline.process_image(temp_path)
                
                # Convert to response format
                events = []
                for event_dict in result.get('events', []):
                    event = EventData(
                        title=event_dict.get('title'),
                        artists=event_dict.get('artists', []),
                        venue=event_dict.get('venue'),
                        date=event_dict.get('date'),
                        time=event_dict.get('time'),
                        language=event_dict.get('language', 'en'),
                        confidence=event_dict.get('confidence', 0.0)
                    )
                    events.append(event)
                
                results.append({
                    "filename": file.filename,
                    "success": True,
                    "events": events,
                    "total_posters": result.get('total_posters', 0)
                })
                
            except Exception as e:
                results.append({
                    "filename": file.filename,
                    "success": False,
                    "error": str(e),
                    "events": []
                })
            finally:
                # Clean up temporary file
                os.unlink(temp_path)
        
        return BatchProcessingResponse(
            results=results,
            total_images=len(files),
            processing_time=datetime.now().isoformat()
        )
        
    except Exception as e:
        return BatchProcessingResponse(
            results=[],
            total_images=0,
            processing_time=datetime.now().isoformat(),
            error=str(e)
        )

@app.post("/process-image-sync")
async def process_image_sync(file: UploadFile = File(...)):
    """
    Synchronous version of image processing for testing.
    """
    return await process_single_image(file)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)