"""
Model Service - FastAPI Application

Heavy ML processing service for embedding extraction and similarity search.
Separated from ingestion for independent scaling and faster deploys.

Endpoints:
    POST /embed - Extract embedding and find similar posters
    GET /health - Health check
"""

import asyncio
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

import cv2
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from apps.model_service.config import load_config
from apps.model_service.database import DatabaseManager
from apps.model_service.extractors.mobilenet_extractor import MobileNetExtractor
from apps.shared.fastapi_app import configure_logging, create_app
from apps.shared.image_validator import ImageValidationError, validate_image_upload

# Configure logging with standardized format
configure_logging()
logger = logging.getLogger(__name__)

# Global instances
config = load_config()
extractor: MobileNetExtractor | None = None
db_manager: DatabaseManager | None = None
model_cache_paths: "ModelCachePaths | None" = None

MAX_SIMILAR_RESULTS = 50


@dataclass(frozen=True)
class ModelCachePaths:
    """Resolved model cache directories for runtime downloads."""

    base_dir: str
    torch_home: str
    qr_weights_dir: str
    xdg_cache_home: str


def _configure_model_cache_dirs(base_dir: str) -> ModelCachePaths:
    base_path = Path(base_dir)
    torch_home = base_path / "torch"
    qr_weights_dir = base_path / "qrdet"
    xdg_cache_home = base_path / "xdg"

    for path in (torch_home, qr_weights_dir, xdg_cache_home):
        path.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("TORCH_HOME", str(torch_home))
    os.environ.setdefault("XDG_CACHE_HOME", str(xdg_cache_home))

    return ModelCachePaths(
        base_dir=str(base_path),
        torch_home=str(torch_home),
        qr_weights_dir=str(qr_weights_dir),
        xdg_cache_home=str(xdg_cache_home),
    )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan manager."""
    global extractor, db_manager, model_cache_paths

    logger.info("Starting Model Service...")
    logger.info(f"   Model: {config.model_name}")
    logger.info(f"   Embedding dim: {config.embedding_dim}")
    logger.info(f"   Similarity threshold: {config.similarity_threshold}")

    model_cache_paths = _configure_model_cache_dirs(config.model_cache_dir)
    logger.info("   Model cache dir: %s", model_cache_paths.base_dir)

    # Initialize extractor (lazy loads model on first use)
    extractor = MobileNetExtractor(model_name=config.model_name)

    # Initialize database
    if config.database_url:
        db_manager = DatabaseManager(config.database_url)
        await db_manager.initialize(expected_dim=config.embedding_dim)
        logger.info("Database initialized")
    else:
        logger.warning("No database URL configured - similarity search disabled")

    yield

    # Cleanup
    if db_manager:
        await db_manager.close()
    logger.info("Model Service stopped")


# Create FastAPI app with Sentry and lifespan manager
app = create_app(
    title="Local Pulse Model Service",
    description="Embedding extraction and similarity search for poster deduplication",
    version="1.0.0",
    service_name="model-service",
    lifespan=lifespan,
)


# Response models
class SimilarPoster(BaseModel):
    """Similar poster result."""

    poster_id: str
    similarity: float
    file_path: str | None = None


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

    url: str | None = None
    success: bool
    processing_time: float


def build_qr_response(
    start_time: float,
    url: str | None = None,
    *,
    success: bool,
) -> QRDecodeResponse:
    """
    Build a QR decode response with consistent timing.

    @param start_time: Request start timestamp (time.time())
    @param url: Decoded URL, if any
    @param success: Whether processing succeeded
    @return: QRDecodeResponse with processing time
    """
    return QRDecodeResponse(
        url=url,
        success=success,
        processing_time=time.time() - start_time,
    )


def _log_unexpected_error(message: str) -> None:
    logger.error(message, exc_info=True)


def _raise_http_500(message: str, exc: Exception) -> NoReturn:
    _log_unexpected_error(message)
    raise HTTPException(status_code=500, detail=message) from exc


def _decode_qr_sync(image_bytes: bytes) -> tuple[bool, str | None]:
    import os
    import tempfile

    from qreader import QReader

    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
        tmp.write(image_bytes)
        tmp_path = tmp.name

    try:
        image = cv2.imread(tmp_path)
        if image is None:
            return False, None

        weights_folder: str | None = None
        if model_cache_paths:
            weights_folder = model_cache_paths.qr_weights_dir
            os.makedirs(weights_folder, exist_ok=True)

        qreader = QReader(weights_folder=weights_folder) if weights_folder else QReader()
        result = qreader.detect_and_decode(image=image)

        url = result[0] if result and result[0] else None
        return True, url
    finally:
        os.unlink(tmp_path)


async def read_image_upload(file: UploadFile) -> bytes:
    """
    Validate and read uploaded image bytes.

    Uses the shared upload validator (validate_image_upload) for filename
    sanitization, extension allowlist, size limits, and Pillow-based content verification.

    @param file: Uploaded file
    @return: Raw image bytes
    @raises HTTPException: If validation fails
    """
    try:
        _suffix, content = await validate_image_upload(file)
    except ImageValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return content


@app.post("/embed", response_model=EmbedResponse)
async def extract_embedding(
    file: UploadFile = File(...),  # noqa: B008
    min_similarity: float | None = Query(None, ge=0.0, le=1.0),
    top_n: int | None = Query(None, ge=1, le=MAX_SIMILAR_RESULTS),
) -> EmbedResponse:
    """
    Extract embedding from uploaded image and find similar posters.

    Returns the 960-dim embedding and list of similar posters above threshold.
    """
    start_time = time.time()

    if not extractor:
        raise HTTPException(status_code=503, detail="Model not initialized")

    try:
        image_bytes = await read_image_upload(file)

        # Extract embedding
        result = await asyncio.to_thread(extractor.extract_embedding, image_bytes)
        embedding = result.embedding.tolist()

        # Find similar posters
        similar_posters = []
        if db_manager:
            similarity_threshold = (
                min_similarity if min_similarity is not None else config.similarity_threshold
            )
            top_n_similar = top_n if top_n is not None else config.top_n_similar
            similar = await db_manager.find_similar_posters(
                result.embedding,
                threshold=similarity_threshold,
                top_n=top_n_similar,
                expected_dim=config.embedding_dim,
                embedding_model=config.model_name,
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

    except HTTPException:
        raise
    except Exception as e:
        _raise_http_500(f"Extraction failed: {e}", e)


@app.post("/decode-qr", response_model=QRDecodeResponse)
async def decode_qr(file: UploadFile = File(...)) -> QRDecodeResponse:  # noqa: B008
    """
    Decode QR code from uploaded image using QReader (YOLOv8 + pyzbar).

    Returns decoded URL if found, None otherwise.
    """
    start_time = time.time()

    image_bytes = await read_image_upload(file)

    success, url = await asyncio.to_thread(_decode_qr_sync, image_bytes)
    if url:
        logger.info(f"QR decoded: {url}")

    return build_qr_response(start_time, url=url, success=success)


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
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
async def root() -> dict[str, str]:
    """Root endpoint."""
    return {"service": "model-service", "status": "running"}


# Error handlers
@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Global exception handler."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=config.host, port=config.port)
