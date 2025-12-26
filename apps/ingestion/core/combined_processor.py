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

import hashlib
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import asyncpg
import httpx
import numpy as np
from pgvector.asyncpg import register_vector

from apps.ingestion.core.storage import get_storage_backend
from apps.ingestion.extractors.qr_decoder import decode_qr_code


def _get_identity_token(audience: str) -> Optional[str]:
    """
    Get Google Cloud identity token for service-to-service authentication.

    @param audience: Target service URL (the model service URL)
    @return: Identity token or None if not in Cloud Run
    """
    try:
        import google.auth.transport.requests
        from google.auth import default
        from google.oauth2 import id_token

        # Get credentials and create token
        credentials, _ = default()
        request = google.auth.transport.requests.Request()

        # Fetch ID token for the target audience
        token = id_token.fetch_id_token(request, audience)
        return token
    except Exception as e:
        logger.debug(f"Could not get identity token (expected in local dev): {e}")
        return None


logger = logging.getLogger(__name__)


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

    user_provided_urls: Optional[list[str]] = None
    location_hint: Optional[str] = None
    extra_context: Optional[str] = None
    ticketing_url: Optional[str] = None
    uploaded_by: Optional[str] = None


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
    poster_id: Optional[str] = None
    poster_url: Optional[str] = None
    is_duplicate: bool = False
    duplicate_similarity: Optional[float] = None
    existing_event_url: Optional[str] = None
    processing_time: float = 0.0
    qr_url: Optional[str] = None
    event_title: Optional[str] = None
    venue_name: Optional[str] = None
    vision_completed: bool = False
    message: str = ""


class CombinedProcessor:
    """
    Stage 1 ingestion processor.

    Simplified pipeline: Model Service call → QR decode → store.
    Heavy ML processing is delegated to the model_service.
    """

    def __init__(self, db_pool: asyncpg.Pool, config):
        """
        Initialize Stage 1 processor.

        @param db_pool: Database connection pool
        @param config: Configuration object
        """
        self.db_pool = db_pool
        self.config = config
        self.storage_backend = get_storage_backend()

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
        self, image_path: str, metadata: Optional[dict[str, Any]] = None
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

            # Step 3: Store poster file
            logger.info("Step 2: Storing poster...")
            embedding_hash = hashlib.md5(embedding.tobytes()).hexdigest()[:8]
            stored_path = self._store_poster(image_path, embedding_hash)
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

            # Step 6: Trigger enrichment
            await self._trigger_enrichment_pubsub(poster_id)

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

    async def _call_model_service(self, image_path: str) -> Optional[dict]:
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
            # Get identity token for authenticated Cloud Run service
            headers = {}
            token = _get_identity_token(self.model_service_url)
            if token:
                headers["Authorization"] = f"Bearer {token}"

            async with httpx.AsyncClient(timeout=60.0) as client:
                with open(image_path, "rb") as f:
                    files = {"file": ("poster.jpg", f, "image/jpeg")}
                    response = await client.post(
                        f"{self.model_service_url}/embed",
                        files=files,
                        headers=headers,
                    )
                response.raise_for_status()
                return response.json()
        except httpx.RequestError as e:
            logger.error(f"Model service request failed: {e}")
            return None
        except httpx.HTTPStatusError as e:
            logger.error(f"Model service returned error: {e.response.status_code}")
            return None

    async def _get_poster_public_url(self, poster_id: str) -> Optional[str]:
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
        site_url = os.getenv("SITE_URL", "https://www.localpulse.nl")
        return f"{site_url}/event/{poster_id}/"

    def _store_poster(self, image_path: str, embedding_hash: str) -> str:
        """
        Store poster using configured backend.

        @param image_path: Path to poster image
        @param embedding_hash: Hash for filename
        @return: Stored path/URL
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(image_path).suffix
        filename = f"{timestamp}_{embedding_hash}{file_extension}"
        destination_key = f"accepted/{filename}"

        return self.storage_backend.store_file(str(image_path), destination_key)

    async def _store_to_database(
        self,
        stored_path: str,
        embedding: np.ndarray,
        qr_url: Optional[str],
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
        text_hash = hashlib.md5(embedding_bytes).hexdigest()

        async with self.db_pool.acquire() as conn:
            await self._register_vector(conn)

            # Check if poster with this text_hash already exists
            existing_poster_id = await conn.fetchval(
                "SELECT poster_id FROM posters WHERE text_hash = $1", text_hash
            )

            if existing_poster_id:
                logger.warning(
                    f"Poster with text_hash exists (poster_id={existing_poster_id}), updating..."
                )
                poster_id = existing_poster_id

                await conn.execute(
                    """
                    UPDATE posters SET
                        file_path = $1,
                        embedding_mobilenet = $2,
                        embedding_model = $3,
                        embedding_extracted_at = $4,
                        user_provided_urls = $5,
                        location_hint = $6,
                        extra_context = $7,
                        ticketing_url = $8,
                        status = $9,
                        uploaded_by = COALESCE($10, uploaded_by),
                        updated_at = NOW()
                    WHERE poster_id = $11
                    """,
                    stored_path,
                    embedding_list,
                    "mobilenet_v3_large",
                    datetime.now(),
                    metadata.user_provided_urls,
                    metadata.location_hint,
                    metadata.extra_context,
                    metadata.ticketing_url,
                    "pending_pre_enrichment",
                    metadata.uploaded_by,
                    poster_id,
                )
            else:
                poster_query = """
                    INSERT INTO posters (
                        text_hash, file_path, processing_date, total_processing_time,
                        vision_model, enrichment_providers, status,
                        embedding_mobilenet, embedding_model, embedding_extracted_at,
                        user_provided_urls, location_hint, extra_context, ticketing_url,
                        region, website_url, uploaded_by
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17)
                    RETURNING poster_id
                """

                poster_id = await conn.fetchval(
                    poster_query,
                    text_hash,
                    stored_path,
                    datetime.now(),
                    time_interval,
                    "pending",
                    [],
                    "pending_pre_enrichment",
                    embedding_list,
                    "mobilenet_v3_large",
                    datetime.now(),
                    metadata.user_provided_urls,
                    metadata.location_hint,
                    metadata.extra_context,
                    metadata.ticketing_url,
                    "NL",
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

    async def _trigger_enrichment_pubsub(self, poster_id: str):
        """
        Trigger enrichment pipeline.

        Runs synchronously when not in Cloud Run (no ENRICHMENT_TOPIC set).
        Uses Pub/Sub when ENRICHMENT_TOPIC is configured.
        """
        use_pubsub = os.getenv("ENRICHMENT_TOPIC") and os.getenv("GCP_PROJECT_ID")

        if not use_pubsub:
            logger.info(f"Running enrichment pipeline for poster {poster_id}")
            try:
                from apps.enrichment.compiler.pulse_compiler import PulseScriptCompiler
                from apps.enrichment.config import load_config
                from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
                from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

                enrichment_config = load_config()

                # Stage 2: Pre-enrichment
                pre_processor = PreEnrichmentProcessor(self.db_pool, enrichment_config)
                pre_result = await pre_processor.process(poster_id)

                if pre_result.success:
                    logger.info(f"Pre-enrichment completed ({pre_result.processing_time:.2f}s)")

                    # Stage 3: Deep enrichment
                    try:
                        deep_processor = DeepEnrichmentProcessor(self.db_pool, enrichment_config)
                        deep_result = await deep_processor.process(poster_id)

                        if deep_result.success:
                            logger.info(
                                f"Deep enrichment completed ({deep_result.processing_time:.2f}s)"
                            )

                            # Stage 4: Pulse compilation (generates search_blob)
                            try:
                                compiler = PulseScriptCompiler(self.db_pool, enrichment_config)
                                compile_result = await compiler.compile(poster_id)
                                if compile_result.success:
                                    logger.info(
                                        f"Pulse compilation completed ({compile_result.processing_time:.2f}s)"
                                    )
                                else:
                                    logger.warning(
                                        f"Pulse compilation failed: {compile_result.error}"
                                    )
                            except Exception as e:
                                logger.warning(f"Pulse compilation error: {e}")

                            # Print cost summary
                            await self._log_cost_summary(poster_id)
                    except Exception as e:
                        logger.warning(f"Deep enrichment error: {e}")
                else:
                    logger.warning(f"Pre-enrichment failed: {pre_result.error}")
            except Exception as e:
                logger.error(f"Failed to run enrichment pipeline: {e}")
            return

        try:
            from google.cloud import pubsub_v1

            project_id = os.getenv("GCP_PROJECT_ID", "localpulse-469114")
            topic_name = os.getenv("ENRICHMENT_TOPIC", "poster-enrichment")

            publisher = pubsub_v1.PublisherClient()
            topic_path = publisher.topic_path(project_id, topic_name)

            future = publisher.publish(topic_path, b"", poster_id=poster_id)
            message_id = future.result(timeout=2.0)

            logger.info(f"Published to Pub/Sub: message_id={message_id}")

        except Exception as e:
            logger.warning(f"Pub/Sub trigger failed: {e}")

    def get_stats(self) -> dict:
        """Get processing statistics."""
        return self.stats.copy()

    async def _log_cost_summary(self, poster_id: str) -> None:
        """
        Log a detailed cost breakdown table for a poster's enrichment run.

        Queries api_call_metrics table and formats a comprehensive summary showing:
        - Provider breakdown with call counts
        - Model breakdown for LLM calls with token usage
        - Cost per provider (Google Places shown as $0.00* for free tier)

        @param poster_id: UUID of the poster to summarize costs for
        """
        free_tier_providers = {"google_places", "spotify"}

        try:
            async with self.db_pool.acquire() as conn:
                # Query all API calls for this poster
                rows = await conn.fetch(
                    """
                    SELECT
                        provider,
                        model,
                        operation,
                        tokens_input,
                        tokens_output,
                        cost_usd,
                        stage
                    FROM api_call_metrics
                    WHERE poster_id = $1
                    ORDER BY created_at
                    """,
                    poster_id,
                )

            if not rows:
                logger.info(f"💰 No cost data found for poster {poster_id[:8]}")
                return

            # Aggregate by provider
            provider_stats: dict[str, dict] = {}
            model_stats: dict[str, dict] = {}
            total_cost_actual = 0.0  # What we actually pay (excludes free tier)
            total_cost_potential = 0.0  # What it would cost at paid rates
            total_calls = 0
            total_input_tokens = 0
            total_output_tokens = 0

            for row in rows:
                provider = row["provider"] or "unknown"
                model = row["model"]
                tokens_in = row["tokens_input"] or 0
                tokens_out = row["tokens_output"] or 0
                cost = float(row["cost_usd"] or 0)

                # Aggregate by provider
                if provider not in provider_stats:
                    provider_stats[provider] = {
                        "calls": 0,
                        "cost": 0.0,
                        "tokens_in": 0,
                        "tokens_out": 0,
                    }
                provider_stats[provider]["calls"] += 1
                provider_stats[provider]["cost"] += cost
                provider_stats[provider]["tokens_in"] += tokens_in
                provider_stats[provider]["tokens_out"] += tokens_out

                # Aggregate by model (for LLM providers)
                if model:
                    if model not in model_stats:
                        model_stats[model] = {
                            "calls": 0,
                            "cost": 0.0,
                            "tokens_in": 0,
                            "tokens_out": 0,
                        }
                    model_stats[model]["calls"] += 1
                    model_stats[model]["cost"] += cost
                    model_stats[model]["tokens_in"] += tokens_in
                    model_stats[model]["tokens_out"] += tokens_out

                # Track both actual and potential costs
                total_cost_potential += cost
                if provider not in free_tier_providers:
                    total_cost_actual += cost
                total_calls += 1
                total_input_tokens += tokens_in
                total_output_tokens += tokens_out

            # Build the table
            lines = [
                "",
                "╔════════════════════════════════════════════════════════════════════════════════════════════╗",
                f"║                              COST SUMMARY: {poster_id[:8]}                                      ║",
                "╠════════════════════════════════════════════════════════════════════════════════════════════╣",
            ]

            # Model breakdown first (this is where the real detail is)
            if model_stats:
                lines.append(
                    "║  MODEL BREAKDOWN (LLM Calls)                                                           ║"
                )
                lines.append(
                    "╠════════════════════════════════════════╤═══════╤════════════╤════════════╤════════════╣"
                )
                lines.append(
                    "║ Model                                  │ Calls │  Input Tok │ Output Tok │       Cost ║"
                )
                lines.append(
                    "╠════════════════════════════════════════╪═══════╪════════════╪════════════╪════════════╣"
                )

                for model, stats in sorted(
                    model_stats.items(), key=lambda x: x[1]["cost"], reverse=True
                ):
                    calls = stats["calls"]
                    tokens_in = stats["tokens_in"]
                    tokens_out = stats["tokens_out"]
                    cost = stats["cost"]

                    model_col_width = 38
                    model_display = (
                        model[-model_col_width:] if len(model) > model_col_width else model
                    )

                    lines.append(
                        f"║ {model_display:<{model_col_width}} │ {calls:>5} │ {tokens_in:>10,} │ {tokens_out:>10,} │ ${cost:>9.4f} ║"
                    )

                lines.append(
                    "╠════════════════════════════════════════╧═══════╧════════════╧════════════╧════════════╣"
                )

            # Provider summary
            lines.append(
                "║  PROVIDER SUMMARY                                                                      ║"
            )
            lines.append(
                "╠══════════════════════════╤═══════╤════════════╤════════════╤════════════════════════════╣"
            )
            lines.append(
                "║ Provider                 │ Calls │  Input Tok │ Output Tok │ Cost                       ║"
            )
            lines.append(
                "╠══════════════════════════╪═══════╪════════════╪════════════╪════════════════════════════╣"
            )

            # Sort providers by cost (descending)
            sorted_providers = sorted(
                provider_stats.items(), key=lambda x: x[1]["cost"], reverse=True
            )

            for provider, stats in sorted_providers:
                calls = stats["calls"]
                tokens_in = stats["tokens_in"]
                tokens_out = stats["tokens_out"]
                cost = stats["cost"]

                # Format tokens (show - if no tokens)
                tok_in_str = f"{tokens_in:,}" if tokens_in > 0 else "-"
                tok_out_str = f"{tokens_out:,}" if tokens_out > 0 else "-"

                if provider in free_tier_providers:
                    if cost > 0:
                        cost_str = f"$0.00* (w/o free: ${cost:.4f})"
                    else:
                        cost_str = "$0.00*  (free tier)"
                else:
                    cost_str = f"${cost:.6f}"

                lines.append(
                    f"║ {provider:<24} │ {calls:>5} │ {tok_in_str:>10} │ {tok_out_str:>10} │ {cost_str:<26} ║"
                )

            # Footer with totals
            lines.append(
                "╠══════════════════════════╧═══════╧════════════╧════════════╧════════════════════════════╣"
            )
            total_line = f"TOTAL: {total_calls} calls │ {total_input_tokens:,} input │ {total_output_tokens:,} output │ ${total_cost_actual:.6f}"
            lines.append(f"║ {total_line:<88} ║")
            # Show potential cost if there's a difference (free tier providers have tracked costs)
            if total_cost_potential > total_cost_actual:
                potential_line = f"(without free tier: ${total_cost_potential:.6f})"
                lines.append(f"║ {potential_line:<88} ║")
            lines.append(
                "╠════════════════════════════════════════════════════════════════════════════════════════════╣"
            )
            lines.append(
                "║ * Free at current volume - would cost more at scale (see 'w/o free' for paid rates)      ║"
            )
            lines.append(
                "╚════════════════════════════════════════════════════════════════════════════════════════════╝"
            )

            # Log each line
            for line in lines:
                logger.info(line)

        except Exception as e:
            logger.warning(f"Failed to log cost summary: {e}")
