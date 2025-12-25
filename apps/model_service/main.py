"""
Model Service - FastAPI Application

Heavy ML processing service for embedding extraction and similarity search.
Separated from ingestion for independent scaling and faster deploys.

Endpoints:
    POST /embed - Extract embedding and find similar posters
    GET /health - Health check
"""

import logging
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from apps.model_service.config import load_config
from apps.model_service.database import DatabaseManager
from apps.model_service.extractors.mobilenet_extractor import MobileNetExtractor
from apps.shared.sentry_config import init_sentry

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Initialize Sentry for error tracking and performance monitoring
init_sentry(service_name="model-service")

# Global instances
config = load_config()
extractor: Optional[MobileNetExtractor] = None
db_manager: Optional[DatabaseManager] = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Application lifespan manager."""
    global extractor, db_manager

    logger.info("Starting Model Service...")
    logger.info(f"   Model: {config.model_name}")
    logger.info(f"   Embedding dim: {config.embedding_dim}")
    logger.info(f"   Similarity threshold: {config.similarity_threshold}")

    # Initialize extractor (lazy loads model on first use)
    extractor = MobileNetExtractor(model_name=config.model_name)

    # Initialize database
    if config.database_url:
        db_manager = DatabaseManager(config.database_url)
        await db_manager.initialize()
        logger.info("Database initialized")
    else:
        logger.warning("No database URL configured - similarity search disabled")

    yield

    # Cleanup
    if db_manager:
        await db_manager.close()
    logger.info("Model Service stopped")


app = FastAPI(
    title="Local Pulse Model Service",
    description="Embedding extraction and similarity search for poster deduplication",
    version="1.0.0",
    lifespan=lifespan,
)


# Response models
class SimilarPoster(BaseModel):
    """Similar poster result."""

    poster_id: str
    similarity: float
    file_path: Optional[str] = None


class EmbedResponse(BaseModel):
    """Response from /embed endpoint."""

    embedding: list[float]
    similar_posters: list[SimilarPoster]
    processing_time: float
    model_version: str


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    model: str
    database_connected: bool


class QRDecodeResponse(BaseModel):
    """Response from /decode-qr endpoint."""

    url: Optional[str] = None
    success: bool
    processing_time: float


@app.post("/embed", response_model=EmbedResponse)
async def extract_embedding(file: UploadFile = File(...)):  # noqa: B008
    """
    Extract embedding from uploaded image and find similar posters.

    Returns the 960-dim embedding and list of similar posters above threshold.
    """
    start_time = time.time()

    if not extractor:
        raise HTTPException(status_code=503, detail="Model not initialized")

    # Validate file type
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    try:
        # Read image bytes
        image_bytes = await file.read()

        # Extract embedding
        result = extractor.extract_embedding(image_bytes)
        embedding = result.embedding.tolist()

        # Find similar posters
        similar_posters = []
        if db_manager:
            similar = await db_manager.find_similar_posters(
                result.embedding,
                threshold=config.similarity_threshold,
                top_n=config.top_n_similar,
            )
            similar_posters = [
                SimilarPoster(
                    poster_id=p["poster_id"],
                    similarity=p["similarity"],
                    file_path=p["file_path"],
                )
                for p in similar
            ]

        total_time = time.time() - start_time

        return EmbedResponse(
            embedding=embedding,
            similar_posters=similar_posters,
            processing_time=total_time,
            model_version=f"{config.model_name}_v1",
        )

    except Exception as e:
        logger.error(f"Embedding extraction failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}") from e


@app.post("/decode-qr", response_model=QRDecodeResponse)
async def decode_qr(file: UploadFile = File(...)):  # noqa: B008
    """
    Decode QR code from uploaded image using QReader (YOLOv8 + pyzbar).

    Returns decoded URL if found, None otherwise.
    """
    start_time = time.time()

    # Validate file type
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    try:
        import tempfile

        import cv2
        from qreader import QReader

        # Save to temp file (QReader needs file path or numpy array)
        image_bytes = await file.read()

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(image_bytes)
            tmp_path = tmp.name

        try:
            # Load image
            image = cv2.imread(tmp_path)
            if image is None:
                return QRDecodeResponse(
                    url=None,
                    success=False,
                    processing_time=time.time() - start_time,
                )

            # Decode QR code
            qreader = QReader()
            result = qreader.detect_and_decode(image=image)

            url = None
            if result and result[0]:
                url = result[0]
                logger.info(f"✅ QR decoded: {url}")

            return QRDecodeResponse(
                url=url,
                success=True,
                processing_time=time.time() - start_time,
            )
        finally:
            # Cleanup temp file
            import os

            os.unlink(tmp_path)

    except ImportError as e:
        logger.warning(f"QReader import failed: {e}")
        return QRDecodeResponse(
            url=None,
            success=False,
            processing_time=time.time() - start_time,
        )
    except Exception as e:
        logger.error(f"QR decode failed: {e}", exc_info=True)
        return QRDecodeResponse(
            url=None,
            success=False,
            processing_time=time.time() - start_time,
        )


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    db_connected = False
    if db_manager:
        db_connected = await db_manager.health_check()

    return HealthResponse(
        status="healthy",
        version="1.0.0",
        model=config.model_name,
        database_connected=db_connected,
    )


@app.get("/")
async def root():
    """Root endpoint."""
    return {"service": "model-service", "status": "running"}


# Error handlers
@app.exception_handler(Exception)
async def global_exception_handler(_request, exc):
    """Global exception handler."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=config.host, port=config.port)
