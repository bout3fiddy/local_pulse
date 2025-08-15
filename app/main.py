from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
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
from .core.monitoring import start_monitoring_loop, stop_monitoring_loop
from .api.v1.monitoring import router as monitoring_router
from .api.v1.telegram_webhook import router as telegram_webhook_router
from .core.config import get_settings

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Event Poster Processing API",
    description="AI pipeline for extracting event information from poster images",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include monitoring routes
app.include_router(monitoring_router)

# Include Telegram webhook routes
app.include_router(telegram_webhook_router, prefix="/api/v1/telegram", tags=["Telegram"])

# Initialize the pipeline
pipeline = EventPosterPipeline()

@app.on_event("startup")
async def startup_event():
    """Initialize services on application startup."""
    # Initialize configuration and LangSmith
    settings = get_settings()
    
    # Log LangSmith configuration
    if settings.langsmith_tracing_enabled:
        logger.info(f"🔍 LangSmith tracing enabled for project: {settings.langsmith_project}")
        logger.info("🔍 All AI model interactions will be traced and monitored")
    else:
        logger.info("🔍 LangSmith tracing disabled")
    
    # Start cost monitoring service
    await start_monitoring_loop()
    
    # Initialize Telegram webhook if configured
    if settings.telegram_bot_enabled:
        logger.info("🤖 Initializing Telegram bot webhook...")
        from .bots.telegram_bot import initialize_webhook
        webhook_success = await initialize_webhook()
        if webhook_success:
            logger.info("🤖 Telegram bot webhook initialized successfully")
        else:
            logger.warning("🤖 Failed to initialize Telegram bot webhook")
    else:
        logger.info("🤖 Telegram bot not configured, skipping webhook setup")

@app.on_event("shutdown")
async def shutdown_event():
    """Stop services on application shutdown."""
    await stop_monitoring_loop()
    
    # Clean up Telegram webhook
    settings = get_settings()
    if settings.telegram_bot_enabled:
        logger.info("🤖 Cleaning up Telegram bot webhook...")
        from .bots.telegram_bot import cleanup_webhook
        await cleanup_webhook()

@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Event Poster Processing API",
        "version": "1.0.0",
        "endpoints": {
            "process_image": "/process-image",
            "process_batch": "/process-batch",
            "health": "/health"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "pipeline": "available",
            "google_api": "available" if pipeline.google_api_key else "not_configured",
            "replicate_api": "available" if pipeline.replicate_token else "not_configured"
        }
    }

@app.post("/process-image", response_model=ProcessingResponse)
async def process_single_image(file: UploadFile = File(...)):
    """
    Process a single image to extract event information from posters.
    
    Args:
        file: Image file (JPEG, PNG, etc.)
        
    Returns:
        ProcessingResponse with extracted event data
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