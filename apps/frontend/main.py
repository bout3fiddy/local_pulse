"""
Local Pulse Frontend Web Application.

@summary: FastAPI server for displaying enriched event data from Cloud SQL.
"""

from fastapi import FastAPI, Request, HTTPException
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import logging
import hashlib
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
    """
    Return value if it's a dict, otherwise None.
    
    @type value: any
    @param value: Value to check
    
    @rtype: dict or None
    @return: Value if dict, otherwise None
    """
    return value if isinstance(value, dict) else None


def format_entity_type(value):
    """
    Format entity type: visual_artist → Visual Artist.
    
    @type value: str
    @param value: Entity type string
    
    @rtype: str
    @return: Formatted entity type
    """
    if not value:
        return value
    return value.replace('_', ' ').title()


def city_to_color(city):
    """
    Generate a consistent color for a city using hash-based color generation.
    
    Uses MD5 hash to ensure same city always gets same color.
    Returns a color from a curated palette of distinct, readable colors.
    
    @type city: str
    @param city: City name
    
    @rtype: str
    @return: CSS color value (hex or color name)
    """
    if not city:
        return "#64748b"  # Default gray
    
    # Curated palette of distinct, vibrant colors for terminal theme
    color_palette = [
        "#8b5cf6",  # Purple (like music tag)
        "#06b6d4",  # Cyan (like art tag)
        "#10b981",  # Green
        "#f97316",  # Orange
        "#ec4899",  # Pink
        "#eab308",  # Yellow
        "#ef4444",  # Red
        "#3b82f6",  # Blue
        "#14b8a6",  # Teal
        "#f59e0b",  # Amber
        "#8b5cf6",  # Violet
        "#84cc16",  # Lime
    ]
    
    # Generate hash from city name
    hash_value = int(hashlib.md5(city.encode()).hexdigest(), 16)
    
    # Select color from palette based on hash
    color_index = hash_value % len(color_palette)
    return color_palette[color_index]


templates.env.filters['safe_dict'] = safe_dict
templates.env.filters['format_entity_type'] = format_entity_type
templates.env.filters['city_to_color'] = city_to_color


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


@app.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    """
    About page with mission, values, and founder information.
    
    @type request: Request
    @param request: FastAPI request object
    
    @rtype: HTMLResponse
    @return: Rendered about page HTML
    """
    try:
        logger.info("📖 Rendering about page")
        
        return templates.TemplateResponse(
            "about.html.j2",
            {
                "request": request,
                "site_name": settings.app_name
            }
        )
    except Exception as e:
        logger.error(f"Error rendering about page: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load about page: {str(e)}")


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

