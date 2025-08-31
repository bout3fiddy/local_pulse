from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from api.routes.router import api_router
from api.routes.prompts import router as prompts_router
from api.settings import api_settings


def create_app() -> FastAPI:
    """Create a FastAPI App for De Onderbuik v2"""

    # Create FastAPI App
    app: FastAPI = FastAPI(
        title=api_settings.title,
        version=api_settings.version,
        description="Universal API for event extraction and enrichment",
        docs_url="/docs" if api_settings.docs_enabled else None,
        redoc_url="/redoc" if api_settings.docs_enabled else None,
        openapi_url="/openapi.json" if api_settings.docs_enabled else None,
    )

    # Add root endpoint
    @app.get("/")
    async def root():
        """Root endpoint for API status."""
        return {
            "message": "De Onderbuik v2 API",
            "version": api_settings.version,
            "status": "running"
        }
    
    # Add main API router
    app.include_router(api_router)
    
    # Add prompts management router
    app.include_router(prompts_router)

    # Add Middlewares
    app.add_middleware(
        CORSMiddleware,
        allow_origins=api_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    return app


# Create FastAPI app
app = create_app()
