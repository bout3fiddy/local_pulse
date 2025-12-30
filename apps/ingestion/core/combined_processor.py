"""
Stage 1 Ingestion Processor - Fast Lane

Purpose:
    Stage 1 of the 3-stage pipeline: embedding extraction via model service,
    duplicate check, QR decode, and storage.
    No vision analysis, no LLM fallback for QR.

Architecture:
    1. Call Model Service for embedding extraction + similarity search
    2. If duplicate: return existing poster info (NOT rejection)
    3. If unique: store file to Supabase Storage, decode QR, persist to DB
    4. Trigger pre-enrichment via Pub/Sub (or skip in LOCAL_MODE)

Key Changes (v2.0):
    - Moved heavy ML (MobileNetV3) to separate model_service
    - Uses Supabase Storage instead of GCS
    - Duplicates return existing poster URL (success) instead of rejection
    - 960-dim embeddings (fits Supabase pgvector limit)
"""

import asyncio
import hashlib
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import aiofiles
import asyncpg
import httpx
import numpy as np
from pgvector.asyncpg import register_vector

from apps.ingestion.core.cost_formatter import CostSummaryFormatter
from apps.ingestion.core.storage import StorageBackendProtocol, get_storage_backend
from apps.ingestion.extractors.qr_decoder import decode_qr_code
from apps.shared.http_client import async_http_client, upload_file_with_auth

logger = logging.getLogger(__name__)

# =============================================================================
# Configuration Constants
# =============================================================================

# Timeouts (configurable via environment variables)
MODEL_SERVICE_TIMEOUT = float(os.getenv("MODEL_SERVICE_TIMEOUT", "60.0"))
PUBSUB_TIMEOUT = float(os.getenv("PUBSUB_TIMEOUT", "2.0"))
MAX_COST_SUMMARY_ROWS = 200
MODEL_SERVICE_UPLOAD_FILENAME = "poster.jpg"
MODEL_SERVICE_CONTENT_TYPE = "image/jpeg"

# Status strings for poster processing states
STATUS_PENDING = "pending"
STATUS_PENDING_PRE_ENRICHMENT = "pending_pre_enrichment"

# Embedding model and region defaults
DEFAULT_EMBEDDING_MODEL = "mobilenet_v3_large"
DEFAULT_REGION = os.getenv("DEFAULT_REGION", "NL")

# Storage path prefixes
ACCEPTED_POSTERS_PREFIX = "accepted"

# Site URL for event links (centralized configuration)
SITE_URL = os.getenv("SITE_URL", "https://www.localpulse.nl")


# =============================================================================
# Pub/Sub Publisher Wrapper (DIP compliance)
# =============================================================================


def publish_to_pubsub(poster_id: str) -> str | None:
    """
    Publish a message to Pub/Sub for enrichment triggering.

    This wrapper encapsulates the Pub/Sub client creation to improve testability
    and follow DIP (can be mocked in tests without importing google.cloud).

    @param poster_id: UUID of poster to enrich
    @return: Message ID if successful, None if failed
    """
    try:
        from google.cloud import pubsub_v1

        project_id = os.getenv("GCP_PROJECT_ID")
        if not project_id:
            logger.error("GCP_PROJECT_ID environment variable not set")
            return None
        topic_name = os.getenv("ENRICHMENT_TOPIC", "poster-enrichment")

        publisher = pubsub_v1.PublisherClient()
        topic_path = publisher.topic_path(project_id, topic_name)

        future = publisher.publish(topic_path, b"", poster_id=poster_id)
        return future.result(timeout=PUBSUB_TIMEOUT)
    except Exception as e:
        # Publishing failures should not block ingestion; best-effort trigger.
        logger.warning(f"Pub/Sub publish failed: {e}")
        return None


@dataclass
class IngestionMetadata:
    """
    Metadata provided by user during upload.

    @param user_provided_urls: List of user-provided website URLs
    @param location_hint: Location hint for venue resolution
    @param extra_context: Additional context about the event
    @param ticketing_url: Ticketing/purchase URL
    @param uploaded_by: Email address of the user who uploaded the poster
    """

    user_provided_urls: list[str] | None = None
    location_hint: str | None = None
    extra_context: str | None = None
    ticketing_url: str | None = None
    uploaded_by: str | None = None


@dataclass
class ProcessingResult:
    """
    Result container for Stage 1 processing pipeline.

    @param accepted: Whether poster was accepted (True for both new AND duplicate)
    @param poster_id: UUID of poster (new or existing)
    @param poster_url: Public URL to poster image
    @param is_duplicate: Whether duplicate detected
    @param duplicate_similarity: Similarity score if duplicate
    @param existing_event_url: URL to existing event page
    @param processing_time: Total processing time
    @param qr_url: Detected QR URL if present
    @param event_title: Event title (None in Stage 1, populated in Stage 2)
    @param venue_name: Venue name (None in Stage 1, populated in Stage 2)
    @param vision_completed: Whether vision analysis completed (always False in Stage 1)
    @param message: Human-readable status message
    """

    accepted: bool
    poster_id: str | None = None
    poster_url: str | None = None
    is_duplicate: bool = False
    duplicate_similarity: float | None = None
    existing_event_url: str | None = None
    processing_time: float = 0.0
    qr_url: str | None = None
    event_title: str | None = None
    venue_name: str | None = None
    vision_completed: bool = False
    message: str = ""


class CombinedProcessor:
    """
    Stage 1 ingestion processor.

    Simplified pipeline: Model Service call → QR decode → store.
    Heavy ML processing is delegated to the model_service.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config,
        storage_backend: StorageBackendProtocol | None = None,
        cost_formatter: CostSummaryFormatter | None = None,
    ):
        """
        Initialize Stage 1 processor.

        @param db_pool: Database connection pool
        @param config: Configuration object
        @param storage_backend: Optional storage backend (uses default if None)
        @param cost_formatter: Optional cost formatter (uses default if None)
        """
        self.db_pool = db_pool
        self.config = config
        self.storage_backend = storage_backend or get_storage_backend()
        self.cost_formatter = cost_formatter or CostSummaryFormatter()

        # Model service URL (required in production, optional in LOCAL_MODE)
        self.model_service_url = os.getenv("MODEL_SERVICE_URL", "")

        # Statistics
        self.stats = {
            "total_processed": 0,
            "accepted": 0,
            "duplicates_found": 0,
            "qr_detected": 0,
        }

        logger.info("Stage 1 processor initialized")
        logger.info(f"   Model Service: {self.model_service_url or 'NOT CONFIGURED'}")
        logger.info(f"   Similarity threshold: {config.similarity_threshold}")
        logger.info("   QR: Via model service (QReader)")

        storage_type = "Local filesystem"
        if os.getenv("SUPABASE_STORAGE_BUCKET"):
            storage_type = "Supabase Storage"
        elif os.getenv("GCS_BUCKET_NAME"):
            storage_type = "GCS"
        logger.info(f"   Storage: {storage_type}")

    async def process_image(
        self, image_path: str, metadata: dict[str, Any] | None = None
    ) -> ProcessingResult:
        """
        Process new poster image through Stage 1 pipeline.

        Pipeline:
        1. Call Model Service for embedding + similarity search
        2. If duplicate: return existing poster info
        3. If unique: store file, decode QR, persist to DB
        4. Trigger pre-enrichment

        @param image_path: Path to poster image file
        @param metadata: Optional dict with user_provided_url, location_hint, etc.
        @return: ProcessingResult with pipeline status
        """
        logger.info(f"Processing image: {image_path}")
        start_time = time.time()

        # Parse metadata
        uploaded_by_value = metadata.get("uploaded_by") if metadata else None
        ingestion_metadata = IngestionMetadata(
            user_provided_urls=metadata.get("user_provided_urls") if metadata else None,
            location_hint=metadata.get("location_hint") if metadata else None,
            extra_context=metadata.get("extra_context") if metadata else None,
            ticketing_url=metadata.get("ticketing_url") if metadata else None,
            uploaded_by=uploaded_by_value,
        )

        if uploaded_by_value:
            logger.info(f"Uploaded by: {uploaded_by_value}")

        # Validate image exists
        if not Path(image_path).exists():
            logger.error(f"Image not found: {image_path}")
            return ProcessingResult(
                accepted=False,
                message=f"Image file not found: {image_path}",
                processing_time=time.time() - start_time,
            )

        try:
            # Step 1: Call Model Service for embedding + similarity search
            logger.info("Step 1: Calling model service for embedding...")
            model_result = await self._call_model_service(image_path)

            if model_result is None:
                return ProcessingResult(
                    accepted=False,
                    message="Model service unavailable",
                    processing_time=time.time() - start_time,
                )

            embedding = np.array(model_result["embedding"], dtype=np.float32)
            similar_posters = model_result.get("similar_posters", [])
            logger.info(f"Embedding extracted ({model_result['processing_time']:.3f}s)")

            # Step 2: Check for duplicates
            if similar_posters:
                # Duplicate found - return existing poster info (NOT rejection)
                best_match = similar_posters[0]
                poster_id = best_match["poster_id"]
                similarity = best_match["similarity"]

                logger.info(f"Duplicate found: poster_id={poster_id}, similarity={similarity:.3f}")

                # Get existing poster's public URL and event URL
                existing_poster_url = await self._get_poster_public_url(poster_id)
                existing_event_url = self._get_event_url(poster_id)

                self.stats["duplicates_found"] += 1
                self.stats["total_processed"] += 1

                return ProcessingResult(
                    accepted=True,  # NOT a rejection - we found the poster
                    poster_id=poster_id,
                    poster_url=existing_poster_url,
                    is_duplicate=True,
                    duplicate_similarity=similarity,
                    existing_event_url=existing_event_url,
                    processing_time=time.time() - start_time,
                    message=f"Duplicate detected (similarity: {similarity:.1%})",
                )

            logger.info("Step 2: Storing poster...")
            embedding_hash = hashlib.md5(embedding.tobytes(), usedforsecurity=False).hexdigest()[:8]
            stored_path = await self._store_poster(image_path, embedding_hash)
            logger.info(f"Stored: {stored_path}")

            # Step 4: QR code detection (via model service)
            logger.info("Step 3: Detecting QR codes...")
            qr_url = await decode_qr_code(image_path, self.model_service_url)
            if qr_url:
                logger.info(f"QR detected: {qr_url}")
                self.stats["qr_detected"] += 1
            else:
                logger.info("No QR code found")

            # Step 5: Store to database
            logger.info("Step 4: Storing to database...")
            poster_id = await self._store_to_database(
                stored_path=stored_path,
                embedding=embedding,
                qr_url=qr_url,
                metadata=ingestion_metadata,
                processing_time=time.time() - start_time,
            )
            logger.info(f"Database stored: poster_id={poster_id}")

            self.stats["accepted"] += 1
            self.stats["total_processed"] += 1

            # Step 6: Trigger enrichment (in LOCAL_MODE, runs synchronously)
            enrichment_success = await self._trigger_enrichment(poster_id)

            if not enrichment_success:
                # Clean up - enrichment failed, don't leave stuck poster
                await self._delete_poster(poster_id)
                return ProcessingResult(
                    accepted=False,
                    message="Enrichment failed - poster not saved",
                    processing_time=time.time() - start_time,
                )

            # Get public URL for the stored poster
            poster_url = stored_path  # Already a public URL if using Supabase Storage

            return ProcessingResult(
                accepted=True,
                poster_id=poster_id,
                poster_url=poster_url,
                is_duplicate=False,
                processing_time=time.time() - start_time,
                qr_url=qr_url,
                message="Poster uploaded successfully",
            )

        except Exception as e:
            logger.error(f"Pipeline failed: {e}", exc_info=True)
            self.stats["total_processed"] += 1
            return ProcessingResult(
                accepted=False,
                message=f"Pipeline error: {str(e)}",
                processing_time=time.time() - start_time,
            )

    async def _call_model_service(self, image_path: str) -> dict | None:
        """
        Call the model service to extract embedding and find similar posters.

        MODEL_SERVICE_URL is required - set it to http://localhost:8082 for local development.

        @param image_path: Path to image file
        @return: Dict with embedding, similar_posters, processing_time
        """
        if not self.model_service_url:
            logger.error(
                "MODEL_SERVICE_URL not configured. "
                "For local development, start model service on port 8082 and set MODEL_SERVICE_URL=http://localhost:8082"
            )
            return None

        try:
            async with aiofiles.open(image_path, "rb") as f:
                content = await f.read()

            async with async_http_client(timeout=MODEL_SERVICE_TIMEOUT) as client:
                response = await upload_file_with_auth(
                    client,
                    f"{self.model_service_url}/embed",
                    content,
                    filename=MODEL_SERVICE_UPLOAD_FILENAME,
                    content_type=MODEL_SERVICE_CONTENT_TYPE,
                    target_url=self.model_service_url,
                )
                response.raise_for_status()
                return response.json()
        except httpx.RequestError as e:
            logger.error(f"Model service request failed: {e}")
            return None
        except httpx.HTTPStatusError as e:
            logger.error(f"Model service returned error: {e.response.status_code}")
            return None

    async def _get_poster_public_url(self, poster_id: str) -> str | None:
        """
        Get public URL for an existing poster's image.

        @param poster_id: UUID of poster
        @return: Public URL to poster image
        """
        async with self.db_pool.acquire() as conn:
            file_path = await conn.fetchval(
                "SELECT file_path FROM posters WHERE poster_id = $1",
                poster_id,
            )

        if not file_path:
            return None

        # If it's already a URL, return as-is
        if file_path.startswith("http"):
            return file_path

        # Otherwise, use storage backend to get public URL
        return self.storage_backend.get_public_url(file_path)

    def _get_event_url(self, poster_id: str) -> str:
        """
        Get event page URL for a poster.

        @param poster_id: UUID of poster
        @return: Event page URL
        """
        return f"{SITE_URL}/event/{poster_id}/"

    async def _store_poster(self, image_path: str, embedding_hash: str) -> str:
        """
        Store poster using configured backend.

        @param image_path: Path to poster image
        @param embedding_hash: Hash for filename
        @return: Stored path/URL
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(image_path).suffix
        filename = f"{timestamp}_{embedding_hash}{file_extension}"
        destination_key = f"{ACCEPTED_POSTERS_PREFIX}/{filename}"

        return await asyncio.to_thread(
            self.storage_backend.store_file,
            str(image_path),
            destination_key,
        )

    async def _store_to_database(
        self,
        stored_path: str,
        embedding: np.ndarray,
        qr_url: str | None,
        metadata: IngestionMetadata,
        processing_time: float,
    ) -> str:
        """
        Store poster to database with Stage 1 metadata.

        @param stored_path: Path/URL to stored poster
        @param embedding: MobileNet embedding (960-dim)
        @param qr_url: QR URL if detected
        @param metadata: User-provided metadata
        @param processing_time: Total processing time
        @return: Created poster_id
        """
        time_interval = timedelta(seconds=processing_time)
        embedding_list = embedding.tolist()
        embedding_bytes = embedding.tobytes()
        text_hash = hashlib.md5(embedding_bytes, usedforsecurity=False).hexdigest()

        async with self.db_pool.acquire() as conn:
            await self._register_vector(conn)

            upsert_query = """
                INSERT INTO posters (
                    text_hash, file_path, processing_date, total_processing_time,
                    vision_model, enrichment_providers, status,
                    embedding_mobilenet, embedding_model, embedding_extracted_at,
                    user_provided_urls, location_hint, extra_context, ticketing_url,
                    region, website_url, uploaded_by
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17)
                ON CONFLICT (text_hash) DO UPDATE SET
                    file_path = EXCLUDED.file_path,
                    embedding_mobilenet = EXCLUDED.embedding_mobilenet,
                    embedding_model = EXCLUDED.embedding_model,
                    embedding_extracted_at = EXCLUDED.embedding_extracted_at,
                    user_provided_urls = EXCLUDED.user_provided_urls,
                    location_hint = EXCLUDED.location_hint,
                    extra_context = EXCLUDED.extra_context,
                    ticketing_url = EXCLUDED.ticketing_url,
                    status = EXCLUDED.status,
                    uploaded_by = COALESCE(EXCLUDED.uploaded_by, posters.uploaded_by),
                    updated_at = NOW()
                RETURNING poster_id
            """

            poster_id = await conn.fetchval(
                upsert_query,
                text_hash,
                stored_path,
                datetime.now(),
                time_interval,
                STATUS_PENDING,
                [],
                STATUS_PENDING_PRE_ENRICHMENT,
                embedding_list,
                DEFAULT_EMBEDDING_MODEL,
                datetime.now(),
                metadata.user_provided_urls,
                metadata.location_hint,
                metadata.extra_context,
                metadata.ticketing_url,
                DEFAULT_REGION,
                qr_url,
                metadata.uploaded_by,
            )

        logger.info(f"Created/updated poster_id={poster_id}")
        return str(poster_id)

    async def _register_vector(self, conn: asyncpg.Connection):
        """Register pgvector type adapter for connection."""
        try:
            vector_schema = await conn.fetchval("""
                SELECT n.nspname
                FROM pg_type t
                JOIN pg_namespace n ON n.oid = t.typnamespace
                WHERE t.typname = 'vector'
                LIMIT 1
            """)

            if vector_schema:
                await register_vector(conn, schema=vector_schema)
            else:
                await register_vector(conn)
        except Exception as e:
            logger.error(f"Failed to register pgvector adapter: {e}")
            raise

    async def _delete_poster(self, poster_id: str) -> None:
        """Delete a poster row from the database (cleanup after failed enrichment)."""
        async with self.db_pool.acquire() as conn:
            await conn.execute("DELETE FROM posters WHERE poster_id = $1", poster_id)
        logger.info(f"Deleted stuck poster: {poster_id}")

    async def _trigger_enrichment(self, poster_id: str) -> bool:
        """
        Trigger enrichment pipeline via appropriate method.

        Uses Pub/Sub when ENRICHMENT_TOPIC is configured (production),
        otherwise runs synchronous enrichment (local development).

        @return: True if enrichment triggered/succeeded, False if failed
        """
        use_pubsub = os.getenv("ENRICHMENT_TOPIC") and os.getenv("GCP_PROJECT_ID")

        if use_pubsub:
            return self._publish_to_pubsub(poster_id)
        return await self._run_sync_enrichment(poster_id)

    async def _run_sync_enrichment(self, poster_id: str) -> bool:
        """
        Run enrichment pipeline synchronously (local development mode).

        Executes pre-enrichment, deep enrichment, and pulse compilation in sequence.

        @return: True if all stages succeeded, False otherwise
        """
        logger.info(f"Running enrichment pipeline for poster {poster_id}")
        try:
            from apps.enrichment.compiler.pulse_compiler import PulseScriptCompiler
            from apps.enrichment.config import load_config
            from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

            enrichment_config = load_config()

            # Stage 2: Pre-enrichment
            pre_processor = PreEnrichmentProcessor(self.db_pool, enrichment_config)
            pre_result = await pre_processor.process(poster_id)

            if not pre_result.success:
                logger.error(f"Pre-enrichment failed: {pre_result.error}")
                return False

            logger.info(f"Pre-enrichment completed ({pre_result.processing_time:.2f}s)")

            # Stage 3 & 4: Deep enrichment + compilation
            return await self._run_deep_enrichment(
                poster_id, enrichment_config, PulseScriptCompiler
            )

        except Exception as e:
            logger.error(f"Failed to run enrichment pipeline: {e}", exc_info=True)
            return False

    async def _run_deep_enrichment(
        self, poster_id: str, enrichment_config, pulse_compiler_class
    ) -> bool:
        """Run deep enrichment and pulse compilation.

        @return: True if succeeded, False otherwise
        """
        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

        try:
            deep_processor = DeepEnrichmentProcessor(self.db_pool, enrichment_config)
            deep_result = await deep_processor.process(poster_id)

            if not deep_result.success:
                logger.error(f"Deep enrichment failed: {deep_result.error}")
                return False

            logger.info(f"Deep enrichment completed ({deep_result.processing_time:.2f}s)")

            # Stage 4: Pulse compilation
            if not await self._run_pulse_compilation(
                poster_id, enrichment_config, pulse_compiler_class
            ):
                return False

            # Log cost summary
            await self._log_cost_summary(poster_id)
            return True

        except Exception as e:
            logger.error(f"Deep enrichment error: {e}", exc_info=True)
            return False

    async def _run_pulse_compilation(
        self, poster_id: str, enrichment_config, pulse_compiler_class
    ) -> bool:
        """Run pulse script compilation (generates search_blob).

        @return: True if succeeded, False otherwise
        """
        try:
            compiler = pulse_compiler_class(self.db_pool, enrichment_config)
            compile_result = await compiler.compile(poster_id)
            if compile_result.success:
                logger.info(f"Pulse compilation completed ({compile_result.processing_time:.2f}s)")
                return True
            logger.error(f"Pulse compilation failed: {compile_result.error}")
            return False
        except Exception as e:
            logger.error(f"Pulse compilation error: {e}", exc_info=True)
            return False

    def _publish_to_pubsub(self, poster_id: str) -> bool:
        """
        Publish enrichment message to Pub/Sub (production mode).

        @param poster_id: UUID of poster to enrich
        @return: True if publish succeeded, False otherwise
        """
        message_id = publish_to_pubsub(poster_id)
        if message_id:
            logger.info(f"Published to Pub/Sub: message_id={message_id}")
            return True
        logger.error(f"Failed to publish to Pub/Sub for poster {poster_id}")
        return False

    def get_stats(self) -> dict:
        """Get processing statistics."""
        return self.stats.copy()

    async def _log_cost_summary(self, poster_id: str) -> None:
        """
        Log a detailed cost breakdown table for a poster's enrichment run.

        @param poster_id: UUID of the poster to summarize costs for
        """
        try:
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT provider, model, operation, tokens_input, tokens_output, cost_usd, stage
                    FROM api_call_metrics
                    WHERE poster_id = $1
                    ORDER BY created_at
                    LIMIT $2
                    """,
                    poster_id,
                    MAX_COST_SUMMARY_ROWS,
                )

            if not rows:
                logger.info(f"💰 No cost data found for poster {poster_id[:8]}")
                return

            lines = self.cost_formatter.format(rows)
            for line in lines:
                logger.info(line)

        except Exception as e:
            # Cost summary logging should not fail the main pipeline.
            logger.warning(f"Failed to log cost summary: {e}")
