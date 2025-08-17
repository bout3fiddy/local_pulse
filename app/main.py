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
from .smart_pipeline import SmartEventPosterPipeline
from .models.models import EventData, ProcessingResponse
from .validators.unified_database import UnifiedEventDatabase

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

# Initialize both pipelines and database
settings = get_settings()

# Legacy pipeline for compatibility
legacy_pipeline = EventPosterPipeline(
    enable_segmented_validation=settings.SEGMENTED_POSTER_VALIDATION_CONFIG.get('ENABLE_SEGMENTED_VALIDATION', False)
)

# Smart pipeline with unified database (primary)
unified_database = UnifiedEventDatabase()
smart_pipeline = SmartEventPosterPipeline(database=unified_database)

# In-memory log storage for web interface debugging [[memory:6426632]]
log_messages = []
MAX_LOG_MESSAGES = 500

class WebInterfaceLogHandler(logging.Handler):
    """Custom log handler to capture logs for web interface display."""
    
    def emit(self, record):
        try:
            log_entry = {
                "timestamp": datetime.fromtimestamp(record.created).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                "filename": record.filename,
                "lineno": record.lineno
            }
            
            log_messages.append(log_entry)
            
            # Keep only recent messages
            if len(log_messages) > MAX_LOG_MESSAGES:
                log_messages.pop(0)
                
        except Exception:
            pass  # Don't let logging errors break the application

# Add web interface log handler
web_log_handler = WebInterfaceLogHandler()
web_log_handler.setLevel(logging.DEBUG)

# Add handler to multiple loggers to capture all relevant logs
root_logger = logging.getLogger()
root_logger.setLevel(logging.DEBUG)
root_logger.addHandler(web_log_handler)

# Also add to specific app loggers
for logger_name in ['app', 'app.smart_pipeline', 'app.pipeline', 'app.processors', 'app.providers', 'app.validators']:
    app_logger = logging.getLogger(logger_name)
    app_logger.setLevel(logging.DEBUG)
    app_logger.addHandler(web_log_handler)

@app.on_event("startup")
async def startup_event():
    """Initialize services on application startup."""
    # Initialize smart pipeline and database
    await smart_pipeline.initialize()
    
    # Log configuration
    logger.info("🚀 Smart Event Poster Processing API started")
    logger.info("🧠 Smart pipeline with unified database cost optimization enabled")
    logger.info("🔍 Object detection: Replicate Grounding DINO (language-based poster detection)")
    logger.info("📊 Multimodal analysis: OpenRouter multiple models with single API key")
    logger.info("🗄️ Database: Unified event processing database with smart caching")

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
            "database_analytics": "/database/analytics",
            "pipeline_stats": "/pipeline/stats",
            "health": "/health",
            "web_interface": "/static/web_interface.html",
            "api_docs": "/docs"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    # Get smart pipeline health status
    pipeline_health = await smart_pipeline.health_check()
    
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
    Process a single image using smart cost-optimized pipeline.
    
    Uses intelligent cost optimization with unified database:
    - Classical CV rectangle detection for pre-filtering
    - SHA256 and perceptual hash duplicate detection  
    - Replicate Grounding DINO for poster detection
    - OpenRouter for multimodal analysis with confidence tracking
    - Smart caching and similarity-based result reuse
    
    Args:
        file: Image file (JPEG, PNG, etc.)
        
    Returns:
        ProcessingResponse with extracted event data and optimization metrics
    """
    start_time = datetime.now()
    logger.info(f"🚀 Processing image: {file.filename} ({file.content_type})")
    
    try:
        # Validate file type
        if not file.content_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        # Read image bytes directly
        image_bytes = await file.read()
        logger.debug(f"📦 Image loaded: {len(image_bytes)} bytes")
        
        # Process with smart pipeline
        result = await smart_pipeline.process_image_smart(
            image_bytes=image_bytes,
            user_id="web_interface"
        )
        
        # Convert to response model format
        events = []
        for event_dict in result.get('events', []):
            event = EventData(
                title=event_dict.get('event_title', event_dict.get('title')),
                artists=event_dict.get('artists', []),
                venue=event_dict.get('event_location', event_dict.get('venue')),
                date=event_dict.get('event_date', event_dict.get('date')),
                time=event_dict.get('time', ''),
                language=event_dict.get('language', 'en'),
                confidence=event_dict.get('llm_confidence', event_dict.get('confidence', 0.0))
            )
            events.append(event)
        
        processing_time_seconds = (datetime.now() - start_time).total_seconds()
        
        logger.info(f"✅ Processing completed: {len(events)} events extracted in {processing_time_seconds:.2f}s")
        logger.debug(f"💰 Cost optimization: {result.get('cost_optimization', {})}")
        
        return ProcessingResponse(
            events=events,
            total_posters=result.get('total_posters', 0),
            debug_poster_paths=result.get('debug_poster_paths', []),
            processing_time=processing_time_seconds,
            success=True,
            # Add smart pipeline specific data
            database_record_id=result.get('database_record_id'),
            cost_optimization=result.get('cost_optimization', {}),
            rectangle_detection=result.get('rectangle_detection', {})
        )
            
    except Exception as e:
        processing_time_seconds = (datetime.now() - start_time).total_seconds()
        logger.error(f"❌ Processing failed: {str(e)}")
        
        return ProcessingResponse(
            events=[],
            total_posters=0,
            debug_poster_paths=[],
            processing_time=processing_time_seconds,
            success=False,
            error=str(e)
        )

# Database and Analytics Endpoints

@app.get("/database/analytics")
async def get_database_analytics():
    """Get comprehensive database analytics and statistics."""
    try:
        logger.debug("📊 Generating database analytics for web interface")
        analytics = await unified_database.get_database_analytics()
        return analytics
    except Exception as e:
        logger.error(f"❌ Failed to get database analytics: {e}")
        raise HTTPException(status_code=500, detail=f"Database analytics error: {str(e)}")

@app.get("/pipeline/stats")
async def get_pipeline_statistics():
    """Get smart pipeline cost optimization statistics."""
    try:
        logger.debug("📈 Generating pipeline statistics for web interface")
        stats = await smart_pipeline.get_pipeline_stats()
        return stats
    except Exception as e:
        logger.error(f"❌ Failed to get pipeline stats: {e}")
        raise HTTPException(status_code=500, detail=f"Pipeline stats error: {str(e)}")

@app.get("/database/images")
async def browse_processed_images(limit: int = 50):
    """Browse processed images in the database."""
    try:
        logger.debug(f"🖼️ Browsing processed images (limit: {limit})")
        
        # Get recent processed images
        import aiosqlite
        images = []
        
        async with aiosqlite.connect(unified_database.db_path) as db:
            async with db.execute("""
                SELECT id, sha256_hash, file_path, file_size, has_rectangles, 
                       rectangle_count, rectangle_confidence, posters_detected, 
                       poster_count, llm_attempted, llm_events_found, 
                       processing_complete, created_at, updated_at
                FROM processed_images 
                ORDER BY created_at DESC 
                LIMIT ?
            """, (limit,)) as cursor:
                async for row in cursor:
                    images.append({
                        "id": row[0],
                        "sha256_hash": row[1],
                        "file_path": row[2],
                        "file_size": row[3],
                        "has_rectangles": bool(row[4]),
                        "rectangle_count": row[5],
                        "rectangle_confidence": row[6],
                        "posters_detected": bool(row[7]),
                        "poster_count": row[8],
                        "llm_attempted": bool(row[9]),
                        "llm_events_found": bool(row[10]),
                        "processing_complete": bool(row[11]),
                        "created_at": row[12],
                        "updated_at": row[13]
                    })
        
        return {"images": images}
        
    except Exception as e:
        logger.error(f"❌ Failed to browse images: {e}")
        raise HTTPException(status_code=500, detail=f"Database browse error: {str(e)}")

@app.get("/database/segments")
async def browse_poster_segments(limit: int = 100):
    """Browse all poster segments in the database."""
    try:
        logger.debug(f"🖼️ Browsing poster segments (limit: {limit})")
        
        import aiosqlite
        segments = []
        
        async with aiosqlite.connect(unified_database.db_path) as db:
            async with db.execute("""
                SELECT id, parent_image_id, sha256_hash, phash, segment_index,
                       bbox_coordinates, confidence, quality_score, llm_attempted,
                       llm_confidence, has_event_data, created_at
                FROM poster_segments 
                ORDER BY created_at DESC 
                LIMIT ?
            """, (limit,)) as cursor:
                async for row in cursor:
                    segments.append({
                        "id": row[0],
                        "parent_image_id": row[1],
                        "sha256_hash": row[2],
                        "phash": row[3],
                        "segment_index": row[4],
                        "bbox_coordinates": row[5],
                        "confidence": row[6],
                        "quality_score": row[7],
                        "llm_attempted": bool(row[8]),
                        "llm_confidence": row[9],
                        "has_event_data": bool(row[10]),
                        "created_at": row[11]
                    })
        
        return {"segments": segments}
        
    except Exception as e:
        logger.error(f"❌ Failed to browse segments: {e}")
        raise HTTPException(status_code=500, detail=f"Database browse error: {str(e)}")

@app.get("/database/segments/{image_id}")
async def get_image_segments(image_id: int):
    """Get poster segments for a specific image."""
    try:
        logger.debug(f"🔍 Getting segments for image ID: {image_id}")
        segments = await unified_database.get_poster_segments(image_id)
        
        segments_data = []
        for segment in segments:
            segments_data.append({
                "id": segment.id,
                "parent_image_id": segment.parent_image_id,
                "sha256_hash": segment.sha256_hash,
                "phash": segment.phash,
                "segment_index": segment.segment_index,
                "bbox_coordinates": segment.bbox_coordinates,
                "confidence": segment.confidence,
                "quality_score": segment.quality_score,
                "llm_attempted": segment.llm_attempted,
                "llm_confidence": segment.llm_confidence,
                "has_event_data": segment.has_event_data,
                "created_at": segment.created_at.isoformat()
            })
        
        return {"segments": segments_data}
        
    except Exception as e:
        logger.error(f"❌ Failed to get segments for image {image_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Database query error: {str(e)}")

@app.get("/database/events")
async def browse_extracted_events(limit: int = 50):
    """Browse all extracted events in the database."""
    try:
        logger.debug(f"🎫 Browsing extracted events (limit: {limit})")
        
        import aiosqlite
        events = []
        
        async with aiosqlite.connect(unified_database.db_path) as db:
            async with db.execute("""
                SELECT id, poster_segment_id, event_title, event_date, event_location,
                       event_description, sponsors, contact_info, llm_confidence,
                       field_confidences, extraction_model, extraction_timestamp, created_at
                FROM extracted_events 
                ORDER BY created_at DESC 
                LIMIT ?
            """, (limit,)) as cursor:
                async for row in cursor:
                    events.append({
                        "id": row[0],
                        "poster_segment_id": row[1],
                        "event_title": row[2],
                        "event_date": row[3],
                        "event_location": row[4],
                        "event_description": row[5],
                        "sponsors": row[6],
                        "contact_info": row[7],
                        "llm_confidence": row[8],
                        "field_confidences": row[9],
                        "extraction_model": row[10],
                        "extraction_timestamp": row[11],
                        "created_at": row[12]
                    })
        
        return {"events": events}
        
    except Exception as e:
        logger.error(f"❌ Failed to browse events: {e}")
        raise HTTPException(status_code=500, detail=f"Database browse error: {str(e)}")

@app.get("/database/events/{segment_id}")
async def get_segment_events(segment_id: int):
    """Get extracted events for a specific poster segment."""
    try:
        logger.debug(f"🔍 Getting events for segment ID: {segment_id}")
        events = await unified_database.get_extracted_events_for_segment(segment_id)
        
        events_data = []
        for event in events:
            events_data.append({
                "id": event.id,
                "poster_segment_id": event.poster_segment_id,
                "event_title": event.event_title,
                "event_date": event.event_date,
                "event_location": event.event_location,
                "event_description": event.event_description,
                "sponsors": event.sponsors,
                "contact_info": event.contact_info,
                "llm_confidence": event.llm_confidence,
                "field_confidences": event.field_confidences,
                "extraction_model": event.extraction_model,
                "extraction_timestamp": event.extraction_timestamp.isoformat(),
                "created_at": event.created_at.isoformat()
            })
        
        return {"events": events_data}
        
    except Exception as e:
        logger.error(f"❌ Failed to get events for segment {segment_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Database query error: {str(e)}")

@app.get("/logs")
async def get_recent_logs(limit: int = 100, level: str = "DEBUG"):
    """Get recent application logs for debugging."""
    try:
        # Filter logs by level if specified
        filtered_logs = log_messages
        if level and level != "ALL":
            level_hierarchy = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3}
            min_level = level_hierarchy.get(level.upper(), 0)
            filtered_logs = [
                log for log in log_messages 
                if level_hierarchy.get(log["level"], 0) >= min_level
            ]
        
        # Return recent logs
        recent_logs = filtered_logs[-limit:] if len(filtered_logs) > limit else filtered_logs
        
        return {
            "logs": recent_logs,
            "total_logs": len(log_messages),
            "filtered_logs": len(filtered_logs),
            "returned_logs": len(recent_logs),
            "level_filter": level
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to get logs: {e}")
        raise HTTPException(status_code=500, detail=f"Logs error: {str(e)}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)