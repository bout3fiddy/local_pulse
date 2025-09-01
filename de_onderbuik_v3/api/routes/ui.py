"""UI endpoints for web interface.

@module: ui
@requires: fastapi, jinja2
"""

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
import logging
from typing import Optional, Dict, Any

from ...interfaces.web.security import sanitize_content, sanitize_user_input
from ...interfaces.web.components.helpers import UIHelpers
from ...interfaces.web.components.filters import TemplateFilters
from ...core.config.settings import settings

logger = logging.getLogger(__name__)

# Router setup
router = APIRouter(prefix="", tags=["ui"])

# Template setup
template_dir = Path(__file__).parent.parent.parent / "interfaces" / "web" / "templates"
templates = Jinja2Templates(directory=str(template_dir))

# Register custom filters
TemplateFilters.register_filters(templates.env)


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Main home page with TUI interface.
    
    @param request: FastAPI request
    @type request: Request
    @return: Rendered home page
    @rtype: HTMLResponse
    """
    logger.info("Home page requested from %s", request.client.host)
    
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "title": "De Onderbuik - Event Discovery Terminal",
            "version": "3.0",
            "system_status": "READY"
        }
    )


@router.get("/chat", response_class=HTMLResponse)
async def chat_page(request: Request):
    """Chat interface page.
    
    @param request: FastAPI request
    @type request: Request
    @return: Rendered chat page
    @rtype: HTMLResponse
    """
    return templates.TemplateResponse(
        "chat.html",
        {
            "request": request,
            "title": "Chat Interface - De Onderbuik",
            "session_id": UIHelpers.generate_session_id()
        }
    )


@router.get("/events", response_class=HTMLResponse)
async def events_page(
    request: Request,
    page: int = 1,
    city: Optional[str] = None,
    event_type: Optional[str] = None
):
    """Events listing page with filters.
    
    @param request: FastAPI request
    @type request: Request
    @param page: Page number
    @type page: int
    @param city: City filter
    @type city: Optional[str]
    @param event_type: Event type filter
    @type event_type: Optional[str]
    @return: Rendered events page
    @rtype: HTMLResponse
    """
    # Sanitize inputs
    if city:
        city = sanitize_user_input(city, max_length=50)
    if event_type:
        event_type = sanitize_user_input(event_type, max_length=50)
    
    # Mock events data for now
    events = [
        {
            "id": "evt_001",
            "name": "Underground Jazz Night",
            "date": "2024-02-15",
            "venue": "The Hidden Cellar",
            "city": "Amsterdam",
            "type": "music",
            "price": 15.00
        },
        {
            "id": "evt_002", 
            "name": "Experimental Art Exhibition",
            "date": "2024-02-18",
            "venue": "Warehouse 51",
            "city": "Rotterdam",
            "type": "art",
            "price": 0
        }
    ]
    
    # Filter events
    if city:
        events = [e for e in events if e["city"].lower() == city.lower()]
    if event_type:
        events = [e for e in events if e["type"] == event_type]
    
    # Check if HTMX request
    if UIHelpers.is_htmx_request(request):
        # Return partial for HTMX
        return templates.TemplateResponse(
            "partials/event_list.html",
            {
                "request": request,
                "events": events,
                "page": page
            }
        )
    
    # Return full page
    return templates.TemplateResponse(
        "events.html",
        {
            "request": request,
            "title": "Events - De Onderbuik",
            "events": events,
            "page": page,
            "filters": {
                "city": city,
                "event_type": event_type
            }
        }
    )


@router.get("/upload", response_class=HTMLResponse)
async def upload_page(request: Request):
    """Poster upload page.
    
    @param request: FastAPI request
    @type request: Request
    @return: Rendered upload page
    @rtype: HTMLResponse
    """
    return templates.TemplateResponse(
        "upload.html",
        {
            "request": request,
            "title": "Upload Poster - De Onderbuik",
            "max_file_size": "10MB",
            "allowed_types": ["JPG", "PNG", "GIF", "WEBP"]
        }
    )


@router.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    """About page with system information.
    
    @param request: FastAPI request
    @type request: Request
    @return: Rendered about page
    @rtype: HTMLResponse
    """
    system_info = {
        "version": "3.0",
        "modules": [
            "Event Extraction Engine",
            "Enrichment Pipeline", 
            "Conversation Graph",
            "Multi-Tier Cache System"
        ],
        "status": "OPERATIONAL",
        "uptime": "99.9%"
    }
    
    return templates.TemplateResponse(
        "about.html",
        {
            "request": request,
            "title": "About - De Onderbuik",
            "system_info": system_info
        }
    )


@router.get("/help", response_class=HTMLResponse)
async def help_page(request: Request):
    """Help page with commands and usage.
    
    @param request: FastAPI request
    @type request: Request
    @return: Rendered help page
    @rtype: HTMLResponse
    """
    commands = [
        {"cmd": "help", "desc": "Show this help message"},
        {"cmd": "search <query>", "desc": "Search for events"},
        {"cmd": "upload", "desc": "Upload event poster"},
        {"cmd": "events", "desc": "List all events"},
        {"cmd": "clear", "desc": "Clear chat history"},
        {"cmd": "status", "desc": "Show system status"}
    ]
    
    return templates.TemplateResponse(
        "help.html",
        {
            "request": request,
            "title": "Help - De Onderbuik",
            "commands": commands
        }
    )
