"""
UI Routes - Template Rendering for Chat Interface

Handles the web interface route for the chat application.
"""

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# Initialize templates
template_dir = Path(__file__).parent.parent / "templates"
templates = Jinja2Templates(directory=str(template_dir))

# Router
router = APIRouter(prefix="", tags=["ui"])


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """
    Main page - Chat Interface.
    
    Serves the chat interface as the main application.
    """
    
    return templates.TemplateResponse("pages/chat.html", {
        "request": request
    })


@router.get("/health", response_class=HTMLResponse)
async def health_check():
    """Simple health check for the UI service."""
    return {"status": "healthy", "service": "web_ui"}