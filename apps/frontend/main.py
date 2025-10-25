"""
De Onderbuik Frontend Web Application.

@summary: FastAPI server for displaying enriched event data from Cloud SQL.
"""

from fastapi import FastAPI, Request, HTTPException
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import logging
from pathlib import Path

from apps.frontend.database import db
from apps.frontend.config import get_settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

settings = get_settings()

# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="Event discovery platform for Utrecht",
    version="1.0.0"
)

# Get directory paths
BASE_DIR = Path(__file__).resolve().parent

# Mount static files
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# Setup templates
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Add custom Jinja filters
def safe_dict(value):
    """Return value if it's a dict, otherwise None"""
    return value if isinstance(value, dict) else None

def format_entity_type(value):
    """Format entity type: visual_artist → Visual Artist"""
    if not value:
        return value
    return value.replace('_', ' ').title()

templates.env.filters['safe_dict'] = safe_dict
templates.env.filters['format_entity_type'] = format_entity_type


@app.on_event("startup")
async def startup_event():
    """
    Initialize database connection on startup.
    
    @raise Exception: If database connection fails
    """
    logger.info(f"🚀 Starting {settings.app_name}...")
    logger.info(f"📊 Database: {settings.database_url}")
    logger.info(f"☁️  GCS Bucket: {settings.gcs_bucket}")
    
    try:
        await db.connect()
        logger.info("✅ Startup complete!")
    except Exception as e:
        logger.error(f"❌ Startup failed: {e}")
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """Close database connection on shutdown."""
    logger.info("🛑 Shutting down...")
    await db.disconnect()
    logger.info("👋 Goodbye!")


@app.get("/", response_class=HTMLResponse)
async def landing_page(request: Request):
    """
    Landing page with all events.
    
    @type request: Request
    @param request: FastAPI request object
    
    @rtype: HTMLResponse
    @return: Rendered landing page HTML
    """
    try:
        events = await db.get_all_events(limit=50)
        
        logger.info(f"📋 Rendering landing page with {len(events)} events")
        
        return templates.TemplateResponse(
            "landing.html.j2",
            {
                "request": request,
                "events": events,
                "site_name": settings.app_name
            }
        )
    except Exception as e:
        logger.error(f"Error rendering landing page: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load events: {str(e)}")


@app.get("/event/{poster_id}", response_class=HTMLResponse)
async def event_page(request: Request, poster_id: str):
    """
    Individual event detail page.
    
    @type request: Request
    @param request: FastAPI request object
    
    @type poster_id: str
    @param poster_id: Poster UUID
    
    @rtype: HTMLResponse
    @return: Rendered event page HTML
    
    @raise HTTPException: 404 if event not found
    """
    try:
        event_detail = await db.get_event_detail(poster_id)
        
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")
        
        logger.info(f"🎫 Rendering event: {event_detail.event.title}")
        logger.info(f"   Performers: {len(event_detail.performers)}")
        logger.info(f"   Venue: {event_detail.venue.name if event_detail.venue else 'None'}")
        
        return templates.TemplateResponse(
            "event_page.html.j2",
            {
                "request": request,
                "poster": event_detail.poster,
                "event": event_detail.event,
                "performers": event_detail.performers,
                "venue": event_detail.venue,
                "poster_url": event_detail.poster_url,
                "vision_context": event_detail.vision_context,
                "site_name": settings.app_name
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error rendering event page for {poster_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load event: {str(e)}")


@app.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    @rtype: dict
    @return: Health status
    """
    return {
        "status": "healthy",
        "service": settings.app_name,
        "database": "connected" if db.pool else "disconnected"
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level="info"
    )

