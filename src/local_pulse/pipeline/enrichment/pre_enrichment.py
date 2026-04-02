"""
Pre-Enrichment Processor - Stage 2 of the 3-Stage Pipeline

Purpose:
    Builds the "Preview Card" data - enough info for users to decide "I want to go".
    This stage produces 80% of user value: Title, Date, Venue, Price, Description.

    Key outputs:
    - Context Doc (from website scraping)
    - Organizer agent analysis (with Context Doc enhancement)
    - Venue entity storage (no external resolution; relies on user-selected autocomplete)
    - Preview Card data (NO entity descriptions - that's Stage 3)

Architecture:
    1. Load poster metadata (user_url, location_hint, extra_context)
    2. Build Context Doc from websites (user URL + website URL)
    3. Run organizer agent analysis with Context Doc in prompt
    4. Infer location dynamically (NO hardcoded city lists)
    5. Store venue entity without external provider lookup
    6. Store events to events table
    7. Store results to vision_analysis table
    8. Update status to 'pending_enrichment'

Design Decisions:
    - NO entity descriptions (Stage 3 responsibility)
    - NO hardcoded location lists (dynamic inference only)
    - Reuses proven vision prompt from git commit a41e6bb
    - Context Doc enhances vision accuracy
    - Venue resolution is intentionally disabled in favor of user-selected autocomplete
    - Extends BaseEnrichmentProcessor for DRY compliance
    - Uses VenueResolver service for all venue operations (SRP)
    - Uses OrganizerAgentStorage service for persistence (SRP)
    - Uses OrganizerAgentProcessor service for organizer agent analysis (SRP)
    - Uses ContentModerator service for content safety checks (SRP)
"""

import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import asyncpg

from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.core.base_processor import BaseEnrichmentProcessor
from local_pulse.pipeline.enrichment.protocols import (
    ContentModeratorProtocol,
    OrganizerAgentProcessorProtocol,
    OrganizerAgentStorageProtocol,
    VenueEntityStoreRequest,
    VenueResolverProtocol,
)
from local_pulse.pipeline.enrichment.scrapers.website_scraper import (
    ScrapeBatchResult,
    scrape_and_synthesize_websites,
)
from local_pulse.pipeline.enrichment.services.organizer_agent_processor import OrganizerAgentContext
from local_pulse.pipeline.enrichment.services.organizer_agent_storage import (
    OrganizerAgentStorageInput,
)
from local_pulse.shared.constants import MIN_LIST_DISPLAY_LIMIT
from local_pulse.shared.entity_types import PosterResultBase
from local_pulse.shared.image_ingestor import ImageIngestor

if TYPE_CHECKING:
    from local_pulse.pipeline.enrichment.core.base_processor import (
        EventRepositoryProtocol,
        PosterRepositoryProtocol,
    )

logger = logging.getLogger(__name__)


@dataclass
class PreEnrichmentResult(PosterResultBase):
    """
    Result container for Stage 2 pre-enrichment processing.

    @param success: Whether processing succeeded
    @param poster_id: UUID of processed poster
    @param vision_result: Extracted vision data
    @param venue_data: Resolved venue data from provider
    @param context_doc: Synthesized context document
    @param processing_time: Total processing time in seconds
    """

    vision_result: dict[str, Any] | None = None
    venue_data: dict[str, Any] | None = None
    context_doc: str = ""


@dataclass(frozen=True)
class ScrapeContext:
    """Shared scrape-stage inputs carried across initial and retry passes."""

    user_urls: list[str] | None
    website_url: str | None
    poster_id: str
    run_id: str
    stage: str


class PreEnrichmentProcessor(BaseEnrichmentProcessor["PreEnrichmentResult"]):
    """
    Stage 2 Pre-Enrichment Processor.

    Builds Preview Card data from poster: Context Doc, Vision Analysis, Venue Resolution.
    Extends BaseEnrichmentProcessor for common initialization and process flow.

    Uses extracted services for SRP compliance:
    - VenueResolver: All venue finding, validation, and resolution
    - OrganizerAgentStorage: Organizer agent result persistence

    DIP: Accepts service abstractions via constructor injection for testability.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
        *,
        poster_repo: "PosterRepositoryProtocol | None" = None,
        event_repo: "EventRepositoryProtocol | None" = None,
        organizer_processor: OrganizerAgentProcessorProtocol | None = None,
        content_moderator: ContentModeratorProtocol | None = None,
        venue_resolver: VenueResolverProtocol | None = None,
        organizer_storage: OrganizerAgentStorageProtocol | None = None,
    ) -> None:
        """
        Initialize pre-enrichment processor.

        DIP: Repositories and services are injected as abstractions (Protocols).
        If not provided, creates default concrete implementations for backward
        compatibility.  Prefer using ``build_pre_enrichment_processor`` from
        the ``wiring`` package for production assembly.

        @param db_pool: Database connection pool
        @param config: Worker configuration
        @param poster_repo: Optional poster repository (DIP)
        @param event_repo: Optional event repository (DIP)
        @param organizer_processor: Optional organizer agent processor (DIP)
        @param content_moderator: Optional content moderator (DIP)
        @param venue_resolver: Optional venue resolver (DIP)
        @param organizer_storage: Optional organizer agent storage (DIP)
        """
        # DIP: Accept injected repositories or create defaults
        if poster_repo is None or event_repo is None:
            from local_pulse.pipeline.enrichment.repositories import (
                EventRepository,
                PosterRepository,
            )

            poster_repo = poster_repo or PosterRepository(db_pool)
            event_repo = event_repo or EventRepository(db_pool)

        super().__init__(
            db_pool,
            config,
            poster_repo=poster_repo,
            event_repo=event_repo,
        )

        # DIP: Accept injected services or create defaults
        if organizer_processor is not None:
            self.organizer_processor: OrganizerAgentProcessorProtocol = organizer_processor
        else:
            self.organizer_processor = self._build_organizer_agent_processor(config)

        if content_moderator is not None:
            self.content_moderator: ContentModeratorProtocol = content_moderator
        else:
            self.content_moderator = self._build_content_moderator()

        if venue_resolver is not None:
            self.venue_resolver: VenueResolverProtocol = venue_resolver
        else:
            self.venue_resolver = self._build_venue_resolver(db_pool, config)

        if organizer_storage is not None:
            self.organizer_storage: OrganizerAgentStorageProtocol = organizer_storage
        else:
            self.organizer_storage = self._build_organizer_agent_storage(db_pool)

        self._log_startup_info(config)

    def _build_organizer_agent_processor(
        self, config: WorkerConfig
    ) -> OrganizerAgentProcessorProtocol:
        from local_pulse.pipeline.enrichment.services.organizer_agent_processor import (
            OrganizerAgentProcessor,
        )

        image_ingestor = ImageIngestor(
            api_key=config.openrouter_api_key, model=config.multimodal_model
        )
        return OrganizerAgentProcessor(image_ingestor)

    def _build_content_moderator(self) -> ContentModeratorProtocol:
        from local_pulse.pipeline.enrichment.services.content_moderator import ContentModerator

        return ContentModerator()

    def _build_venue_resolver(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
    ) -> VenueResolverProtocol:
        from local_pulse.pipeline.enrichment.services.venue_resolver import VenueResolver

        # Venue resolution is intentionally disabled (autocomplete-only workflow).
        places_extractor = None
        if config.google_places_api_key:
            logger.info("Google Places key configured; venue resolution is disabled by design")
        else:
            logger.info("Google Places key not configured; venue resolution disabled")
        return VenueResolver(db_pool, places_extractor)

    def _build_organizer_agent_storage(
        self, db_pool: asyncpg.Pool
    ) -> OrganizerAgentStorageProtocol:
        from local_pulse.pipeline.enrichment.services.organizer_agent_storage import (
            OrganizerAgentStorage,
        )

        return OrganizerAgentStorage(db_pool)

    def _log_startup_info(self, config: WorkerConfig) -> None:
        logger.info("🚀 Pre-Enrichment Processor initialized")
        logger.info(f"   Organizer agent model: {config.multimodal_model}")
        has_places = bool(
            hasattr(self.venue_resolver, "places_extractor")
            and self.venue_resolver.places_extractor
        )
        provider_label = (
            self.venue_resolver.places_extractor.provider.value
            if has_places and hasattr(self.venue_resolver.places_extractor, "provider")
            else "none"
        )
        logger.info(
            "   Venue lookup: %s %s",
            provider_label,
            "✅" if has_places else "❌",
        )

    @property
    def stage_name(self) -> str:
        """Return stage name for logging and cost tracking."""
        return "pre_enrichment"

    def _get_final_status(self) -> str:
        """Return status to set on successful completion."""
        return "pending_enrichment"

    def _create_error_result(
        self,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> "PreEnrichmentResult":
        """Create error result for this stage."""
        return PreEnrichmentResult(
            success=False,
            poster_id=poster_id,
            error=error,
            processing_time=processing_time,
        )

    async def _execute(
        self,
        poster_id: str,
        run_id: str,
        *,
        force: bool = False,  # noqa: ARG002 - Reserved for future use
    ) -> PreEnrichmentResult:
        """
        Execute Stage 2 Pre-Enrichment logic.

        @param poster_id: UUID of poster to process
        @param run_id: Unique run identifier
        @param force: Reserved for future use (force re-enrichment)
        @return: PreEnrichmentResult with processing status
        """
        stage = self.stage_name
        stage_start = time.time()

        # Step 1: Load poster metadata
        metadata = await self._load_metadata(poster_id)
        if not metadata:
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error="Poster not found",
            )

        user_urls = self._flatten_urls(metadata.get("user_provided_urls"))

        scrape_context = ScrapeContext(
            user_urls=user_urls,
            website_url=metadata.get("website_url"),
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

        # Step 2: Scrape website content from URLs
        scraped_content, event_page_content = await self._run_initial_scrape_stage(
            context=scrape_context,
            poster_text=metadata.get("extra_context"),
        )

        # Step 3: Run vision analysis and content moderation
        (
            organizer_result,
            error,
            organizer_processing_time,
        ) = await self._run_organizer_agent_analysis(
            metadata=metadata,
            scraped_content=scraped_content,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        if error:
            return PreEnrichmentResult(success=False, poster_id=poster_id, error=error)

        scraped_content, event_page_content = await self._retry_scrape_with_vision_text(
            context=scrape_context,
            vision_result=organizer_result,
            scraped_content=scraped_content,
            event_page_content=event_page_content,
        )

        # Step 4: Check content moderation
        moderation_error = await self._check_content_moderation(
            poster_id=poster_id,
            vision_result=organizer_result,
            processing_time=organizer_processing_time,
        )
        if moderation_error:
            return PreEnrichmentResult(success=False, poster_id=poster_id, error=moderation_error)

        # Step 5: Build context document + venue metadata
        context_doc, venue_entity, venue_data = await self._build_context_and_venue(
            metadata=metadata,
            vision_result=organizer_result,
            scraped_content=scraped_content,
            event_page_content=event_page_content,
            user_urls=scrape_context.user_urls,
        )

        organizer_result["vision_processing_time"] = organizer_processing_time

        # Step 7: Store results in a single transaction
        await self._store_stage2_results(
            poster_id=poster_id,
            vision_result=organizer_result,
            context_doc=context_doc,
            processing_time=time.time() - stage_start,
            venue_entity=venue_entity,
            venue_data=venue_data,
            location_hint=metadata.get("location_hint"),
        )

        return PreEnrichmentResult(
            success=True,
            poster_id=poster_id,
            vision_result=organizer_result,
            venue_data=venue_data,
            context_doc=context_doc,
        )

    async def _build_context_and_venue(
        self,
        *,
        metadata: dict[str, Any],
        vision_result: dict[str, Any],
        scraped_content: str,
        event_page_content: str,
        user_urls: list[str] | None,
    ) -> tuple[str, dict[str, Any] | None, dict[str, Any] | None]:
        context_doc = self._build_context_doc(
            vision_result=vision_result,
            scraped_content=scraped_content,
            event_page_content=event_page_content,
            metadata=metadata,
        )

        venue_entity, venue_data = await self._resolve_venue_pipeline(
            entities=vision_result.get("entities", []),
            location_hint=metadata.get("location_hint"),
            poster_text=vision_result.get("poster_text", ""),
            user_urls=user_urls,
            website_url=metadata.get("website_url"),
            venue_data=metadata.get("venue_data"),
        )

        return context_doc, venue_entity, venue_data

    async def _load_metadata(self, poster_id: str) -> dict[str, Any] | None:
        """Load and log poster metadata."""
        metadata = await self.poster_repo.load_metadata(poster_id)
        if not metadata:
            return None

        logger.info(f"   File: {metadata['file_path']}")
        user_urls = self._flatten_urls(metadata.get("user_provided_urls"))
        if user_urls:
            logger.info(f"   User URLs ({len(user_urls)}): {', '.join(user_urls)}")
        else:
            logger.info("   User URLs: None")
        logger.info(f"   Website URL: {metadata.get('website_url', 'None')}")
        logger.info(f"   Location hint: {metadata.get('location_hint', 'None')}")

        return metadata

    async def _run_organizer_agent_analysis(
        self,
        metadata: dict[str, Any],
        scraped_content: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> tuple[dict[str, Any], str | None, float]:
        """
        Run organizer agent analysis on poster image.

        @return: Tuple of (organizer_result, error_message). Error is None on success.
        """
        # Fetch existing event types for dynamic prompt injection
        logger.info("📋 Fetching existing event types...")
        existing_event_types = await self.organizer_storage.get_existing_event_types()
        logger.info(
            f"   Found {len(existing_event_types)} existing event types: "
            f"{', '.join(existing_event_types[:MIN_LIST_DISPLAY_LIMIT])}"
            f"{'...' if len(existing_event_types) > MIN_LIST_DISPLAY_LIMIT else ''}"
        )

        # Run vision analysis
        logger.info("👁️  Running organizer agent analysis...")
        analysis_context = OrganizerAgentContext(
            location_hint=metadata.get("location_hint"),
            extra_context=metadata.get("extra_context"),
            existing_event_types=tuple(existing_event_types),
            max_tokens=self.config.organizer_agent_max_tokens,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        organizer_analysis = await self.organizer_processor.analyze(
            image_path=metadata["file_path"],
            context_doc=scraped_content,
            context=analysis_context,
        )

        if not organizer_analysis.success or not organizer_analysis.vision_result:
            return {}, organizer_analysis.error or "Organizer agent analysis failed", 0.0

        logger.info(
            f"✅ Organizer agent analysis complete: "
            f"{len(organizer_analysis.vision_result.get('entities', []))} entities, "
            f"{len(organizer_analysis.vision_result.get('events', []))} events"
        )

        return organizer_analysis.vision_result, None, organizer_analysis.processing_time

    async def _check_content_moderation(
        self,
        poster_id: str,
        vision_result: dict[str, Any],
        processing_time: float,
    ) -> str | None:
        """
        Check content moderation. Returns error message if rejected, None if safe.
        """
        logger.info("🛡️  Checking content moderation...")
        moderation_result = self.content_moderator.check(vision_result)

        if not moderation_result.is_safe:
            logger.warning(
                f"❌ Poster rejected: {moderation_result.rejection_reason} - "
                f"{moderation_result.rejection_details}"
            )
            await self._handle_rejected_poster(
                poster_id=poster_id,
                vision_result=vision_result,
                rejection_reason=moderation_result.rejection_reason or "",
                rejection_details=moderation_result.rejection_details or "",
                processing_time=processing_time,
            )
            return f"Poster rejected: {moderation_result.rejection_reason}"

        logger.info("✅ Content moderation passed")
        return None

    def _build_context_doc(
        self,
        vision_result: dict[str, Any],
        scraped_content: str,
        event_page_content: str,
        metadata: dict[str, Any],
    ) -> str:
        """Build comprehensive context document from vision results and metadata."""
        logger.info("📋 Building comprehensive Context Document...")
        from local_pulse.pipeline.enrichment.context.context_document import (
            ContextDocumentInputs,
            build_context_document,
        )

        context_inputs = ContextDocumentInputs(
            poster_text=vision_result.get("poster_text", ""),
            vision_context=vision_result.get("vision_context", {}),
            events=vision_result.get("events", []),
            entities=vision_result.get("entities", []),
            scraped_content=scraped_content,
            user_provided_urls=metadata.get("user_provided_urls"),
            location_hint=metadata.get("location_hint"),
            extra_context=metadata.get("extra_context"),
            enriched_entities=None,
            website_url=metadata.get("website_url"),
            ticketing_url=metadata.get("ticketing_url"),
            event_page_content=event_page_content,
        )
        context_doc = build_context_document(inputs=context_inputs)
        logger.info(f"✅ Context Document built: {len(context_doc)} characters")
        return context_doc

    async def _store_stage2_results(
        self,
        *,
        poster_id: str,
        vision_result: dict[str, Any],
        context_doc: str,
        processing_time: float,
        venue_entity: dict[str, Any] | None,
        venue_data: dict[str, Any] | None,
        location_hint: str | None,
    ) -> None:
        logger.info("💾 Storing stage 2 results...")
        async with self.db_pool.acquire() as conn, conn.transaction():
            await self.event_repo.store_events(
                poster_id,
                vision_result.get("events", []),
                conn=conn,
            )

            if venue_entity:
                await self.venue_resolver.store_venue_entity(
                    VenueEntityStoreRequest(
                        poster_id=poster_id,
                        venue_entity=venue_entity,
                        venue_data=venue_data,
                        location_hint=location_hint,
                        conn=conn,
                    )
                )

            storage_input = OrganizerAgentStorageInput(
                poster_id=poster_id,
                vision_model=self.config.multimodal_model,
                vision_result=vision_result,
                context_doc=context_doc,
                processing_time=processing_time,
                is_safe=True,
            )
            await self.organizer_storage.store(storage_input, conn=conn)

        vision_context = vision_result.get("vision_context", {})
        event_type = vision_context.get("event_type")
        if event_type:
            await self.organizer_storage.register_event_type(event_type)

    def _flatten_urls(self, user_urls: list[Any] | None) -> list[str] | None:
        """Flatten nested URL lists if needed."""
        if not user_urls:
            return None

        flat_urls = []
        for url in user_urls:
            if isinstance(url, list):
                flat_urls.extend(url)
            else:
                flat_urls.append(str(url))
        return flat_urls

    async def _run_initial_scrape_stage(
        self,
        *,
        context: ScrapeContext,
        poster_text: str | None = None,
    ) -> tuple[str, str]:
        scrape_result = await self._scrape_website_content(context=context, poster_text=poster_text)
        return scrape_result.summary, scrape_result.structured_content

    async def _scrape_website_content(
        self,
        *,
        context: ScrapeContext,
        poster_text: str | None = None,
    ) -> ScrapeBatchResult:
        """
        Scrape and synthesize website content from available URLs.

        Uses BATCHED synthesis: all URLs are scraped first, then synthesized
        in a SINGLE LLM call (cost optimization - 1 call instead of N).
        """
        all_urls = []

        if context.user_urls:
            for url in context.user_urls:
                if url and url.strip():
                    all_urls.append(url.strip())

        if context.website_url and context.website_url.strip():
            all_urls.append(context.website_url.strip())

        if not all_urls:
            return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

        logger.info(f"🔄 Batch scraping {len(all_urls)} URL(s)")

        try:
            result = await scrape_and_synthesize_websites(
                urls=all_urls,
                api_key=self.config.openrouter_api_key,
                model=self.config.scraper_model or self.config.text_model,
                max_tokens=self.config.scraper_max_tokens,
                poster_id=context.poster_id,
                run_id=context.run_id,
                stage=context.stage,
                poster_text=poster_text,
            )

            if result.summary:
                logger.info(
                    "   ✅ Scraped %s chars from %s URL(s)",
                    len(result.summary),
                    len(result.urls),
                )
            return result

        except Exception as e:
            # Scraping is best-effort; proceed without context if it fails.
            logger.warning(f"   ⚠️  Batch scraping failed: {e}")
            return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

    async def _retry_scrape_with_vision_text(
        self,
        *,
        context: ScrapeContext,
        vision_result: dict[str, Any],
        scraped_content: str,
        event_page_content: str,
    ) -> tuple[str, str]:
        if (
            not scraped_content
            and not event_page_content
            and (context.user_urls or context.website_url)
        ):
            logger.info("🔁 Retrying scrape with vision-derived poster text")
            retry_scrape = await self._scrape_website_content(
                context=context,
                poster_text=vision_result.get("poster_text"),
            )
            scraped_content = retry_scrape.summary or scraped_content
            event_page_content = retry_scrape.structured_content or event_page_content

        return scraped_content, event_page_content

    async def _resolve_venue_pipeline(
        self,
        entities: list[dict[str, Any]],
        location_hint: str | None,
        poster_text: str,
        user_urls: list[str] | None,
        website_url: str | None,
        venue_data: dict[str, Any] | None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """
        Venue entity extraction pipeline (no external resolution).

        Returns (venue_entity, venue_data) tuple.
        """
        venue_entity = self.venue_resolver.find_venue_entity(entities, location_hint, poster_text)

        # Fallback: Try extracting from Instagram handles or URLs
        if not venue_entity:
            venue_entity = self.venue_resolver.extract_venue_from_fallbacks(
                poster_text=poster_text,
                user_urls=user_urls,
                website_url=website_url,
                location_hint=location_hint,
            )
            if venue_entity:
                logger.info(f"🔄 Fallback venue extraction: {venue_entity['name']}")

        # External venue resolution is disabled; rely on user-selected autocomplete data.
        if venue_entity:
            logger.info("🏢 Venue resolution skipped (autocomplete-only workflow)")

        return venue_entity, venue_data

    async def _handle_rejected_poster(
        self,
        poster_id: str,
        vision_result: dict[str, Any],
        rejection_reason: str,
        rejection_details: str,
        processing_time: float,
    ) -> None:
        """Handle rejected poster by storing moderation info and updating status."""
        storage_input = OrganizerAgentStorageInput(
            poster_id=poster_id,
            vision_model=self.config.multimodal_model,
            vision_result=vision_result,
            context_doc="",  # No context doc for rejected posters
            processing_time=processing_time,
            is_safe=False,
            rejection_reason=rejection_reason,
            rejection_details=rejection_details,
        )
        await self.organizer_storage.store_and_reject_poster(storage_input, self.poster_repo)
