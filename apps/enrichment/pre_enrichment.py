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
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import asyncpg
from dateutil import parser as dateutil_parser

from apps.enrichment.config import WorkerConfig
from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.enrichment.prompts.vision_prompt import build_vision_prompt
from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_website
from apps.shared.entity_types import EntityType
from apps.shared.image_ingestor import ImageIngestor

logger = logging.getLogger(__name__)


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
    vision_result: Optional[Dict[str, Any]] = None
    venue_data: Optional[Dict[str, Any]] = None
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
            api_key=config.openrouter_api_key,
            model=config.multimodal_model
        )
        
        self.openrouter_client = OpenRouterClient(
            api_key=config.openrouter_api_key,
            model=config.multimodal_model
        )
        
        # Google Places extractor (optional - may not be configured)
        self.places_extractor = None
        if config.google_places_api_key:
            try:
                self.places_extractor = GooglePlacesExtractor(
                    api_key=config.google_places_api_key
                )
            except Exception as e:
                # SAFE TO CONTINUE: Google Places is optional - venue resolution will be skipped
                # but pre-enrichment can still succeed with vision analysis and context doc.
                # Don't re-raise - processor will work without Google Places.
                logger.warning(f"Google Places not available: {e}")
        
        logger.info("🚀 Pre-Enrichment Processor initialized")
        logger.info(f"   Vision model: {config.multimodal_model}")
        logger.info(f"   Google Places: {'✅' if self.places_extractor else '❌'}")
    
    async def process(self, poster_id: str) -> PreEnrichmentResult:
        """
        Process poster through Stage 2 Pre-Enrichment.
        
        @param poster_id: UUID of poster to process
        @type poster_id: str
        @return: PreEnrichmentResult with processing status
        @rtype: PreEnrichmentResult
        """
        start_time = time.time()
        logger.info(f"📸 Starting pre-enrichment for poster_id={poster_id}")
        
        try:
            # Step 1: Load poster metadata
            metadata = await self._load_poster_metadata(poster_id)
            if not metadata:
                return PreEnrichmentResult(
                    success=False,
                    poster_id=poster_id,
                    error="Poster not found",
                    processing_time=time.time() - start_time
                )
            
            logger.info(f"   File: {metadata['file_path']}")
            logger.info(f"   User URL: {metadata.get('user_provided_url', 'None')}")
            logger.info(f"   QR URL: {metadata.get('website_url', 'None')}")
            logger.info(f"   Location hint: {metadata.get('location_hint', 'None')}")
            
            # Step 2: Scrape website content from URLs
            logger.info("🌐 Step 2: Scraping website content...")
            scraped_content = await self._scrape_website_content(
                user_url=metadata.get('user_provided_url'),
                qr_url=metadata.get('website_url')
            )
            logger.info(f"✅ Scraped content: {len(scraped_content)} characters")
            
            # Step 3: Run vision analysis with scraped content
            logger.info("👁️  Step 3: Running vision analysis...")
            vision_result = await self._run_vision_analysis(
                image_path=metadata['file_path'],
                context_doc=scraped_content,  # Pass scraped content to help vision
                location_hint=metadata.get('location_hint'),
                extra_context=metadata.get('extra_context')
            )
            
            if not vision_result:
                return PreEnrichmentResult(
                    success=False,
                    poster_id=poster_id,
                    error="Vision analysis failed",
                    processing_time=time.time() - start_time
                )
            
            logger.info(f"✅ Vision analysis complete: {len(vision_result.get('entities', []))} entities, {len(vision_result.get('events', []))} events")
            
            # Step 3b: Build comprehensive Context Document
            logger.info("📋 Step 3b: Building comprehensive Context Document...")
            from apps.enrichment.context.context_document import build_context_document
            
            context_doc = build_context_document(
                poster_text=vision_result.get('poster_text', ''),
                vision_result=vision_result,
                vision_context=vision_result.get('vision_context', {}),
                events=vision_result.get('events', []),
                entities=vision_result.get('entities', []),
                scraped_content=scraped_content,
                user_provided_url=metadata.get('user_provided_url'),
                location_hint=metadata.get('location_hint'),
                extra_context=metadata.get('extra_context')
            )
            logger.info(f"✅ Context Document built: {len(context_doc)} characters")
            
            # Step 4: Infer location dynamically (NO hardcoded lists)
            location_hint = metadata.get('location_hint')
            if not location_hint:
                poster_text = vision_result.get('poster_text', '')
                location_hint = self._infer_location_from_text(poster_text)
                if location_hint:
                    logger.info(f"📍 Inferred location: {location_hint}")
            
            # Step 5: Resolve venue via Google Places
            venue_data = None
            venue_entity = self._find_venue_entity(vision_result.get('entities', []))
            if venue_entity and self.places_extractor:
                logger.info(f"🏢 Step 5: Resolving venue: {venue_entity['name']}")
                venue_data = await self._resolve_venue(venue_entity, location_hint)
                if venue_data:
                    logger.info(f"✅ Venue resolved: {venue_data.get('name', 'Unknown')}")
                else:
                    logger.warning("⚠️  Venue resolution failed")
            elif venue_entity and not self.places_extractor:
                logger.warning("⚠️  Google Places not configured - skipping venue resolution")
            
            # Store venue to entities table for frontend queries
            if venue_data and venue_entity:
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
                processing_time=processing_time
            )
            
            # Step 7b: Store events from vision_analysis to events table
            logger.info("💾 Step 7b: Storing events to events table...")
            await self._store_events_from_vision(poster_id, vision_result.get('events', []))
            
            # Step 8: Update status to 'enriched' (Stage 2 produces 80% value - preview card ready)
            # Stage 3 (deep enrichment) is optional polish - can run later without blocking frontend
            await self._update_poster_status(poster_id, 'enriched')
            
            logger.info(f"✅ Pre-enrichment complete: {processing_time:.2f}s")
            
            return PreEnrichmentResult(
                success=True,
                poster_id=poster_id,
                vision_result=vision_result,
                venue_data=venue_data,
                context_doc=context_doc,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"❌ Pre-enrichment failed: {e}", exc_info=True)
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def _load_poster_metadata(self, poster_id: str) -> Optional[Dict[str, Any]]:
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
                user_provided_url,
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
        user_url: Optional[str],
        qr_url: Optional[str]
    ) -> str:
        """
        Scrape and synthesize website content from available URLs.
        
        Scrapes user-provided URL and QR-detected URL, synthesizes into content.
        This content is later combined with vision analysis to build the
        comprehensive Context Document.
        
        @param user_url: User-provided website URL
        @type user_url: Optional[str]
        @param qr_url: QR-detected website URL
        @type qr_url: Optional[str]
        @return: Synthesized website content
        @rtype: str
        """
        parts = []
        
        # Scrape user-provided URL
        if user_url:
            logger.info(f"   Scraping user URL: {user_url}")
            try:
                content = await scrape_and_synthesize_website(
                    url=user_url,
                    poster_text="",  # Not available yet
                    vision_context={},
                    api_key=self.config.openrouter_api_key,
                    model=self.config.multimodal_model
                )
                if content:
                    parts.append(f"FROM USER URL:\n{content}")
                    logger.info(f"   ✅ Scraped {len(content)} characters")
            except Exception as e:
                # SAFE TO CONTINUE: Website scraping is optional - context doc can be built
                # from QR URL or poster text alone. Log and continue without user URL content.
                logger.warning(f"   ⚠️  Failed to scrape user URL: {e}")
                # Don't re-raise - continue building context doc from other sources
        
        # Scrape QR-detected URL (if different from user URL)
        if qr_url and qr_url != user_url:
            logger.info(f"   Scraping QR URL: {qr_url}")
            try:
                content = await scrape_and_synthesize_website(
                    url=qr_url,
                    poster_text="",
                    vision_context={},
                    api_key=self.config.openrouter_api_key,
                    model=self.config.multimodal_model
                )
                if content:
                    parts.append(f"FROM QR CODE:\n{content}")
                    logger.info(f"   ✅ Scraped {len(content)} characters")
            except Exception as e:
                # SAFE TO CONTINUE: QR URL scraping is optional - context doc can be built
                # from user URL or poster text alone. Log and continue without QR URL content.
                logger.warning(f"   ⚠️  Failed to scrape QR URL: {e}")
                # Don't re-raise - continue building context doc from other sources
        
        return "\n\n".join(parts)
    
    async def _run_vision_analysis(
        self,
        image_path: str,
        context_doc: str,
        location_hint: Optional[str],
        extra_context: Optional[str]
    ) -> Optional[Dict[str, Any]]:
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
        # Build prompt with Context Doc injection
        prompt = build_vision_prompt(
            context_doc=context_doc,
            location_hint=location_hint or "",
            extra_context=extra_context or ""
        )
        
        # Run multimodal vision analysis
        try:
            # Use ImageIngestor for multimodal analysis
            vision_start = time.time()
            
            # Check if image_path is a URL or file path
            if not os.path.exists(image_path):
                logger.error(f"Image file not found: {image_path}")
                return None
            
            response = self.image_ingestor.ingest_and_extract(
                image_path,
                custom_prompt=prompt,
                max_tokens=4096,
                temperature=0.1,
                display_progress=False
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
    
    def _parse_vision_response(self, response: str) -> Dict[str, Any]:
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
        json_match = re.search(r'```(?:json)?\s*(\{.*\})\s*```', response, re.DOTALL)
        if json_match:
            response = json_match.group(1)
        else:
            # Try to find JSON object directly
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                response = json_match.group(0)
        
        try:
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse vision JSON: {e}")
            logger.debug(f"Response: {response[:500]}")
            raise
    
    def _infer_location_from_text(self, poster_text: str) -> Optional[str]:
        """
        Infer location from poster text using patterns, NOT hardcoded lists.
        
        Looks for patterns like:
        - "@ VenueName, CityName"
        - "VenueName Utrecht"
        - Address patterns with postal codes
        
        Returns None if no location found (Google Places will use broader search).
        
        @param poster_text: Extracted poster text
        @type poster_text: str
        @return: Inferred location or None
        @rtype: Optional[str]
        """
        if not poster_text:
            return None
        
        # Pattern: word followed by Netherlands postal code (1234 AB format)
        postal_match = re.search(r'([A-Za-z\s]+)\s+\d{4}\s*[A-Z]{2}', poster_text)
        if postal_match:
            return postal_match.group(0).strip()
        
        # Pattern: "@ VenueName, CityName" or "at VenueName, CityName"
        at_pattern = re.search(r'[@at]\s+[^,]+,\s*([A-Z][a-z]+)', poster_text, re.IGNORECASE)
        if at_pattern:
            return at_pattern.group(1)
        
        # Pattern: "VenueName CityName" (common format)
        # Look for capitalized words followed by country indicators
        # This is a simple heuristic - could be improved
        # NO hardcoded city lists - just look for country indicators
        country_pattern = re.search(r'([A-Z][a-z]+)\s+(?:Netherlands|NL|Holland)', poster_text, re.IGNORECASE)
        if country_pattern:
            # Return the word before country indicator (likely city name)
            return country_pattern.group(1)
        
        # No location found - return None, let Google Places search broader
        return None
    
    def _find_venue_entity(self, entities: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Find venue entity from extracted entities.
        
        @param entities: List of extracted entities
        @type entities: List[Dict[str, Any]]
        @return: Venue entity dict or None
        @rtype: Optional[Dict[str, Any]]
        """
        for entity in entities:
            entity_type = entity.get('entity_type', '').lower()
            if entity_type == EntityType.VENUE.value:
                return entity
        return None
    
    async def _resolve_venue(
        self,
        venue_entity: Dict[str, Any],
        location_hint: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Resolve venue via Google Places with dynamic location.
        
        @param venue_entity: Venue entity from vision extraction
        @type venue_entity: Dict[str, Any]
        @param location_hint: Location hint for disambiguation
        @type location_hint: Optional[str]
        @return: Resolved venue data or None
        @rtype: Optional[Dict[str, Any]]
        """
        if not self.places_extractor:
            return None
        
        # Build query with location if available
        query = venue_entity['name']
        if location_hint:
            query = f"{venue_entity['name']} {location_hint}"
        # No hardcoded fallback like "Netherlands" - let Google Places handle it
        
        try:
            results = self.places_extractor.search_places(query, max_results=3)
            if results and len(results) > 0:
                place = results[0]
                
                # Extract structured data
                display_name = place.get('displayName', {})
                if isinstance(display_name, dict):
                    name = display_name.get('text', venue_entity['name'])
                else:
                    name = str(display_name)
                
                return {
                    'name': name,
                    'address': place.get('address') or place.get('formattedAddress'),
                    'rating': place.get('rating'),
                    'google_maps_uri': place.get('googleMapsUri') or place.get('google_maps_uri'),
                    'phone': place.get('internationalPhoneNumber') or place.get('phone_international'),
                    'website': place.get('websiteUri') or place.get('website'),
                    'addressComponents': place.get('addressComponents', [])
                }
        except Exception as e:
            # SAFE TO CONTINUE: Venue resolution is optional - pre-enrichment can succeed
            # without venue data. Vision analysis and context doc are sufficient for preview card.
            logger.warning(f"⚠️  Venue resolution failed for '{venue_entity['name']}': {e}")
            # Don't re-raise - return None to indicate venue not resolved
        
        return None
    
    async def _store_venue_entity(
        self,
        poster_id: str,
        venue_entity: Dict[str, Any],
        venue_data: Dict[str, Any]
    ) -> None:
        """
        Store resolved venue as entity for frontend queries.
        
        Frontend expects venue entities in the entities table with entity_type='venue'
        and google_places JSONB populated.
        
        @param poster_id: UUID of poster
        @type poster_id: str
        @param venue_entity: Venue entity from vision extraction
        @type venue_entity: Dict[str, Any]
        @param venue_data: Resolved venue data from Google Places
        @type venue_data: Dict[str, Any]
        """
        async with self.db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO entities (
                    poster_id, name, entity_type, confidence,
                    google_places, enriched_at
                ) VALUES ($1, $2, $3, $4, $5, NOW())
                ON CONFLICT (poster_id, name, entity_type) DO UPDATE SET
                    google_places = EXCLUDED.google_places,
                    enriched_at = EXCLUDED.enriched_at,
                    updated_at = NOW()
            """,
                poster_id,
                venue_data.get('name', venue_entity['name']),
                'venue',
                venue_entity.get('confidence', 0.9),
                json.dumps(venue_data)
            )
        logger.info(f"💾 Stored venue entity: {venue_data.get('name')}")
    
    async def _store_results(
        self,
        poster_id: str,
        vision_result: Dict[str, Any],
        venue_data: Optional[Dict[str, Any]],
        context_doc: str,
        processing_time: float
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
        poster_text = vision_result.get('poster_text', '')
        entities = vision_result.get('entities', [])
        events = vision_result.get('events', [])
        vision_context = vision_result.get('vision_context', {})
        event_type = vision_context.get('event_type')
        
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
                website_content,
                processing_time
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            ON CONFLICT (poster_id) DO UPDATE SET
                vision_model = EXCLUDED.vision_model,
                prompt_version = EXCLUDED.prompt_version,
                vision_result = EXCLUDED.vision_result,
                poster_text = EXCLUDED.poster_text,
                extracted_entities = EXCLUDED.extracted_entities,
                extracted_events = EXCLUDED.extracted_events,
                vision_context = EXCLUDED.vision_context,
                event_type = EXCLUDED.event_type,
                website_content = EXCLUDED.website_content,
                processing_time = EXCLUDED.processing_time,
                updated_at = NOW()
        """
        
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                query,
                poster_id,
                self.config.multimodal_model,
                "stage2_pre_enrichment_v1",  # Prompt version
                json.dumps(vision_result),
                poster_text,
                json.dumps(entities),
                json.dumps(events),
                json.dumps(vision_context),
                event_type,
                context_doc,
                processing_time
            )
        
        logger.info("✅ Results stored to vision_analysis table")
    
    async def _store_events_from_vision(
        self,
        poster_id: str,
        events: List[Dict[str, Any]]
    ) -> None:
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
        
        async with self.db_pool.acquire() as conn:
            async with conn.transaction():
                # Delete existing events for this poster (idempotency)
                await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
                
                # Insert new events
                for event in events:
                    # Map vision prompt key 'datetime' to database column 'event_datetime'
                    # Also handle 'event_datetime' from website parser
                    event_datetime = event.get('datetime') or event.get('event_datetime')
                    if event_datetime:
                        if isinstance(event_datetime, str):
                            try:
                                event_datetime = dateutil_parser.isoparse(event_datetime)
                            except (ValueError, TypeError) as e:
                                # SAFE TO CONTINUE: Invalid datetime string is set to None.
                                # The event can still be stored without a datetime - other fields (title, description, etc.)
                                # are sufficient for the frontend to display the event.
                                logger.warning(f"Failed to parse event_datetime: {event_datetime}, error: {e}")
                                event_datetime = None
                        # If already a datetime object, use it directly
                        elif hasattr(event_datetime, 'isoformat'):
                            pass  # Already a datetime object
                        else:
                            logger.warning(f"event_datetime is unexpected type: {type(event_datetime)}")
                            event_datetime = None
                    else:
                        event_datetime = None
                    
                    # Map vision prompt key 'datetimes' to database column 'event_datetimes'
                    event_datetimes = event.get('datetimes', []) or event.get('event_datetimes', [])
                    parsed_datetimes = []
                    if event_datetimes:
                        for dt_str in event_datetimes:
                            try:
                                if isinstance(dt_str, str):
                                    parsed_datetimes.append(dateutil_parser.isoparse(dt_str))
                                else:
                                    parsed_datetimes.append(dt_str)
                            except (ValueError, TypeError) as e:
                                # SAFE TO CONTINUE: Invalid datetime strings in array are skipped.
                                # We continue processing other valid datetimes rather than failing the entire event.
                                logger.warning(f"Failed to parse event_datetime in array: {dt_str}, error: {e}")
                                continue
                    
                    # Handle pricing - ensure it's a dict
                    pricing = event.get('pricing', {})
                    if isinstance(pricing, str):
                        # If pricing is a string, wrap it in details field
                        pricing = {'details': pricing}
                    elif isinstance(pricing, list):
                        # If pricing is an array, try to parse it
                        import re
                        prices = []
                        for price_str in pricing:
                            if isinstance(price_str, str):
                                match = re.search(r'([€$£]?)\s*(\d+\.?\d*)', price_str)
                                if match:
                                    prices.append(float(match.group(2)))
                        if prices:
                            currency_map = {'€': 'EUR', '$': 'USD', '£': 'GBP'}
                            currency_symbol = re.search(r'([€$£])', pricing[0] if pricing else '€')
                            currency = currency_map.get(currency_symbol.group(1) if currency_symbol else '€', 'EUR')
                            if len(prices) == 1:
                                pricing = {'amount': prices[0], 'currency': currency, 'details': ' | '.join(pricing)}
                            else:
                                pricing = {'min': min(prices), 'max': max(prices), 'currency': currency, 'details': ' | '.join(pricing)}
                        else:
                            pricing = {'details': ' | '.join(pricing) if isinstance(p, str) else str(p) for p in pricing}
                    elif not isinstance(pricing, dict):
                        pricing = {}
                    
                    # Get schedule (DATE strings only) and time_info separately
                    schedule = event.get('schedule', [])
                    time_info = event.get('time_info', [])
                    
                    # If time_info exists but schedule doesn't have dates, try to extract date from event_datetime
                    if time_info and not schedule and event_datetime:
                        from datetime import datetime
                        if isinstance(event_datetime, datetime):
                            # Format as human-readable date
                            schedule = [event_datetime.strftime('%A, %d %B %Y')]
                    
                    await conn.execute("""
                        INSERT INTO events (
                            poster_id, title, description, schedule,
                            event_datetime, event_datetimes,
                            location, performers, pricing
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                    """,
                        poster_id,
                        event.get('title', 'Untitled Event'),
                        event.get('description', ''),
                        schedule,
                        event_datetime,
                        parsed_datetimes if parsed_datetimes else None,
                        event.get('location', ''),
                        event.get('performers', []),
                        json.dumps(pricing)
                    )
        
        logger.info(f"💾 Stored {len(events)} events for poster_id={poster_id}")
    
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
