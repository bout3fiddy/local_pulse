"""
Pre-Enrichment Processor - Stage 2 of the 3-Stage Pipeline

Purpose:
    Builds the "Preview Card" data - enough info for users to decide "I want to go".
    This stage produces 80% of user value: Title, Date, Venue, Price, Description.

    Key outputs:
    - Context Doc (from website scraping)
    - Vision analysis (with Context Doc enhancement)
    - Venue resolution (via Google Places)
    - Preview Card data (NO entity descriptions - that's Stage 3)

Architecture:
    1. Load poster metadata (user_url, qr_url, location_hint, extra_context)
    2. Build Context Doc from websites (user URL + QR URL)
    3. Run vision analysis with Context Doc in prompt
    4. Infer location dynamically (NO hardcoded city lists)
    5. Resolve venue via Google Places
    6. Store results to vision_analysis table
    7. Update status to 'pending_deep_enrichment'

Design Decisions:
    - NO entity descriptions (Stage 3 responsibility)
    - NO hardcoded location lists (dynamic inference only)
    - Reuses proven vision prompt from git commit a41e6bb
    - Context Doc enhances vision accuracy
    - Venue resolution uses dynamic location hints
"""

import json
import logging
import os
import re
import time
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional

import asyncpg
from dateutil import parser as dateutil_parser

from apps.enrichment.config import WorkerConfig
from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.enrichment.prompts.vision_prompt import build_vision_prompt
from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_website
from apps.enrichment.utils.cost_calculator import get_global_cost_tracker
from apps.enrichment.utils.pricing_utils import normalize_pricing
from apps.shared.constants import (
    MAX_CITY_NAME_LENGTH,
    MIN_CITY_NAME_LENGTH,
    MIN_HANDLE_DOMAIN_LENGTH,
    MIN_LIST_DISPLAY_LIMIT,
    MIN_WORD_LENGTH,
)
from apps.shared.entity_types import EntityType
from apps.shared.image_ingestor import ImageIngestor

logger = logging.getLogger(__name__)


def normalize_event_date_to_next_occurrence(
    event_datetime: datetime, reference_date: date = None
) -> datetime:
    """
    Normalize an event date to its NEXT occurrence from the reference date.

    CRITICAL: If the LLM extracted a future date (date is >= reference_date),
    trust the LLM's year extraction and return it as-is. Only normalize dates
    that are clearly in the past.

    This function fixes LLM year inference errors for dates without explicit years,
    but respects LLM-extracted future years when they make sense.

    Logic:
    - If extracted date is in the future (>= reference_date): trust LLM, return as-is
    - If extracted date is in the past (< reference_date): normalize to next occurrence

    Examples (reference = Dec 12, 2025):
    - Dec 18, 2026 → Dec 18, 2026 (future date, trust LLM)
    - Jan 23, 2026 → Jan 23, 2026 (future date, trust LLM)
    - Dec 5, 2025 → Dec 5, 2026 (past date, normalize to next occurrence)
    - Jan 2, 2025 → Jan 2, 2026 (past date, normalize to next occurrence)

    @param event_datetime: The datetime extracted from vision analysis
    @type event_datetime: datetime
    @param reference_date: The reference date (defaults to today in UTC)
    @type reference_date: date
    @return: Datetime adjusted to next occurrence (if past) or as-is (if future)
    @rtype: datetime
    """
    from datetime import date, datetime, timezone

    # Use UTC as reference to avoid locale-specific assumptions
    # The event_datetime should already have correct timezone from LLM extraction
    if reference_date is None:
        reference_date = datetime.now(timezone.utc).date()

    # Preserve the event's original timezone if present, otherwise assume UTC
    if event_datetime.tzinfo is None:
        event_datetime = event_datetime.replace(tzinfo=timezone.utc)

    # Work with the event datetime in its original timezone
    event_datetime_local = event_datetime
    event_date = event_datetime_local.date()

    # If the extracted date is in the future, trust the LLM's year extraction
    if event_date >= reference_date:
        logger.debug(
            f"📅 Date {event_date} → keeping year {event_datetime_local.year} "
            f"(LLM extracted future date, ref: {reference_date})"
        )
        return event_datetime_local  # Return as-is, don't normalize

    # Date is in the past - normalize to next occurrence
    # Extract month, day, and time from the event
    month = event_datetime_local.month
    day = event_datetime_local.day
    time_part = event_datetime_local.time()

    # Try this year first
    try:
        this_year_date = date(reference_date.year, month, day)
    except ValueError:
        # Handle Feb 29 on non-leap years
        this_year_date = date(reference_date.year, month, 28)

    if this_year_date >= reference_date:
        # This year's occurrence is still in the future (or today)
        target_year = reference_date.year
        logger.debug(
            f"📅 Date {event_date} → {month}/{day}/{target_year} "
            f"(normalized to next occurrence this year, ref: {reference_date})"
        )
    else:
        # This year's occurrence has passed, use next year
        target_year = reference_date.year + 1
        logger.info(
            f"📅 Date {event_date} → {month}/{day}/{target_year} "
            f"(normalized to next occurrence next year, ref: {reference_date})"
        )

    # Build the corrected datetime preserving the original timezone
    try:
        corrected_date = date(target_year, month, day)
    except ValueError:
        # Handle Feb 29 on non-leap years
        corrected_date = date(target_year, month, 28)

    corrected_datetime = datetime.combine(
        corrected_date,
        time_part,
        tzinfo=event_datetime_local.tzinfo,  # Preserve original timezone
    )

    return corrected_datetime


@dataclass
class PreEnrichmentResult:
    """
    Result container for Stage 2 pre-enrichment processing.

    @param success: Whether processing succeeded
    @param poster_id: UUID of processed poster
    @param vision_result: Extracted vision data
    @param venue_data: Resolved venue data from Google Places
    @param context_doc: Synthesized context document
    @param processing_time: Total processing time in seconds
    """

    success: bool
    poster_id: str
    vision_result: Optional[dict[str, Any]] = None
    venue_data: Optional[dict[str, Any]] = None
    context_doc: str = ""
    processing_time: float = 0.0
    error: Optional[str] = None


class PreEnrichmentProcessor:
    """
    Stage 2 Pre-Enrichment Processor.

    Builds Preview Card data from poster: Context Doc, Vision Analysis, Venue Resolution.
    """

    def __init__(self, db_pool: asyncpg.Pool, config: WorkerConfig):
        """
        Initialize pre-enrichment processor.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        """
        self.db_pool = db_pool
        self.config = config

        # Initialize components
        self.image_ingestor = ImageIngestor(
            api_key=config.openrouter_api_key, model=config.multimodal_model
        )

        self.openrouter_client = OpenRouterClient(
            api_key=config.openrouter_api_key, model=config.multimodal_model
        )

        # Google Places extractor (always used for venue resolution in Stage 2)
        self.places_extractor = None
        if config.google_places_api_key:
            try:
                self.places_extractor = GooglePlacesExtractor(api_key=config.google_places_api_key)
            except Exception as e:
                # SAFE TO CONTINUE: Google Places is optional - venue resolution will be skipped
                # but pre-enrichment can still succeed with vision analysis and context doc.
                # Don't re-raise - processor will work without Google Places.
                logger.warning(f"Google Places not available: {e}")

        logger.info("🚀 Pre-Enrichment Processor initialized")
        logger.info(f"   Vision model: {config.multimodal_model}")
        logger.info(f"   Google Places: {'✅' if self.places_extractor else '❌'}")

    async def process(self, poster_id: str, *, force: bool = False) -> PreEnrichmentResult:
        """
        Process poster through Stage 2 Pre-Enrichment.

        @param poster_id: UUID of poster to process
        @type poster_id: str
        @param force: If True, force re-enrichment even if data exists (for consistency with Stage 3)
        @type force: bool
        @return: PreEnrichmentResult with processing status
        @rtype: PreEnrichmentResult
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())
        stage = "pre_enrichment"
        if force:
            logger.info(
                f"📸 Starting pre-enrichment (FORCE MODE) for poster_id={poster_id}, run_id={run_id}"
            )
        else:
            logger.info(f"📸 Starting pre-enrichment for poster_id={poster_id}, run_id={run_id}")

        try:
            # Step 1: Load poster metadata
            metadata = await self._load_poster_metadata(poster_id)
            if not metadata:
                return PreEnrichmentResult(
                    success=False,
                    poster_id=poster_id,
                    error="Poster not found",
                    processing_time=time.time() - start_time,
                )

            logger.info(f"   File: {metadata['file_path']}")
            user_urls = metadata.get("user_provided_urls")
            if user_urls:
                # Flatten nested lists if needed (handle both list of strings and list of lists)
                flat_urls = []
                for url in user_urls:
                    if isinstance(url, list):
                        flat_urls.extend(url)
                    else:
                        flat_urls.append(str(url))
                logger.info(f"   User URLs ({len(flat_urls)}): {', '.join(flat_urls)}")
                # Ensure user_urls is a flat list for downstream processing
                user_urls = flat_urls
            else:
                logger.info("   User URLs: None")
            logger.info(f"   QR URL: {metadata.get('website_url', 'None')}")
            logger.info(f"   Location hint: {metadata.get('location_hint', 'None')}")

            # Step 2: Scrape website content from URLs
            logger.info("🌐 Step 2: Scraping website content...")
            scraped_content = await self._scrape_website_content(
                user_urls=user_urls,
                qr_url=metadata.get("website_url"),
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            logger.info(f"✅ Scraped content: {len(scraped_content)} characters")

            # Step 3: Fetch existing event types for dynamic prompt injection
            logger.info("📋 Step 3a: Fetching existing event types...")
            existing_event_types = await self._get_existing_event_types()
            logger.info(
                f"   Found {len(existing_event_types)} existing event types: {', '.join(existing_event_types[:MIN_LIST_DISPLAY_LIMIT])}{'...' if len(existing_event_types) > MIN_LIST_DISPLAY_LIMIT else ''}"
            )

            # Step 3: Run vision analysis with scraped content
            logger.info("👁️  Step 3: Running vision analysis...")
            vision_result = await self._run_vision_analysis(
                image_path=metadata["file_path"],
                context_doc=scraped_content,  # Pass scraped content to help vision
                location_hint=metadata.get("location_hint"),
                extra_context=metadata.get("extra_context"),
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
                existing_event_types=existing_event_types,
            )

            if not vision_result:
                return PreEnrichmentResult(
                    success=False,
                    poster_id=poster_id,
                    error="Vision analysis failed",
                    processing_time=time.time() - start_time,
                )

            # Step 3c: Check content moderation
            logger.info("🛡️  Step 3c: Checking content moderation...")
            moderation = vision_result.get("moderation", {})
            is_safe = moderation.get("is_safe", True)
            rejection_reason = moderation.get("rejection_reason", "")
            rejection_details = moderation.get("rejection_details", "")

            if not is_safe:
                logger.warning(f"❌ Poster rejected: {rejection_reason} - {rejection_details}")
                # Store rejection info and update status
                await self._handle_rejected_poster(
                    poster_id=poster_id,
                    vision_result=vision_result,
                    rejection_reason=rejection_reason,
                    rejection_details=rejection_details,
                    processing_time=time.time() - start_time,
                )
                return PreEnrichmentResult(
                    success=False,
                    poster_id=poster_id,
                    error=f"Poster rejected: {rejection_reason}",
                    processing_time=time.time() - start_time,
                )

            logger.info("✅ Content moderation passed")
            logger.info(
                f"✅ Vision analysis complete: {len(vision_result.get('entities', []))} entities, {len(vision_result.get('events', []))} events"
            )

            # Step 3b: Build comprehensive Context Document
            logger.info("📋 Step 3b: Building comprehensive Context Document...")
            from apps.enrichment.context.context_document import build_context_document

            context_doc = build_context_document(
                poster_text=vision_result.get("poster_text", ""),
                vision_result=vision_result,
                vision_context=vision_result.get("vision_context", {}),
                events=vision_result.get("events", []),
                entities=vision_result.get("entities", []),
                scraped_content=scraped_content,
                user_provided_urls=metadata.get("user_provided_urls"),
                location_hint=metadata.get("location_hint"),
                extra_context=metadata.get("extra_context"),
            )
            logger.info(f"✅ Context Document built: {len(context_doc)} characters")

            # Step 4: Infer location dynamically (NO hardcoded lists)
            location_hint = metadata.get("location_hint")
            if not location_hint:
                poster_text = vision_result.get("poster_text", "")
                location_hint = self._infer_location_from_text(poster_text)
                if location_hint:
                    logger.info(f"📍 Inferred location: {location_hint}")

            # Step 5: Resolve venue via Google Places with fallback
            venue_data = None
            all_venue_entities = [
                e
                for e in vision_result.get("entities", [])
                if EntityType.normalize(e.get("entity_type", "")).is_venue
            ]
            venue_entity = self._find_venue_entity(
                vision_result.get("entities", []),
                location_hint,
                poster_text=vision_result.get("poster_text", ""),
            )

            # Fallback: If no venue entity found, try extracting from Instagram handles or URLs
            if not venue_entity:
                venue_entity = self._extract_venue_from_fallbacks(
                    poster_text=vision_result.get("poster_text", ""),
                    user_urls=metadata.get("user_provided_urls"),
                    website_url=metadata.get("website_url"),
                    location_hint=location_hint,
                )
                if venue_entity:
                    logger.info(f"🔄 Fallback venue extraction: {venue_entity['name']}")
                    # Add to all_venue_entities for consistency
                    all_venue_entities.append(venue_entity)

            if venue_entity and self.places_extractor:
                logger.info(f"🏢 Step 5: Resolving venue: {venue_entity['name']}")
                venue_data = await self._resolve_venue_with_fallback(
                    all_venue_entities,
                    location_hint,
                    vision_result.get("poster_text", ""),
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )
                if venue_data:
                    logger.info(f"✅ Venue resolved: {venue_data.get('name', 'Unknown')}")
                else:
                    logger.warning("⚠️  Venue resolution failed")
            elif venue_entity and not self.places_extractor:
                logger.warning("⚠️  Google Places not configured - skipping venue resolution")

            # Store venue to entities table for frontend queries
            # IMPORTANT: Store venue entity even if Google Places fails
            # This ensures the frontend can still display venue name
            if venue_entity:
                await self._store_venue_entity(poster_id, venue_entity, venue_data)

            # Step 6: Calculate processing time before storing
            processing_time = time.time() - start_time

            # Step 7: Store results
            logger.info("💾 Step 7: Storing results...")
            await self._store_results(
                poster_id=poster_id,
                vision_result=vision_result,
                venue_data=venue_data,
                context_doc=context_doc,
                processing_time=processing_time,
            )

            # Step 7b: Store events from vision_analysis to events table
            logger.info("💾 Step 7b: Storing events to events table...")
            await self._store_events_from_vision(poster_id, vision_result.get("events", []))

            # Step 7c: Link events to series if detected
            logger.info("🔗 Step 7c: Linking events to series...")
            # Get venue entity from stored entities (venue was stored earlier)
            stored_venue_entity = None
            if venue_entity:
                stored_venue_entity = venue_entity
            await self._link_events_to_series(
                poster_id, vision_result.get("events", []), stored_venue_entity
            )

            # Step 8: Register new event type if created
            vision_context = vision_result.get("vision_context", {})
            event_type = vision_context.get("event_type")
            if event_type:
                await self._register_event_type(event_type)

            # Step 9: Update status to 'enriched' (Stage 2 produces 80% value - preview card ready)
            # Stage 3 (deep enrichment) is optional polish - can run later without blocking frontend
            await self._update_poster_status(poster_id, "enriched")

            # Step 9: Flush cost metrics to database
            logger.info("💰 Step 9: Flushing cost metrics to database...")
            try:
                cost_tracker = get_global_cost_tracker()
                async with self.db_pool.acquire() as conn:
                    await cost_tracker.flush_to_db(poster_id, run_id, stage, conn)
                logger.info("✅ Cost metrics flushed to database")
            except Exception as e:
                # SAFE TO CONTINUE: Cost tracking failure shouldn't block enrichment
                logger.error(f"⚠️  Failed to flush cost metrics: {e}", exc_info=True)

            logger.info(f"✅ Pre-enrichment complete: {processing_time:.2f}s")

            return PreEnrichmentResult(
                success=True,
                poster_id=poster_id,
                vision_result=vision_result,
                venue_data=venue_data,
                context_doc=context_doc,
                processing_time=processing_time,
            )

        except Exception as e:
            logger.error(f"❌ Pre-enrichment failed: {e}", exc_info=True)
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error=str(e),
                processing_time=time.time() - start_time,
            )

    async def _load_poster_metadata(self, poster_id: str) -> Optional[dict[str, Any]]:
        """
        Load poster metadata from database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Poster metadata dict or None if not found
        @rtype: Optional[Dict[str, Any]]
        """
        query = """
            SELECT
                poster_id,
                file_path,
                website_url,
                status,
                user_provided_urls,
                location_hint,
                extra_context,
                ticketing_url
            FROM posters
            WHERE poster_id = $1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row:
            return None

        return dict(row)

    async def _scrape_website_content(
        self,
        user_urls: Optional[list[str]],
        qr_url: Optional[str],
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> str:
        """
        Scrape and synthesize website content from available URLs.

        Scrapes all user-provided URLs and QR-detected URL, synthesizes into content.
        This content is later combined with vision analysis to build the
        comprehensive Context Document.

        @param user_urls: List of user-provided website URLs
        @type user_urls: Optional[List[str]]
        @param qr_url: QR-detected website URL
        @type qr_url: Optional[str]
        @return: Synthesized website content
        @rtype: str
        """
        parts = []
        scraped_urls = set()

        # Scrape all user-provided URLs
        if user_urls:
            for i, url in enumerate(user_urls):
                if not url or not url.strip():
                    continue
                url = url.strip()
                logger.info(f"   Scraping user URL [{i + 1}/{len(user_urls)}]: {url}")
                try:
                    content = await scrape_and_synthesize_website(
                        url=url,
                        poster_text="",  # Not available yet
                        vision_context={},
                        api_key=self.config.openrouter_api_key,
                        model=self.config.multimodal_model,
                        poster_id=poster_id,
                        run_id=run_id,
                        stage=stage,
                    )
                    if content:
                        parts.append(f"FROM USER URL ({url}):\n{content}")
                        logger.info(f"   ✅ Scraped {len(content)} characters")
                        scraped_urls.add(url.lower())
                except Exception as e:
                    # SAFE TO CONTINUE: Website scraping is optional - context doc can be built
                    # from other URLs or poster text alone. Log and continue without this URL content.
                    logger.warning(f"   ⚠️  Failed to scrape user URL {url}: {e}")
                    # Don't re-raise - continue building context doc from other sources

        # Scrape QR-detected URL (if different from any user URL)
        if qr_url:
            qr_url_lower = qr_url.lower()
            if qr_url_lower not in scraped_urls:
                logger.info(f"   Scraping QR URL: {qr_url}")
                try:
                    content = await scrape_and_synthesize_website(
                        url=qr_url,
                        poster_text="",
                        vision_context={},
                        api_key=self.config.openrouter_api_key,
                        model=self.config.multimodal_model,
                        poster_id=poster_id,
                        run_id=run_id,
                        stage=stage,
                    )
                    if content:
                        parts.append(f"FROM QR CODE:\n{content}")
                        logger.info(f"   ✅ Scraped {len(content)} characters")
                except Exception as e:
                    # SAFE TO CONTINUE: QR URL scraping is optional - context doc can be built
                    # from user URLs or poster text alone. Log and continue without QR URL content.
                    logger.warning(f"   ⚠️  Failed to scrape QR URL: {e}")
                    # Don't re-raise - continue building context doc from other sources

        return "\n\n".join(parts)

    async def _run_vision_analysis(
        self,
        image_path: str,
        context_doc: str,
        location_hint: Optional[str],
        extra_context: Optional[str],
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        existing_event_types: Optional[list[str]] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Run vision analysis with Context Doc enhancement.

        Uses proven vision prompt from git commit a41e6bb, enhanced with Context Doc.

        @param image_path: Path to poster image
        @type image_path: str
        @param context_doc: Synthesized context from websites
        @type context_doc: str
        @param location_hint: User-provided location hint
        @type location_hint: Optional[str]
        @param extra_context: Additional user-provided context
        @type extra_context: Optional[str]
        @return: Vision analysis result dict or None if failed
        @rtype: Optional[Dict[str, Any]]
        """
        # Build prompt with Context Doc injection and dynamic event types
        from datetime import datetime

        prompt = build_vision_prompt(
            context_doc=context_doc,
            location_hint=location_hint or "",
            extra_context=extra_context or "",
            current_date=datetime.now().strftime(
                "%A, %B %d, %Y"
            ),  # e.g., "Wednesday, December 10, 2025"
            existing_event_types=existing_event_types or [],
        )

        # Run multimodal vision analysis
        try:
            # Use ImageIngestor for multimodal analysis
            vision_start = time.time()

            # Handle GCS paths - convert to public URL (bucket should be public)
            if image_path.startswith("gs://"):
                # Convert GCS URI to public HTTPS URL
                # Format: gs://bucket-name/path/to/file -> https://storage.googleapis.com/bucket-name/path/to/file
                gcs_url = image_path.replace("gs://", "https://storage.googleapis.com/")
                logger.info(f"Converting GCS URI to public URL: {gcs_url}")
                image_path = gcs_url
            elif not os.path.exists(image_path) and not image_path.startswith("http"):
                # Only check file existence for local paths (not URLs)
                logger.error(f"Image file not found: {image_path}")
                return None

            response = self.image_ingestor.ingest_and_extract(
                image_path,
                custom_prompt=prompt,
                max_tokens=4096,
                temperature=0.1,
                display_progress=False,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            # Parse JSON response
            vision_json = self._parse_vision_response(response)
            vision_time = time.time() - vision_start

            logger.info(f"   Vision analysis took {vision_time:.2f}s")

            return vision_json

        except Exception as e:
            # CRITICAL FAILURE: Vision analysis is required for pre-enrichment
            # Return None to signal failure - caller will handle appropriately
            logger.error(f"Vision analysis failed: {e}", exc_info=True)
            raise  # Re-raise to fail fast - vision analysis is critical

    async def _download_gcs_image(self, gcs_uri: str) -> str:
        """
        Download image from GCS to temporary file.

        @param gcs_uri: GCS URI (gs://bucket/path)
        @type gcs_uri: str
        @return: Path to temporary file
        @rtype: str
        @raises: Exception if download fails
        """
        import tempfile

        from google.cloud import storage

        # Parse GCS URI
        if not gcs_uri.startswith("gs://"):
            raise ValueError(f"Invalid GCS URI: {gcs_uri}")

        parts = gcs_uri.replace("gs://", "").split("/", 1)
        bucket_name = parts[0]
        blob_path = parts[1] if len(parts) > 1 else ""

        logger.info(f"Downloading from GCS: {bucket_name}/{blob_path}")

        # Download to temp file
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_path)

        if not blob.exists():
            raise FileNotFoundError(f"GCS blob does not exist: {gcs_uri}")

        # Create temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as temp_file:
            blob.download_to_filename(temp_file.name)
            temp_file_path = temp_file.name

        logger.info(f"✅ Downloaded to temp file: {temp_file_path}")
        return temp_file_path

    def _parse_vision_response(self, response: str) -> dict[str, Any]:
        """
        Parse vision analysis JSON response.

        Handles JSON extraction from potentially markdown-wrapped responses.

        @param response: Raw vision analysis response
        @type response: str
        @return: Parsed vision result dict
        @rtype: Dict[str, Any]
        """
        # Try to extract JSON from response
        # Handle markdown code blocks
        json_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", response, re.DOTALL)
        if json_match:
            response = json_match.group(1)
        else:
            # Try to find JSON object directly
            json_match = re.search(r"\{.*\}", response, re.DOTALL)
            if json_match:
                response = json_match.group(0)

        try:
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse vision JSON: {e}")
            logger.debug(f"Response: {response[:500]}")
            raise

    def _infer_location_from_text(self, _poster_text: str) -> Optional[str]:
        """
        Deprecated: Location inference from text is unreliable with regex.

        The LLM vision analysis already extracts venue entities with search_query
        fields that include city context when visible on the poster. If no
        location_hint is provided by user, Google Places will search globally.

        Returns None always - location context should come from:
        1. User-provided location_hint (most reliable)
        2. LLM-extracted venue search_query (includes city if visible)
        3. Google Places global search (fallback)

        @param poster_text: Extracted poster text (unused)
        @type poster_text: str
        @return: Always None - use location_hint or LLM extraction
        @rtype: Optional[str]
        """
        # Regex-based location extraction is unreliable and locale-specific.
        # Delegate to user input (location_hint) or LLM (search_query in entities).
        return None

    def _find_venue_entity(
        self,
        entities: list[dict[str, Any]],
        location_hint: Optional[str] = None,
        poster_text: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Find venue entity from extracted entities.

        Prefers venue matching location_hint if provided.
        Validates venue prominence in poster text to avoid selecting secondary mentions.

        @param entities: List of extracted entities
        @type entities: List[Dict[str, Any]]
        @param location_hint: User-provided location hint for disambiguation
        @type location_hint: Optional[str]
        @param poster_text: Extracted poster text for validation
        @type poster_text: Optional[str]
        @return: Venue entity dict or None
        @rtype: Optional[Dict[str, Any]]
        """
        venue_entities = [
            e for e in entities if EntityType.normalize(e.get("entity_type", "")).is_venue
        ]

        if not venue_entities:
            return None

        # Sort by importance_score (highest first)
        venue_entities.sort(key=lambda e: e.get("importance_score", 0), reverse=True)

        # If location_hint provided, prefer venue matching it
        if location_hint:
            hint_lower = location_hint.lower()
            for entity in venue_entities:
                entity_name_lower = entity.get("name", "").lower()
                if hint_lower in entity_name_lower or entity_name_lower in hint_lower:
                    logger.info(f"📍 Found venue matching location_hint: {entity.get('name')}")
                    # Validate prominence if poster_text available
                    if poster_text:
                        validated = self._validate_venue_prominence(
                            entity, poster_text, venue_entities
                        )
                        if validated:
                            return validated
                    return entity

        # Validate primary venue (highest importance_score) if poster_text available
        primary_venue = venue_entities[0]
        if poster_text:
            validated = self._validate_venue_prominence(primary_venue, poster_text, venue_entities)
            if validated:
                return validated

        # Return primary venue (highest importance_score)
        return primary_venue

    def _validate_venue_prominence(
        self,
        venue_entity: dict[str, Any],
        poster_text: str,
        all_venue_entities: list[dict[str, Any]],
    ) -> Optional[dict[str, Any]]:
        """
        Validate that extracted venue appears prominently in poster text.

        If venue name only appears in body text (not near title),
        check if there's a better venue candidate with higher prominence.

        @param venue_entity: Venue entity to validate
        @type venue_entity: Dict[str, Any]
        @param poster_text: Extracted poster text
        @type poster_text: str
        @param all_venue_entities: All venue entities for fallback
        @type all_venue_entities: List[Dict[str, Any]]
        @return: Validated venue entity or alternative if found
        @rtype: Optional[Dict[str, Any]]
        """
        venue_name = venue_entity.get("name", "").lower().strip()
        if not venue_name:
            return venue_entity

        poster_lines = [line.strip() for line in poster_text.split("\n") if line.strip()]

        # Check if venue appears in first 5 lines (title area)
        title_area_lines = poster_lines[:5]
        title_area = "\n".join(title_area_lines).lower()

        # Check if venue name appears in title area
        venue_in_title_area = venue_name in title_area

        if not venue_in_title_area:
            # Venue not in title area - check for alternatives
            logger.warning(
                f"⚠️  Venue '{venue_entity['name']}' not found in title area "
                f"(first {len(title_area_lines)} lines)"
            )

            # Look for other potential venues with higher importance_score that ARE in title area
            alternative_venues = [
                e
                for e in all_venue_entities
                if EntityType.normalize(e.get("entity_type", "")).is_venue
                and e.get("name", "").lower().strip() in title_area
                and e.get("importance_score", 0) > venue_entity.get("importance_score", 0)
            ]

            if alternative_venues:
                # Sort by importance_score, take highest
                alternative_venues.sort(key=lambda e: e.get("importance_score", 0), reverse=True)
                logger.info(
                    f"📍 Found better venue candidate in title area: "
                    f"{alternative_venues[0]['name']} "
                    f"(importance_score: {alternative_venues[0].get('importance_score', 0):.2f} vs "
                    f"{venue_entity.get('importance_score', 0):.2f})"
                )
                return alternative_venues[0]
            else:
                logger.warning(
                    f"⚠️  No alternative venue found in title area. "
                    f"Using '{venue_entity['name']}' despite low prominence."
                )
        else:
            logger.debug(f"✅ Venue '{venue_entity['name']}' validated: found in title area")

        return venue_entity

    def _extract_venue_from_fallbacks(
        self,
        poster_text: str,
        user_urls: Optional[list[str]],
        website_url: Optional[str],
        location_hint: Optional[str],
    ) -> Optional[dict[str, Any]]:
        """
        Fallback venue extraction when vision analysis doesn't find a venue.

        Tries:
        1. Instagram handles in poster text (e.g., @kapitaalutrecht)
        2. Domain names from user URLs (e.g., kapitaalutrecht.nl)
        3. QR-detected URL domain

        @param poster_text: Extracted poster text
        @type poster_text: str
        @param user_urls: List of user-provided URLs
        @type user_urls: Optional[List[str]]
        @param website_url: QR-detected website URL
        @type website_url: Optional[str]
        @param location_hint: User-provided location hint
        @type location_hint: Optional[str]
        @return: Venue entity dict or None
        @rtype: Optional[Dict[str, Any]]
        """
        if not poster_text:
            poster_text = ""

        # Step 1: Extract Instagram handles from poster text
        # Pattern: @ followed by lowercase letters, numbers, underscores (no spaces)
        instagram_pattern = re.compile(r"@([a-z0-9_]+)", re.IGNORECASE)
        handles = instagram_pattern.findall(poster_text.lower())

        # Filter handles that look venue-like (reasonably long, not generic usernames)
        venue_handles = []
        for handle in handles:
            _handle_lower = handle.lower()
            # Check if handle is reasonably long (likely venue, not just @username)
            is_venue_like = len(handle) > MIN_HANDLE_DOMAIN_LENGTH and not handle.startswith("user")

            if is_venue_like:
                venue_handles.append(handle)

        # Step 2: Extract venue from URL domains
        url_venues = []
        all_urls = []
        if user_urls:
            all_urls.extend(user_urls)
        if website_url:
            all_urls.append(website_url)

        for url in all_urls:
            if not url:
                continue
            try:
                from urllib.parse import urlparse

                parsed = urlparse(url)
                domain = parsed.netloc or parsed.path.split("/")[0]
                # Remove www. prefix
                domain = domain.replace("www.", "")
                # Extract domain without TLD (e.g., "kapitaalutrecht.nl" -> "kapitaalutrecht")
                domain_parts = domain.split(".")
                if domain_parts:
                    domain_name = domain_parts[0]
                    # Add domain if reasonably long (likely venue name)
                    if len(domain_name) > MIN_HANDLE_DOMAIN_LENGTH:
                        url_venues.append(domain_name)
            except Exception as e:
                logger.debug(f"Failed to parse URL {url}: {e}")
                continue

        # Step 3: Match handles with URLs (strong signal)
        matched_venue = None
        for handle in venue_handles:
            for url_venue in url_venues:
                # Check if handle matches URL domain (e.g., @kapitaalutrecht matches kapitaalutrecht.nl)
                if handle.lower() in url_venue.lower() or url_venue.lower() in handle.lower():
                    matched_venue = handle
                    break
            if matched_venue:
                break

        # Step 4: Extract venue name from handle or URL
        venue_name = None
        city_from_hint = None

        # Extract city from location_hint (use location_hint as-is if it looks like a city)
        city_from_hint = None
        if location_hint:
            # Use location_hint directly if it's a reasonable city name
            hint_clean = location_hint.strip()
            if len(hint_clean) > MIN_CITY_NAME_LENGTH and len(hint_clean) < MAX_CITY_NAME_LENGTH:
                city_from_hint = hint_clean

        if matched_venue:
            # Use matched handle
            venue_name = matched_venue
        elif venue_handles:
            # Use first venue-like handle
            venue_name = venue_handles[0]
        elif url_venues:
            # Use URL domain
            venue_name = url_venues[0]

        if not venue_name:
            return None

        # Step 5: Clean and format venue name
        # Remove underscores, capitalize properly
        venue_name_clean = venue_name.replace("_", " ").title()

        # Use location_hint for city context if available
        # Don't try to extract city from venue name - that requires hardcoded city lists
        # Google Places will handle disambiguation with the search query
        if city_from_hint and city_from_hint.lower() not in venue_name_clean.lower():
            final_venue_name = f"{venue_name_clean} {city_from_hint}"
        else:
            final_venue_name = venue_name_clean

        logger.info(
            f"🔄 Fallback venue extraction: '{venue_name}' → '{final_venue_name}' "
            f"(from {'handle' if matched_venue or venue_handles else 'URL'})"
        )

        # Return venue entity dict
        return {
            "name": final_venue_name,
            "entity_type": "venue",
            "confidence": 0.7,  # Lower confidence than vision-extracted
            "importance_score": 0.5,  # Medium importance for fallback
            "insights": f"Extracted from {'Instagram handle' if matched_venue or venue_handles else 'URL domain'} via fallback logic",
            "search_query": final_venue_name,
        }

    async def _resolve_venue(
        self,
        venue_entity: dict[str, Any],
        location_hint: Optional[str],
        poster_text: str = "",
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Resolve venue via Google Places with dynamic location.

        @param venue_entity: Venue entity from vision extraction
        @type venue_entity: Dict[str, Any]
        @param location_hint: Location hint for disambiguation
        @type location_hint: Optional[str]
        @param poster_text: Poster text to extract city context
        @type poster_text: str
        @return: Resolved venue data or None
        @rtype: Optional[Dict[str, Any]]
        """
        if not self.places_extractor:
            return None

        # Extract city from poster text to improve search accuracy
        poster_cities = self._extract_cities_from_text(poster_text)

        # Build query with city context for better disambiguation
        query = venue_entity["name"]
        city_context = None

        # Prefer location_hint, then poster cities, then nothing
        if location_hint:
            city_context = location_hint
        elif poster_cities:
            # Use first city found in poster
            city_context = poster_cities[0]

        if city_context:
            query = f"{venue_entity['name']} {city_context}"
            logger.debug(f"   Using city context in query: {city_context}")

        try:
            results = self.places_extractor.search_places(
                query,
                max_results=5,  # Get more results to find better match
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if results and len(results) > 0:
                venue_name_lower = venue_entity["name"].lower().strip()
                # Normalize: remove articles for comparison
                venue_name_normalized = self._normalize_venue_name(venue_name_lower)

                # PASS 1: Look for EXACT match first
                for place in results:
                    place_name = self._get_place_name(place).lower().strip()
                    place_name_normalized = self._normalize_venue_name(place_name)

                    if venue_name_normalized == place_name_normalized:
                        logger.info(f"✅ Exact venue match: '{venue_name_lower}' == '{place_name}'")
                        return self._build_venue_result(place, venue_entity)

                # PASS 2: Look for CONTAINS match (venue name in place name or vice versa)
                # Accept if Google Places result words are a subset of venue name words
                # This handles cases like "Kapitaal" matching "Kapitaal Paardenveld"
                for place in results:
                    place_name = self._get_place_name(place).lower().strip()
                    place_name_normalized = self._normalize_venue_name(place_name)

                    # Check if one contains the other
                    if (
                        venue_name_normalized in place_name_normalized
                        or place_name_normalized in venue_name_normalized
                    ):
                        # Check if place words are a subset of venue words
                        # This handles "Kapitaal" matching "Kapitaal Paardenveld"
                        venue_words = set(venue_name_normalized.split())
                        place_words = set(place_name_normalized.split())

                        if place_words.issubset(venue_words):
                            # Google returned a venue that is a subset of what vision extracted
                            # e.g., "Kapitaal" is a subset of "Kapitaal Paardenveld"
                            logger.info(
                                f"✅ Contains match (subset): '{venue_name_lower}' ~ '{place_name}' (place words are subset of venue words)"
                            )
                            return self._build_venue_result(place, venue_entity)
                        else:
                            # Fallback: Check if main words match exactly (for backward compatibility)
                            venue_main_word = self._get_main_word(venue_name_normalized)
                            place_main_word = self._get_main_word(place_name_normalized)

                            if venue_main_word == place_main_word:
                                logger.info(
                                    f"✅ Contains match (main word): '{venue_name_lower}' ~ '{place_name}'"
                                )
                                return self._build_venue_result(place, venue_entity)
                            else:
                                # Similar but different - SKIP this result
                                logger.warning(
                                    f"⚠️  Rejecting similar-but-different: "
                                    f"'{venue_main_word}' ≠ '{place_main_word}' "
                                    f"(searching for '{venue_name_lower}', got '{place_name}')"
                                )
                                continue

                # PASS 3: No good match found - log warning and return None
                logger.warning(
                    f"⚠️  No exact or valid match found for venue '{venue_entity['name']}'. "
                    f"Results were: {[self._get_place_name(p) for p in results[:3]]}"
                )
                return None
        except Exception as e:
            # SAFE TO CONTINUE: Venue resolution is optional - pre-enrichment can succeed
            # without venue data. Vision analysis and context doc are sufficient for preview card.
            logger.warning(f"⚠️  Venue resolution failed for '{venue_entity['name']}': {e}")
            # Don't re-raise - return None to indicate venue not resolved

        return None

    def _normalize_venue_name(self, name: str) -> str:
        """
        Normalize venue name for comparison by removing punctuation, extra whitespace, and diacritics.

        Strips accents/diacritics (é → e, ñ → n, etc.) to ensure "Café Tilt!" matches "Cafe TILT".
        This prevents false rejections when Google Places returns accented names but vision extracts unaccented names.

        Note: We don't remove language-specific articles (the, de, le, etc.) because
        that would require maintaining locale-specific rules. Google Places matching
        handles this well, and our substring matching is lenient enough.

        @param name: Venue name to normalize
        @type name: str
        @return: Normalized venue name (lowercase, no punctuation, no diacritics)
        @rtype: str
        """
        normalized = name.lower().strip()

        # Remove punctuation (exclamation marks, periods, apostrophes, etc.) for comparison
        normalized = re.sub(r'[!?.\'"]+', "", normalized)

        # Strip diacritics (é → e, ñ → n, etc.) to handle accent mismatches
        # Normalize to NFD (decomposed form) then remove combining marks (Mn category)
        normalized = "".join(
            c for c in unicodedata.normalize("NFD", normalized) if unicodedata.category(c) != "Mn"
        )

        # Collapse multiple spaces
        normalized = re.sub(r"\s+", " ", normalized)

        return normalized.strip()

    def _get_main_word(self, normalized_name: str) -> str:
        """
        Get the main (longest) word from a normalized venue name.

        Used to check if main words match exactly (e.g., "sering" vs "seringen").

        @param normalized_name: Normalized venue name
        @type normalized_name: str
        @return: Main word (longest word)
        @rtype: str
        """
        words = normalized_name.split()
        if not words:
            return normalized_name
        return max(words, key=len)

    def _get_place_name(self, place: dict[str, Any]) -> str:
        """
        Extract display name from Google Places result.

        @param place: Google Places result dict
        @type place: Dict[str, Any]
        @return: Place display name
        @rtype: str
        """
        display_name = place.get("displayName", {})
        if isinstance(display_name, dict):
            return display_name.get("text", "") or place.get("name", "")
        return str(display_name) or place.get("name", "")

    def _build_venue_result(
        self, place: dict[str, Any], venue_entity: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Build venue result dict from Google Places data.

        @param place: Google Places result dict
        @type place: Dict[str, Any]
        @param venue_entity: Venue entity from vision extraction
        @type venue_entity: Dict[str, Any]
        @return: Venue result dict
        @rtype: Dict[str, Any]
        """
        display_name = place.get("displayName", {})
        if isinstance(display_name, dict):
            name = display_name.get("text", venue_entity["name"])
        else:
            name = str(display_name) or venue_entity["name"]

        return {
            "name": name,
            "address": place.get("address") or place.get("formattedAddress"),
            "rating": place.get("rating"),
            "google_maps_uri": place.get("googleMapsUri") or place.get("google_maps_uri"),
            "phone": place.get("internationalPhoneNumber") or place.get("phone_international"),
            "website": place.get("websiteUri") or place.get("website"),
            "addressComponents": place.get("addressComponents", [])
            or place.get("address_components", []),
            "editorial_summary": (
                place.get("editorialSummary", {}).get("text", "")
                if isinstance(place.get("editorialSummary"), dict)
                else (place.get("editorial_summary") or "")
            ),
            "user_rating_count": place.get("userRatingCount") or place.get("user_rating_count"),
        }

    def _extract_city_from_place(self, venue_result: dict[str, Any]) -> Optional[str]:
        """
        Extract city name from venue result (Exa or Google Places).

        @param venue_result: Venue result dict from Exa or Google Places
        @type venue_result: Dict[str, Any]
        @return: City name or None
        @rtype: Optional[str]
        """
        # Try addressComponents first (new API format), then address_components (extractor format)
        address_components = venue_result.get("addressComponents", []) or venue_result.get(
            "address_components", []
        )
        if address_components:
            for component in address_components:
                types = component.get("types", [])
                if isinstance(types, list) and "locality" in types:
                    city = (
                        component.get("longText")
                        or component.get("longName")
                        or component.get("long_name")
                    )
                    if city:
                        return city

        # Try parsing from formatted address
        # Format is typically: "Street, PostalCode City, Country" or "Street, City, Country"
        address = venue_result.get("address", "") or venue_result.get("formattedAddress", "")
        if address:
            parts = [p.strip() for p in address.split(",")]
            # Skip the last part (usually country) and iterate from second-to-last
            # City is usually the second-to-last part or embedded with postal code
            parts_to_check = parts[:-1] if len(parts) > 1 else parts
            for part in reversed(parts_to_check):
                words = part.split()
                # Skip if any word contains a digit (street address like "Kroonstraat 9")
                if any(any(c.isdigit() for c in word) for word in words):
                    continue
                # Skip if first word is a digit (postal code like "3511 RC")
                if words and words[0].isdigit():
                    continue
                # Skip very short parts (likely abbreviations)
                if len(part) <= MIN_WORD_LENGTH:
                    continue
                # Valid city name found
                if part and len(part) > MIN_CITY_NAME_LENGTH and len(part) < MAX_CITY_NAME_LENGTH:
                    return part

        return None

    def _extract_cities_from_text(self, _poster_text: str) -> list[str]:
        """
        Deprecated: City extraction from text using regex is unreliable.

        Regex patterns cannot reliably distinguish city names from person names,
        organization names, or other capitalized words. For example, "Marieke Berenpas"
        (a person) would incorrectly match as a "city".

        City context should come from:
        1. User-provided location_hint (most reliable)
        2. LLM vision analysis (extracts venue with search_query including city)
        3. Google Places search (handles disambiguation)

        @param poster_text: Poster text (unused)
        @type poster_text: str
        @return: Always empty list - use location_hint instead
        @rtype: List[str]
        """
        # Regex-based city extraction is unreliable and produces false positives.
        # Rely on location_hint from user or LLM-extracted search queries.
        return []

    async def _validate_venue_result(
        self,
        venue_entity: dict[str, Any],
        venue_result: dict[str, Any],
        _poster_text: str,  # noqa: ARG002
        location_hint: Optional[str],
    ) -> bool:
        """
        Validate venue result (from Exa or Google Places) makes sense for this poster.

        Checks:
        1. Venue name from result should match (fuzzy) something prominent on poster
        2. If location_hint provided, city should match or be nearby
        3. If poster mentions a specific city, result city should match

        @param venue_entity: Venue entity from vision extraction
        @type venue_entity: Dict[str, Any]
        @param venue_result: Venue result from Exa or Google Places
        @type venue_result: Dict[str, Any]
        @param poster_text: Extracted poster text
        @type poster_text: str
        @param location_hint: User-provided location hint
        @type location_hint: Optional[str]
        @return: True if result is valid, False otherwise
        @rtype: bool
        """
        place_name = venue_result.get("name", "").lower()
        place_city = self._extract_city_from_place(venue_result)

        # Primary validation: location_hint is the most reliable source of city context
        # (provided by user or inferred from poster upload location)
        if location_hint and place_city:
            hint_lower = location_hint.lower()
            place_city_lower = place_city.lower()

            # Check if location_hint matches the Google Places city
            city_matches = (
                hint_lower in place_city_lower
                or place_city_lower in hint_lower
                or hint_lower == place_city_lower
            )

            if city_matches:
                logger.info(f"✅ Venue city '{place_city}' matches location_hint '{location_hint}'")
            else:
                # Only WARN but don't fail - location_hint might be approximate (region vs city)
                logger.warning(
                    f"⚠️  Venue city '{place_city}' differs from location_hint '{location_hint}'. "
                    f"Accepting anyway (location_hint may be approximate)."
                )

        # Check 3: Venue name should match something on poster (strict match)
        venue_name = venue_entity.get("name", "").lower().strip()
        place_name_lower = place_name.lower().strip()

        # Normalize names for comparison (remove punctuation, collapse whitespace)
        # Note: We don't remove language-specific articles - the matching logic
        # below is lenient enough to handle "De Sering" vs "Sering"
        venue_normalized = self._normalize_venue_name(venue_name)
        place_normalized = self._normalize_venue_name(place_name_lower)

        # Check exact match (after normalization)
        exact_match = venue_normalized == place_normalized

        # Check substring match (but be strict - avoid "seringen" matching "de sering")
        substring_match = (
            venue_normalized in place_normalized or place_normalized in venue_normalized
        )

        # Reject if names are significantly different (e.g., "seringen" vs "de sering")
        # Check if one name is much longer and doesn't contain the other
        if not exact_match and not substring_match:
            # Check word overlap
            venue_words = set(venue_normalized.split())
            place_words = set(place_normalized.split())
            overlap = len(venue_words & place_words)

            # If no word overlap or very low overlap, reject
            if overlap == 0 or (overlap < len(venue_words) * 0.5):
                logger.warning(
                    f"⚠️  Venue name '{venue_entity['name']}' doesn't match Google Places result '{venue_result.get('name')}' "
                    f"(normalized: '{venue_normalized}' vs '{place_normalized}')"
                )
                return False

        # Additional check: reject if place name is significantly longer (likely wrong match)
        if (
            len(place_normalized) > len(venue_normalized) * 1.5
            and venue_normalized not in place_normalized
        ):
            logger.warning(
                f"⚠️  Place name '{venue_result.get('name')}' is much longer than venue '{venue_entity['name']}' "
                f"- likely wrong match"
            )
            return False

        return True

    async def _resolve_venue_with_fallback(
        self,
        all_venue_entities: list[dict[str, Any]],
        location_hint: Optional[str],
        poster_text: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> Optional[dict[str, Any]]:
        """
        Try venue resolution with fallback to alternatives if primary fails.

        Sorts venues by importance_score and tries each until one passes validation.

        @param all_venue_entities: All venue entities from vision extraction
        @type all_venue_entities: List[Dict[str, Any]]
        @param location_hint: Location hint for disambiguation
        @type location_hint: Optional[str]
        @param poster_text: Extracted poster text for validation
        @type poster_text: str
        @param poster_id: Poster UUID for logging
        @type poster_id: str
        @param run_id: Run UUID for logging
        @type run_id: str
        @param stage: Stage name for logging
        @type stage: str
        @return: Resolved venue data or None
        @rtype: Optional[Dict[str, Any]]
        """
        if not all_venue_entities:
            return None

        # Sort venues by importance_score (highest first)
        sorted_venues = sorted(
            all_venue_entities, key=lambda e: e.get("importance_score", 0), reverse=True
        )

        logger.info(
            f"   Trying venue resolution for {len(sorted_venues)} venue candidates "
            f"(sorted by importance_score)"
        )

        failure_reasons = []
        for i, venue_entity in enumerate(sorted_venues, 1):
            venue_name = venue_entity.get("name", "Unknown")
            importance_score = venue_entity.get("importance_score", 0)
            logger.info(
                f"   [{i}/{len(sorted_venues)}] Trying venue: {venue_name} "
                f"(importance_score: {importance_score:.2f})"
            )

            venue_data = await self._resolve_venue(
                venue_entity, location_hint, poster_text, poster_id, run_id, stage
            )

            if venue_data:
                # Validate result
                is_valid = await self._validate_venue_result(
                    venue_entity, venue_data, poster_text, location_hint
                )

                if is_valid:
                    logger.info(f"   ✅ Venue '{venue_name}' resolved and validated successfully")
                    return venue_data
                else:
                    failure_reasons.append(
                        f"'{venue_name}' resolved but failed validation (name mismatch or location mismatch)"
                    )
                    logger.warning(
                        f"   ⚠️  Venue '{venue_name}' resolved but failed validation, trying next candidate"
                    )
            else:
                failure_reasons.append(
                    f"'{venue_name}' resolution failed (no results from Google Places/Exa)"
                )
                logger.warning(
                    f"   ⚠️  Venue '{venue_name}' resolution failed, trying next candidate"
                )

        # Change from ERROR to WARNING - this is expected when venues can't be found
        failure_summary = "; ".join(failure_reasons) if failure_reasons else "unknown reasons"
        logger.warning(
            f"   ⚠️  All {len(sorted_venues)} venue candidate(s) failed resolution or validation. "
            f"Reasons: {failure_summary}. "
            f"Location hint: {location_hint or 'none'}. "
            f"This is expected when venues are not found in Google Places/Exa or don't match validation criteria."
        )
        return None

    async def _store_venue_entity(
        self, poster_id: str, venue_entity: dict[str, Any], venue_data: Optional[dict[str, Any]]
    ) -> None:
        """
        Store venue as entity for frontend queries.

        Frontend expects venue entities in the entities table with entity_type='venue'.
        If Google Places resolved successfully, google_places JSONB is populated.
        Otherwise, we still store the venue with just the name from vision analysis.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param venue_entity: Venue entity from vision extraction
        @type venue_entity: Dict[str, Any]
        @param venue_data: Resolved venue data from Google Places (can be None)
        @type venue_data: Optional[Dict[str, Any]]
        """
        async with self.db_pool.acquire() as conn:
            # Use Google Places name if available, otherwise vision name
            venue_name = (
                venue_data.get("name", venue_entity["name"]) if venue_data else venue_entity["name"]
            )

            # Prepare google_places JSON (None if not resolved)
            google_places_json = json.dumps(venue_data) if venue_data else None

            # First, delete any existing venue entity for this poster with the same name
            await conn.execute(
                """
                DELETE FROM entities
                WHERE poster_id = $1 AND entity_type = $2 AND name = $3
            """,
                poster_id,
                "venue",
                venue_name,
            )

            # Also delete by vision name if different (to clean up old entries)
            if venue_data and venue_entity["name"] != venue_name:
                await conn.execute(
                    """
                    DELETE FROM entities
                    WHERE poster_id = $1 AND entity_type = $2 AND name = $3
                """,
                    poster_id,
                    "venue",
                    venue_entity["name"],
                )

            # Check if THIS poster already has a venue entity with this name
            # (constraint is now UNIQUE(poster_id, name, entity_type))
            existing_for_poster = await conn.fetchrow(
                """
                SELECT entity_id, google_places FROM entities
                WHERE poster_id = $1 AND entity_type = $2 AND name = $3
            """,
                poster_id,
                "venue",
                venue_name,
            )

            if existing_for_poster:
                # Update existing entity for this poster
                # Only update google_places if we have new data and existing is empty
                if google_places_json or existing_for_poster["google_places"] is None:
                    await conn.execute(
                        """
                        UPDATE entities SET
                            confidence = $1,
                            google_places = COALESCE($2::jsonb, google_places),
                            enriched_at = NOW(),
                            updated_at = NOW()
                        WHERE entity_id = $3
                    """,
                        venue_entity.get("confidence", 0.9),
                        google_places_json,
                        existing_for_poster["entity_id"],
                    )
                else:
                    await conn.execute(
                        """
                        UPDATE entities SET
                            confidence = $1,
                            updated_at = NOW()
                        WHERE entity_id = $2
                    """,
                        venue_entity.get("confidence", 0.9),
                        existing_for_poster["entity_id"],
                    )
            else:
                # No entity for this poster yet - check if we can reuse cached data from another poster
                # IMPORTANT: Only reuse cached Google Places data if we're using Google Places provider
                # If using Exa, don't fall back to Google Places cached data
                # Prefer cached data over new data
                # IMPORTANT: Always prefer cached data over new data because:
                # - First successful resolution is likely correct
                # - Subsequent resolutions might find wrong venue (different city context)

                # Extract first significant word (venue brand) for fuzzy matching
                # This allows "Kapitaal Paardenveld" to match cached "Kapitaal Utrecht"
                venue_words = venue_name.lower().split()
                first_word = venue_words[0] if venue_words else venue_name.lower()

                # Skip common articles to get the actual venue name
                if first_word in ["de", "het", "'t", "een"]:
                    first_word = venue_words[1] if len(venue_words) > 1 else first_word

                # Skip first-word caching for generic venue terms to avoid false matches
                # Generic terms like "cafe", "bar", "restaurant" match too many unrelated venues
                generic_venue_words = {
                    "cafe",
                    "café",
                    "bar",
                    "restaurant",
                    "hotel",
                    "theater",
                    "theatre",
                    "club",
                    "hall",
                    "venue",
                    "pub",
                    "tavern",
                    "lounge",
                    "bistro",
                }

                cached_venue = None
                if first_word.lower() not in generic_venue_words:
                    # Look for cached venue where name starts with same first word
                    # Only do this for distinctive venue names, not generic terms
                    cached_venue = await conn.fetchrow(
                        """
                        SELECT google_places FROM entities
                        WHERE entity_type = $1
                          AND google_places IS NOT NULL
                          AND (
                              LOWER(name) LIKE $2 || ' %'  -- First word matches (e.g., "kapitaal %")
                              OR LOWER(name) = $2          -- Single word exact match
                          )
                        ORDER BY enriched_at DESC
                        LIMIT 1
                    """,
                        "venue",
                        first_word,
                    )
                else:
                    logger.debug(
                        f"⚠️  Skipping first-word cache lookup for generic venue term: '{first_word}'"
                    )

                # Prefer cached data over new data
                final_google_places = None
                if cached_venue and cached_venue["google_places"]:
                    # Use cached data - it's likely correct
                    final_google_places = (
                        json.dumps(cached_venue["google_places"])
                        if isinstance(cached_venue["google_places"], dict)
                        else cached_venue["google_places"]
                    )
                    logger.info(
                        f"📋 Reusing cached Google Places data for venue '{venue_name}' (matched on first word: '{first_word}')"
                    )
                elif google_places_json:
                    # No cached data - use new data
                    final_google_places = google_places_json

                # Insert new entity for this poster
                await conn.execute(
                    """
                    INSERT INTO entities (
                        poster_id, name, entity_type, confidence,
                        google_places, enriched_at
                    ) VALUES ($1, $2, $3, $4, $5, NOW())
                """,
                    poster_id,
                    venue_name,
                    "venue",
                    venue_entity.get("confidence", 0.9),
                    final_google_places,
                )

        if venue_data:
            logger.info(f"💾 Stored venue entity with Google Places: {venue_name}")
        else:
            logger.info(f"💾 Stored venue entity (no Google Places): {venue_name}")

    async def _store_results(
        self,
        poster_id: str,
        vision_result: dict[str, Any],
        venue_data: Optional[dict[str, Any]],  # noqa: ARG002
        context_doc: str,
        processing_time: float,
    ) -> None:
        """
        Store pre-enrichment results to vision_analysis table.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param vision_result: Vision analysis result
        @type vision_result: Dict[str, Any]
        @param venue_data: Resolved venue data
        @type venue_data: Optional[Dict[str, Any]]
        @param context_doc: Synthesized context document
        @type context_doc: str
        @param processing_time: Total processing time in seconds
        @type processing_time: float
        """
        # Extract structured data from vision_result
        poster_text = vision_result.get("poster_text", "")
        entities = vision_result.get("entities", [])
        events = vision_result.get("events", [])
        vision_context = vision_result.get("vision_context", {})
        event_type = vision_context.get("event_type")

        # Extract moderation data
        moderation = vision_result.get("moderation", {})
        is_safe = moderation.get("is_safe", True)
        rejection_reason = moderation.get("rejection_reason") or None
        rejection_details = moderation.get("rejection_details") or None

        # Store to vision_analysis table
        query = """
            INSERT INTO vision_analysis (
                poster_id,
                vision_model,
                prompt_version,
                vision_result,
                poster_text,
                extracted_entities,
                extracted_events,
                vision_context,
                event_type,
                context_document,
                processing_time,
                is_safe,
                rejection_reason,
                rejection_details
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
            ON CONFLICT (poster_id) DO UPDATE SET
                vision_model = EXCLUDED.vision_model,
                prompt_version = EXCLUDED.prompt_version,
                vision_result = EXCLUDED.vision_result,
                poster_text = EXCLUDED.poster_text,
                extracted_entities = EXCLUDED.extracted_entities,
                extracted_events = EXCLUDED.extracted_events,
                vision_context = EXCLUDED.vision_context,
                event_type = EXCLUDED.event_type,
                context_document = EXCLUDED.context_document,
                processing_time = EXCLUDED.processing_time,
                is_safe = EXCLUDED.is_safe,
                rejection_reason = EXCLUDED.rejection_reason,
                rejection_details = EXCLUDED.rejection_details,
                updated_at = NOW()
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(
                query,
                poster_id,
                self.config.multimodal_model,
                "stage2_pre_enrichment_v2",  # Prompt version (updated for moderation + dynamic types)
                json.dumps(vision_result),
                poster_text,
                json.dumps(entities),
                json.dumps(events),
                json.dumps(vision_context),
                event_type,
                context_doc,
                processing_time,
                is_safe,
                rejection_reason,
                rejection_details,
            )

        logger.info("✅ Results stored to vision_analysis table")

    async def _get_existing_event_types(self) -> list[str]:
        """
        Fetch all unique event types from vision_analysis table.

        Used to inject existing types into LLM prompt for dynamic type reuse.

        @return: List of existing event type strings
        @rtype: List[str]
        """
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT DISTINCT event_type
                FROM vision_analysis
                WHERE event_type IS NOT NULL
                ORDER BY event_type
            """)
            return [row["event_type"] for row in rows]

    async def _handle_rejected_poster(
        self,
        poster_id: str,
        vision_result: dict[str, Any],
        rejection_reason: str,
        rejection_details: str,
        processing_time: float,
    ) -> None:
        """
        Handle rejected poster by storing moderation info and updating status.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param vision_result: Vision analysis result
        @type vision_result: Dict[str, Any]
        @param rejection_reason: Rejection category
        @type rejection_reason: str
        @param rejection_details: Human-readable rejection explanation
        @type rejection_details: str
        @param processing_time: Processing time in seconds
        @type processing_time: float
        """
        # Store vision result with moderation info
        poster_text = vision_result.get("poster_text", "")
        entities = vision_result.get("entities", [])
        events = vision_result.get("events", [])
        vision_context = vision_result.get("vision_context", {})
        event_type = vision_context.get("event_type")

        query = """
            INSERT INTO vision_analysis (
                poster_id,
                vision_model,
                prompt_version,
                vision_result,
                poster_text,
                extracted_entities,
                extracted_events,
                vision_context,
                event_type,
                context_document,
                processing_time,
                is_safe,
                rejection_reason,
                rejection_details
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
            ON CONFLICT (poster_id) DO UPDATE SET
                vision_model = EXCLUDED.vision_model,
                prompt_version = EXCLUDED.prompt_version,
                vision_result = EXCLUDED.vision_result,
                poster_text = EXCLUDED.poster_text,
                extracted_entities = EXCLUDED.extracted_entities,
                extracted_events = EXCLUDED.extracted_events,
                vision_context = EXCLUDED.vision_context,
                event_type = EXCLUDED.event_type,
                context_document = EXCLUDED.context_document,
                processing_time = EXCLUDED.processing_time,
                is_safe = EXCLUDED.is_safe,
                rejection_reason = EXCLUDED.rejection_reason,
                rejection_details = EXCLUDED.rejection_details,
                updated_at = NOW()
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(
                query,
                poster_id,
                self.config.multimodal_model,
                "stage2_pre_enrichment_v2",
                json.dumps(vision_result),
                poster_text,
                json.dumps(entities),
                json.dumps(events),
                json.dumps(vision_context),
                event_type,
                "",  # No context doc for rejected posters
                processing_time,
                False,  # noqa: FBT003 - SQL parameter must be positional
                rejection_reason,
                rejection_details,
            )

            # Update poster status to rejected
            await conn.execute(
                """
                UPDATE posters
                SET status = 'rejected', updated_at = NOW()
                WHERE poster_id = $1
            """,
                poster_id,
            )

        logger.info(f"❌ Poster {poster_id} marked as rejected: {rejection_reason}")

    async def _register_event_type(self, event_type: str) -> None:
        """
        Register a new event type or increment usage count for existing type.

        @param event_type: Event type string to register
        @type event_type: str
        """
        if not event_type:
            return

        async with self.db_pool.acquire() as conn:
            # Try event_types_registry first (from migration 012), fallback to event_types (from migration 012 old version)
            try:
                await conn.execute(
                    """
                    INSERT INTO event_types_registry (event_type, display_name, created_at)
                    VALUES ($1, $1, NOW())
                    ON CONFLICT (event_type) DO NOTHING
                """,
                    event_type,
                )
            except Exception:
                # Fallback to event_types table if event_types_registry doesn't exist
                try:
                    await conn.execute(
                        """
                        INSERT INTO event_types (event_type, usage_count, created_at, updated_at)
                        VALUES ($1, 1, NOW(), NOW())
                        ON CONFLICT (event_type) DO UPDATE SET
                            usage_count = event_types.usage_count + 1,
                            updated_at = NOW()
                    """,
                        event_type,
                    )
                except Exception as e:
                    # Table doesn't exist - log warning but don't fail
                    logger.warning(f"Could not register event type {event_type}: {e}")
                    return

        logger.debug(f"📝 Registered event type: {event_type}")

    async def _store_events_from_vision(self, poster_id: str, events: list[dict[str, Any]]) -> None:
        """
        Store extracted events from vision_analysis to events table.

        Events are extracted in Stage 2 (pre-enrichment) and stored as JSONB
        in vision_analysis.extracted_events. This method persists them to the
        events table for frontend queries.

        Maps vision prompt keys (datetime, datetimes) to database columns
        (event_datetime, event_datetimes).

        @param poster_id: UUID of poster
        @type poster_id: str
        @param events: List of event dicts from vision analysis
        @type events: List[Dict[str, Any]]
        """
        if not events:
            logger.warning(f"No events to store for poster_id={poster_id}")
            return

        async with self.db_pool.acquire() as conn, conn.transaction():
            # Delete existing events for this poster (idempotency)
            await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)

            # Insert new events
            for event in events:
                # Map vision prompt key 'datetime' to database column 'event_datetime'
                # Also handle 'event_datetime' from website parser
                event_datetime = event.get("datetime") or event.get("event_datetime")
                if event_datetime:
                    if isinstance(event_datetime, str):
                        try:
                            event_datetime = dateutil_parser.isoparse(event_datetime)
                        except (ValueError, TypeError) as e:
                            # SAFE TO CONTINUE: Invalid datetime string is set to None.
                            # The event can still be stored without a datetime - other fields (title, description, etc.)
                            # are sufficient for the frontend to display the event.
                            logger.warning(
                                f"Failed to parse event_datetime: {event_datetime}, error: {e}"
                            )
                            event_datetime = None
                    # If already a datetime object, use it directly
                    elif hasattr(event_datetime, "isoformat"):
                        pass  # Already a datetime object
                    else:
                        logger.warning(f"event_datetime is unexpected type: {type(event_datetime)}")
                        event_datetime = None

                    # Normalize to next occurrence - find the next time this month+day occurs
                    # This handles LLM year inference errors cleanly
                    if event_datetime:
                        event_datetime = normalize_event_date_to_next_occurrence(event_datetime)
                else:
                    event_datetime = None

                # Map vision prompt key 'datetimes' to database column 'event_datetimes'
                event_datetimes = event.get("datetimes", []) or event.get("event_datetimes", [])
                parsed_datetimes = []
                if event_datetimes:
                    for dt_str in event_datetimes:
                        try:
                            if isinstance(dt_str, str):
                                dt = dateutil_parser.isoparse(dt_str)
                            else:
                                dt = dt_str

                            # Normalize to next occurrence - find the next time this month+day occurs
                            dt = normalize_event_date_to_next_occurrence(dt)
                            parsed_datetimes.append(dt)
                        except (ValueError, TypeError) as e:
                            # SAFE TO CONTINUE: Invalid datetime strings in array are skipped.
                            # We continue processing other valid datetimes rather than failing the entire event.
                            logger.warning(
                                f"Failed to parse event_datetime in array: {dt_str}, error: {e}"
                            )
                            continue

                # If we have a single event_datetime but no parsed_datetimes, add it
                if event_datetime and not parsed_datetimes:
                    parsed_datetimes = [event_datetime]

                # CRITICAL: Sort dates chronologically before storing
                # This ensures dates are always in correct order regardless of LLM output order
                if parsed_datetimes:
                    parsed_datetimes = sorted(parsed_datetimes)

                # Determine if this is a multi-day event
                is_multi_day = len(parsed_datetimes) > 1

                # Cap at 5 dates to prevent spam
                datetimes_to_store = parsed_datetimes[:5] if parsed_datetimes else []

                # Handle pricing - ensure it's a dict and normalize
                pricing = event.get("pricing", {})
                if isinstance(pricing, str):
                    # If pricing is a string, wrap it in details field
                    pricing = {"details": pricing}
                elif isinstance(pricing, list):
                    # If pricing is an array, try to parse it
                    import re

                    prices = []
                    for price_str in pricing:
                        if isinstance(price_str, str):
                            match = re.search(r"([€$£]?)\s*(\d+\.?\d*)", price_str)
                            if match:
                                prices.append(float(match.group(2)))
                    if prices:
                        currency_map = {"€": "EUR", "$": "USD", "£": "GBP"}
                        currency_symbol = re.search(r"([€$£])", pricing[0] if pricing else "€")
                        currency = currency_map.get(
                            currency_symbol.group(1) if currency_symbol else "€", "EUR"
                        )
                        if len(prices) == 1:
                            pricing = {
                                "amount": prices[0],
                                "currency": currency,
                                "details": " | ".join(pricing),
                            }
                        else:
                            pricing = {
                                "min": min(prices),
                                "max": max(prices),
                                "currency": currency,
                                "details": " | ".join(pricing),
                            }
                    else:
                        # Convert list to details string
                        details_parts = [str(p) if isinstance(p, str) else str(p) for p in pricing]
                        pricing = {"details": " | ".join(details_parts)}
                elif not isinstance(pricing, dict):
                    pricing = {}

                # Normalize pricing to remove null values before storing
                pricing = normalize_pricing(pricing)

                # Get schedule (DATE strings only) and time_info separately
                schedule = event.get("schedule", [])
                time_info = event.get("time_info", [])

                # Prepare common event data
                title = event.get("title", "Untitled Event")
                description = event.get("description", "")
                location = event.get("location", "")
                performers = event.get("performers", [])
                is_recurring = event.get("is_recurring", False)
                recurrence_pattern = event.get("recurrence_pattern", None)
                is_series = event.get("is_series", False)
                series_name = event.get("series_name", None)

                if is_multi_day and datetimes_to_store:
                    # Create one event record per date (max 5)
                    for dt in datetimes_to_store:
                        # Create schedule string for this specific date
                        schedule_for_date = [dt.strftime("%A, %d %B %Y")]

                        await conn.execute(
                            """
                                INSERT INTO events (
                                    poster_id, title, description, schedule,
                                    event_datetime, event_datetimes,
                                    location, performers, pricing,
                                    is_recurring, recurrence_pattern, is_multi_day,
                                    is_series_instance, series_name
                                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
                            """,
                            poster_id,
                            title,
                            description,
                            schedule_for_date,
                            dt,  # Individual date for this event record
                            [
                                dt
                            ],  # Store only this record's date (not full list) to avoid redundancy
                            location,
                            performers,
                            json.dumps(pricing),
                            is_recurring,
                            recurrence_pattern,
                            True,  # noqa: FBT003 - SQL parameter must be positional
                            is_series,
                            series_name,
                        )
                else:
                    # Single date - use existing logic
                    # If time_info exists but schedule doesn't have dates, try to extract date from event_datetime
                    if time_info and not schedule and event_datetime:
                        from datetime import datetime

                        if isinstance(event_datetime, datetime):
                            # Format as human-readable date
                            schedule = [event_datetime.strftime("%A, %d %B %Y")]

                    # Use event_datetime if available, otherwise use first from parsed_datetimes
                    single_datetime = (
                        event_datetime
                        if event_datetime
                        else (datetimes_to_store[0] if datetimes_to_store else None)
                    )

                    await conn.execute(
                        """
                            INSERT INTO events (
                                poster_id, title, description, schedule,
                                event_datetime, event_datetimes,
                                location, performers, pricing,
                                is_recurring, recurrence_pattern, is_multi_day,
                                is_series_instance, series_name
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
                        """,
                        poster_id,
                        title,
                        description,
                        schedule,
                        single_datetime,
                        parsed_datetimes if parsed_datetimes else None,
                        location,
                        performers,
                        json.dumps(pricing),
                        is_recurring,
                        recurrence_pattern,
                        False,  # noqa: FBT003 - SQL parameter must be positional
                        is_series,
                        series_name,
                    )

        # Count total event records created (may be more than len(events) if multi-day)
        async with self.db_pool.acquire() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM events WHERE poster_id = $1", poster_id
            )
        logger.info(
            f"💾 Stored {count} event record(s) for poster_id={poster_id} (from {len(events)} extracted event(s))"
        )

    async def _update_poster_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status in database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value
        @type status: str
        """
        query = """
            UPDATE posters
            SET status = $1, updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, status, poster_id)

        logger.info(f"✅ Poster status updated to: {status}")

    async def _link_events_to_series(
        self, poster_id: str, events: list[dict[str, Any]], venue_entity: Optional[dict[str, Any]]
    ) -> None:
        """
        Link events to existing series or create new series_id.

        Checks if events are marked as series and links them to existing series
        by matching series_name and venue. If no existing series found, creates
        a new series_id.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param events: List of event dicts from vision analysis
        @type events: List[Dict[str, Any]]
        @param venue_entity: Venue entity dict (if available)
        @type venue_entity: Optional[Dict[str, Any]]
        """
        if not events:
            return

        async with self.db_pool.acquire() as conn:
            for event in events:
                is_series = event.get("is_series", False)
                series_name = event.get("series_name")

                if not is_series or not series_name:
                    continue

                # Get venue name for matching
                venue_name = None
                if venue_entity:
                    venue_name = venue_entity.get("name")

                # Check if series exists (same series_name at same venue)
                existing_series = None
                if venue_name:
                    existing_series = await conn.fetchrow(
                        """
                        SELECT series_id FROM events e
                        JOIN entities ent ON e.poster_id = ent.poster_id
                        WHERE e.series_name = $1
                        AND ent.entity_type = 'venue'
                        AND LOWER(ent.name) = LOWER($2)
                        AND e.series_id IS NOT NULL
                        AND e.poster_id != $3
                        LIMIT 1
                    """,
                        series_name,
                        venue_name,
                        poster_id,
                    )

                # If no match by venue, try matching by series_name only (fuzzy match)
                if not existing_series:
                    existing_series = await conn.fetchrow(
                        """
                        SELECT series_id FROM events
                        WHERE series_name = $1
                        AND series_id IS NOT NULL
                        AND poster_id != $2
                        LIMIT 1
                    """,
                        series_name,
                        poster_id,
                    )

                # Get or create series_id
                if existing_series:
                    series_id = existing_series["series_id"]
                    logger.info(
                        f"🔗 Linking to existing series: {series_name} (series_id: {series_id})"
                    )
                else:
                    import uuid

                    series_id = uuid.uuid4()
                    logger.info(f"🔗 Creating new series: {series_name} (series_id: {series_id})")

                # Update all events for this poster with the series_id
                await conn.execute(
                    """
                    UPDATE events
                    SET series_id = $1, is_series_instance = TRUE
                    WHERE poster_id = $2 AND series_name = $3
                """,
                    series_id,
                    poster_id,
                    series_name,
                )
