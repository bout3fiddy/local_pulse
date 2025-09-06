"""
Frontend Application - Minimal v4 App with Frontend Integration

Purpose:
    Minimal working application that serves the frontend interface
    with basic chat functionality and ChromaDB integration.

Critical Components:
    - FastAPI app with frontend routes
    - Static file serving
    - Basic chat endpoint
    - ChromaDB vector store for event search

Navigation Guide:
    1. create_app() - Main application factory
    2. chat_endpoint() - Chat API for frontend
    3. Frontend routes from ui_router

Design Decisions:
    - Minimal dependencies to avoid import issues
    - Direct ChromaDB integration
    - Simple chat without complex workers
    - Trade-off: Functionality vs. reliability

Example Usage:
    uvicorn de_onderbuik_v4.api.frontend_app:app --host 127.0.0.1 --port 8000
"""

import time
import uuid
import logging
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import frontend components
try:
    from ..interfaces.web.routes.ui import router as ui_router
    from ..interfaces.api.routes.sse import router as sse_router
    from ..interfaces.web.middleware.security import SecurityMiddleware
    FRONTEND_AVAILABLE = True
    logger.info("Frontend components imported successfully")
except ImportError as e:
    logger.warning(f"Frontend components not available: {e}")
    FRONTEND_AVAILABLE = False

# Import ChromaDB for data
try:
    from ..core.vector.chromadb_store import ChromaDBVectorStore
    CHROMADB_AVAILABLE = True
    logger.info("ChromaDB vector store available")
except ImportError as e:
    logger.warning(f"ChromaDB not available: {e}")
    CHROMADB_AVAILABLE = False

# Global vector store
vector_store: Optional[ChromaDBVectorStore] = None

def create_app() -> FastAPI:
    """
    Create minimal FastAPI application with frontend.
    
    @return: Configured FastAPI app
    """
    app = FastAPI(
        title="De Onderbuik v4 Frontend",
        description="AI-powered event discovery with chat interface",
        version="4.0.0"
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Add security middleware if available
    if FRONTEND_AVAILABLE:
        app.add_middleware(
            SecurityMiddleware,
            csrf_exempt_paths={"/api/v1/sse/", "/health", "/metrics", "/static/", "/api/v1/chat", "/api/info"},
            rate_limit_requests=100,
            rate_limit_window=60,
            enable_rate_limiting=True
        )
    
    # Include frontend routers if available
    if FRONTEND_AVAILABLE:
        app.include_router(ui_router)
        app.include_router(sse_router)
        
        # Mount static files
        static_dir = Path(__file__).parent.parent / "interfaces" / "web" / "static"
        if static_dir.exists():
            app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
            logger.info(f"Static files mounted from {static_dir}")
        else:
            logger.warning(f"Static directory not found: {static_dir}")
    
    # Initialize ChromaDB if available
    global vector_store
    if CHROMADB_AVAILABLE:
        try:
            vector_store = ChromaDBVectorStore(persist_directory="./chromadb_data")
            logger.info("ChromaDB vector store initialized")
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            vector_store = None
    
    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {
            "status": "healthy",
            "service": "de-onderbuik-v4-frontend",
            "version": "4.0.0",
            "environment": "development",
            "components": {
                "frontend": FRONTEND_AVAILABLE,
                "chromadb": CHROMADB_AVAILABLE and vector_store is not None,
                "static_files": FRONTEND_AVAILABLE
            },
            "timestamp": datetime.now().isoformat()
        }
    
    @app.get("/api/info")
    async def api_info():
        """API information endpoint."""
        return {
            "name": "De Onderbuik v4 Frontend",
            "status": "operational",
            "features": {
                "frontend": FRONTEND_AVAILABLE,
                "chat": FRONTEND_AVAILABLE,
                "sse_streaming": FRONTEND_AVAILABLE,
                "event_search": CHROMADB_AVAILABLE and vector_store is not None
            },
            "endpoints": {
                "chat": "POST /api/v1/chat - Chat with AI",
                "health": "GET /health - System health check",
                "frontend": "GET / - Chat interface"
            }
        }
    
    @app.post("/api/v1/chat")
    async def chat_endpoint(request: Request) -> JSONResponse:
        """
        Simple chat endpoint for frontend interface.
        """
        start_time = time.time()
        correlation_id = str(uuid.uuid4())
        
        try:
            # Handle form data or JSON
            if request.headers.get("content-type", "").startswith("multipart/form-data"):
                form = await request.form()
                message = form.get("message", "")
                context_id = form.get("context_id")
                language = form.get("language", "en")
            else:
                body = await request.json()
                message = body.get("message", "")
                context_id = body.get("context_id")
                language = body.get("language", "en")
            
            if not message:
                raise HTTPException(status_code=400, detail="Message is required")
            
            logger.info(f"Processing chat message: {message[:50]}...")
            
            # Simple response generation
            response_text = generate_simple_response(message)
            
            # Return chat response
            chat_response = {
                "response": response_text,
                "context_id": context_id or str(uuid.uuid4()),
                "cache_hit": False,
                "processing_time_ms": int((time.time() - start_time) * 1000),
                "correlation_id": correlation_id,
                "language": language,
                "mode": "simple_template"
            }
            
            return JSONResponse(content=chat_response)
            
        except HTTPException:
            raise
        except Exception as e:
            logger.exception(f"Chat endpoint error: {e}")
            return JSONResponse(
                status_code=500,
                content={
                    "error": "Sorry, I encountered an error. Please try again.",
                    "correlation_id": correlation_id
                }
            )
    
    # Fallback root endpoint if frontend not available
    if not FRONTEND_AVAILABLE:
        @app.get("/")
        async def root():
            """Fallback root endpoint."""
            return {
                "message": "De Onderbuik v4 Frontend",
                "status": "Frontend components not available",
                "suggestion": "Check that the interfaces directory is properly configured"
            }
    
    logger.info("Application created successfully")
    return app

def generate_simple_response(message: str) -> str:
    """
    Generate simple response based on message content.
    
    @param message: User message
    @return: Response text
    """
    message_lower = message.lower()
    
    # Event search responses (check first, more specific)
    if any(word in message_lower for word in ["event", "concert", "music", "show", "performance", "weekend", "tonight", "happening"]):
        if CHROMADB_AVAILABLE and vector_store:
            try:
                # Try to search ChromaDB
                results = vector_store.search(message, limit=3)
                if results:
                    event_list = []
                    for result in results[:3]:
                        metadata = result.get('metadata', {})
                        title = metadata.get('title', 'Unknown Event')
                        venue = metadata.get('venue', 'Unknown Venue')
                        date = metadata.get('date', 'TBD')
                        price = metadata.get('price', 0)
                        
                        event_info = f"• **{title}** at {venue}"
                        if date != 'TBD':
                            event_info += f" on {date}"
                        if price == 0:
                            event_info += " (Free!)"
                        elif price > 0:
                            event_info += f" (€{price})"
                        
                        event_list.append(event_info)
                    
                    return f"I found these events for you:\n\n" + "\n".join(event_list) + "\n\nWould you like more details about any of these?"
                else:
                    return "I couldn't find specific events matching your request, but Amsterdam has lots of great venues like Paradiso, Melkweg, and Concertgebouw. Try asking about specific types of music or dates!"
            except Exception as e:
                logger.error(f"Search error: {e}")
                return "I'm having trouble searching events right now, but Amsterdam has amazing venues like Paradiso, Melkweg, and Concertgebouw. What type of music or events interest you?"
        else:
            return "I'd love to help you find events! Amsterdam has fantastic venues like Paradiso, Melkweg, Concertgebouw, and many more. What type of events are you interested in?"
    
    # Location/venue responses
    if any(word in message_lower for word in ["where", "venue", "location", "paradiso", "melkweg"]):
        return "Amsterdam has incredible venues! Some favorites include:\n\n• **Paradiso** - Historic church turned concert hall\n• **Melkweg** - Multi-stage venue for all genres\n• **Concertgebouw** - World-famous classical music hall\n• **AFAS Live** - Large arena for major acts\n\nWhat type of venue or music are you looking for?"
    
    # Greeting responses (only for simple greetings without event keywords)
    if any(word in message_lower for word in ["hello", "hi", "hey", "hallo"]) and not any(word in message_lower for word in ["event", "music", "concert", "show"]):
        return "Hello! I'm De Onderbuik, your AI assistant for discovering events in Amsterdam. What kind of events are you looking for?"
    
    # Default helpful response
    return "I'm here to help you discover amazing events in Amsterdam! You can ask me about:\n\n• Concerts and live music\n• Specific venues like Paradiso or Melkweg\n• Events happening tonight, this weekend, or specific dates\n• Free events or events in your price range\n\nWhat sounds interesting to you?"

# Create the app instance
app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
