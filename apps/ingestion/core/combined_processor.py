"""
Combined Detection & Vision Processor

Purpose:
    Unified processor merging duplicate detection and vision analysis.
    Replaces separate ingestion pipeline and vision processor.
    
Architecture:
    1. Moondream poster detection & cropping
    2. SSCD embedding extraction & duplicate check
    3. QR code detection (QReader + LLM fallback)
    4. Vision analysis (OpenRouter multimodal)
    5. Database persistence with status='pending_enrichment'
    
Critical Changes:
    - No intermediate 'pending_vision' status
    - Website scraping removed (moved to Stage 3 enrichment)
    - Single transaction updates both posters and vision_analysis tables
"""

import hashlib
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Tuple

import asyncpg
import numpy as np

from apps.ingestion.core.storage import get_storage_backend
from apps.ingestion.extractors.moondream_detector import MoondreamPosterDetector
from apps.ingestion.extractors.sscd_extractor import SSCDExtractor
from apps.ingestion.extractors.qr_decoder import decode_qr_code
from apps.shared.image_ingestor import ImageIngestor
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)


def _build_vision_prompt() -> str:
    """Build vision analysis prompt with valid entity types from EntityType enum."""
    valid_types = [
        EntityType.MUSICAL_PERFORMER.value,
        EntityType.VISUAL_ARTIST.value,
        EntityType.VENUE.value,
        EntityType.ORGANIZATION.value,
        EntityType.EVENT.value
    ]
    entity_types_list = ", ".join(valid_types)
    
    return f"""
You are an expert poster analyst combining computer vision, OCR, and entity reasoning.

Focus STRICTLY on the main poster content and produce a rich, structured JSON object with the following keys:

{{
  "vision_context": {{
    "overall_theme": str,
    "event_type": str,
    "visual_style": str,
    "atmosphere_tags": [str],
    "audience_tags": [str],
    "notable_clues": [str],
    "genre_hints": [str],
    "movement_tags": [str],
    "art_style_tags": [str]
  }},
  "poster_text": str,
  "events": [
    {{
      "title": str,
      "description": str,
      "datetime": str,
      "datetimes": [str],
      "schedule": [str],
      "location": str,
      "performers": [str],
      "pricing": [str]
    }}
  ],
  "entities": [
    {{
      "name": str,
      "entity_type": str,  # MUST be one of: {entity_types_list}
      "confidence": float,
      "insights": str,
      "search_query": str
    }}
  ],
  "website": {{
    "url": str,
    "source": str
  }}
}}

Rules:
- NEVER include text from outside the main poster
- Keep JSON strictly valid (double quotes, lowercase true/false)
- Provide empty strings or empty lists when data is missing
- Ensure "confidence" is a numeric value between 0 and 1

CRITICAL TITLE GENERATION RULES:
- The "title" field MUST be an attractive, descriptive event name that people would want to click on
- Format: "Artist/Performer at Venue" or "Event Name" (e.g., "HENGE at Tivoli Vredenburg", "Joan as Police Woman", "Illustratiemarkt")
- NEVER use generic descriptions like "Music performance with a theatrical, costumed group" or "Concert featuring..."
- ALWAYS prioritize the actual performer/artist name if visible on the poster
- If multiple performers, use the main headliner or combine them: "Artist A & Artist B at Venue"
- If no clear performer name, use the event name from the poster (e.g., "Illustratiemarkt", "Jazz Night")
- The title should be SHORT (max 60 characters) and immediately recognizable
- Generic descriptions belong in the "description" field, NOT the title

For "entity_type": Classify each entity using EXACTLY one of these types:
  * "musical_performer" - Bands, DJs, musicians, musical acts (use for ALL music performers)
  * "visual_artist" - Illustrators, designers, visual artists, non-musical performers
  * "venue" - Physical locations (clubs, theaters, galleries, pubs, cultural centers)
  * "organization" - NGOs, collectives, activist groups, sponsors, funders
  * "event" - Event series, festivals, recurring event brands

For "event_type": Detect the primary event category based on visual cues and content:
  * "music" - Concerts, festivals, band names, music venues, musical instruments
  * "activism" - Protests, demonstrations, political messaging, QR codes, activist organizations
  * "art" - Exhibitions, galleries, artist names, illustration markets, art fairs, visual art, design markets
  * "educational" - Workshops, seminars, talks, classes, lectures
  * "general" - If unclear or doesn't fit above categories

IMPORTANT: Illustration markets, art fairs, and design markets are ALWAYS "art" (not "market")

For "genre_hints": Only populate for MUSIC events (punk, metal, jazz, electronic, etc.)
For "movement_tags": Only populate for ACTIVISM events (environmental, social justice, etc.)
For "art_style_tags": Only populate for ART events (illustration, contemporary, abstract, etc.)

For "search_query" (per entity): Create SMART, context-aware search queries:
  
  CRITICAL LOCATION RULES:
  * Extract city from poster text (addresses, venue names, "in Amsterdam", etc.)
  * For VENUES and ORGANIZATIONS: ALWAYS add city if found ("Kapitaal Utrecht")
  * For PEOPLE (artists, musicians): Add city ONLY if they're explicitly local or it helps disambiguation
  * If no city found, use country ("Netherlands") for venues/orgs, nothing for people
  
  QUERY STRATEGY BY ENTITY TYPE:
  * Venues/Organizations: "{{name}} {{city}}" (e.g., "Kapitaal Utrecht", "Vogelfrei Utrecht")
  * People with common names: "{{name}} {{type}} {{city}}" (e.g., "John Smith musician Amsterdam")
  * People with unique names: Just "{{name}}" (e.g., "Zuza Loch", "Bob Mollema")
  * Ambiguous names: "{{name}} {{type}}" (e.g., "ORTEGA musician")
  
  EXAMPLES:
  * "Kapitaal Utrecht" → finds print studio, not financial capital
  * "Zuza Loch" → unique name, no extra words needed
  * "Vogelfrei Utrecht" → venue needs city
  * "John Smith illustrator Rotterdam" → common name needs disambiguation
  
  Keep queries SHORT (2-4 words). More keywords = worse results.

CRITICAL: DO NOT extract these as entities (metadata only):
- Dates, times, schedules
- Addresses, street names
- Prices, costs
- Website URLs, emails, phone numbers

DATE/TIME PARSING RULES (for events.datetime field):
- Extract dates exactly as shown on the poster
- Support multiple languages: Detect and parse dates in the language used on the poster
- Common day names: Monday/MAANDAG, Tuesday/DINSDAG, Wednesday/WOENSDAG, Thursday/DONDERDAG, Friday/VRIDAG, Saturday/ZATERDAG, Sunday/ZONDAG
- Common month names: January/JANUARI, February/FEBRUARI, March/MAART, April/APRIL, May/MEI, June/JUNI, July/JULI, August/AUGUSTUS, September/SEPTEMBER, October/OKTOBER, November/NOVEMBER, December/DECEMBER
- **CRITICAL YEAR DETECTION**: If year is not specified:
  1. Current date is {datetime.now().strftime('%Y-%m-%d')} (today is {datetime.now().strftime('%A, %B %d, %Y')})
  2. If poster includes a day name (e.g., "ZATERDAG 13 DECEMBER", "Saturday 13 December"), validate the day of week matches:
     - Check if the date in the CURRENT year matches the stated day of week
     - If it matches → use current year
     - If it doesn't match → try NEXT year (current year + 1)
  3. If no day name is provided:
     - Start with current year
     - **CRITICAL**: Events are ALWAYS in the future. If the resolved date (month + day in current year) is in the past, use NEXT year (current year + 1)
     - Example: If today is October 2025 and poster says "14 March", resolve to March 14, 2026 (not March 14, 2025 which is in the past)
- Users only upload future events - never resolve dates to the past
- Format datetime as ISO 8601 string (e.g., "2026-03-14T20:00:00+01:00")

QR CODE AND WEBSITE DETECTION:
- Look carefully for QR code patterns (black and white square grids, typically in corners or bottom of poster)
- If QR code is visible, READ and DECODE it to extract the full URL
- If explicit URL found in poster text (without QR), extract it directly
- Return the URL in website.url field
- Set source to "qr_code" if from QR code, "poster_text" if from visible text
- If no QR code and no URL visible, leave both url and source as empty strings

Respond with ONLY the JSON payload, no prose.
"""


@dataclass
class ProcessingResult:
    """
    Result container for combined processing pipeline.
    
    @param accepted: Whether poster was accepted
    @param poster_id: UUID if created
    @param rejection_reason: Why rejected if not accepted
    @param is_duplicate: Whether duplicate detected
    @param duplicate_poster_id: ID of existing duplicate
    @param sscd_similarity: Similarity score if duplicate
    @param vision_completed: Whether vision analysis succeeded
    @param processing_time: Total processing time
    @param qr_url: Detected QR URL if present
    @param event_title: Event title from vision (for URL slug)
    @param venue_name: Venue name from vision (may include city)
    """
    accepted: bool
    poster_id: Optional[str] = None
    rejection_reason: Optional[str] = None
    is_duplicate: bool = False
    duplicate_poster_id: Optional[str] = None
    sscd_similarity: Optional[float] = None
    vision_completed: bool = False
    event_title: Optional[str] = None
    venue_name: Optional[str] = None
    processing_time: float = 0.0
    qr_url: Optional[str] = None


def _extract_event_info_from_vision(vision_result: dict) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract event title and venue name from vision result for URL slug generation.
    
    Searches entities for Event and Venue types to build human-readable URLs.
    
    @param vision_result: Vision analysis JSON with entities
    @return: Tuple of (event_title, venue_name), either can be None
    """
    event_title = None
    venue_name = None
    
    entities = vision_result.get('entities', [])
    
    for entity in entities:
        entity_type = entity.get('entity_type', '').lower()
        name = entity.get('name', '')
        
        if not name:
            continue
            
        # Look for event entity
        if entity_type == 'event' and not event_title:
            event_title = name
            
        # Look for venue entity
        if entity_type == 'venue' and not venue_name:
            venue_name = name
    
    # Fallback: try events array if no event entity found
    if not event_title:
        events = vision_result.get('events', [])
        if events and isinstance(events, list) and len(events) > 0:
            first_event = events[0]
            if isinstance(first_event, dict):
                event_title = first_event.get('name') or first_event.get('title')
    
    return event_title, venue_name


class CombinedProcessor:
    """
    Combined processor for detection, deduplication, and vision analysis.
    
    Merges functionality from:
    - PosterIngestionPipeline (detection, dedupe, storage)
    - VisionProcessor (vision analysis, QR decode)
    """
    
    def __init__(self, db_pool: asyncpg.Pool, config):
        """
        Initialize combined processor.
        
        @param db_pool: Database connection pool
        @param config: Configuration object
        """
        self.db_pool = db_pool
        self.config = config
        
        # Initialize detection & deduplication components
        crops_dir = os.path.join(config.storage_dir, "poster_crops")
        self.poster_detector = MoondreamPosterDetector(
            api_key=config.moondream_api_key,
            storage_dir=crops_dir
        )
        
        self.sscd_extractor = SSCDExtractor(model_name="resnet50")
        self.storage_backend = get_storage_backend()
        
        # Initialize vision components
        self.image_ingestor = ImageIngestor(
            api_key=config.vision_api_key,
            model=config.vision_model
        )
        
        # Statistics
        self.stats = {
            'total_processed': 0,
            'accepted': 0,
            'rejected_no_poster': 0,
            'rejected_duplicate': 0,
            'vision_completed': 0,
            'vision_failed': 0
        }
        
        logger.info("🚀 Combined processor initialized")
        logger.info("   Detection: Moondream (no padding)")
        logger.info(f"   Deduplication: SSCD ResNet50 (threshold: {config.similarity_threshold})")
        logger.info(f"   Vision: {config.vision_model}")
        logger.info("   QR: QReader + LLM fallback")
    
    async def process_image(self, image_path: str) -> ProcessingResult:
        """
        Process new poster image through complete pipeline.
        
        Pipeline:
        1. Detect and crop poster
        2. Extract SSCD embedding and check duplicates
        3. If unique: store, decode QR, run vision, persist to DB
        
        @param image_path: Path to poster image file
        @return: ProcessingResult with full pipeline status
        """
        logger.info(f"📸 Processing image: {image_path}")
        start_time = time.time()
        
        # Validate image exists
        if not Path(image_path).exists():
            logger.error(f"❌ Image not found: {image_path}")
            return ProcessingResult(
                accepted=False,
                rejection_reason=f"Image file not found: {image_path}",
                processing_time=time.time() - start_time
            )
        
        try:
            # Step 1: Detect and crop poster
            logger.info("📐 Step 1: Detecting and cropping poster...")
            crop_result = self.poster_detector.detect_and_crop(image_path)
            
            if crop_result.num_posters == 0:
                logger.info("❌ Rejected: No poster detected")
                self.stats['rejected_no_poster'] += 1
                self.stats['total_processed'] += 1
                
                return ProcessingResult(
                    accepted=False,
                    rejection_reason="No poster detected in image",
                    processing_time=time.time() - start_time
                )
            
            if crop_result.num_posters > 1:
                logger.warning(f"⚠️  Multiple posters detected ({crop_result.num_posters}), using first")
            
            cropped_poster_path = crop_result.cropped_paths[0]
            logger.info(f"✅ Poster cropped ({crop_result.processing_time:.2f}s)")
            
            # Step 2: Extract SSCD embedding
            logger.info("🎨 Step 2: Extracting SSCD embedding...")
            embedding_result = self.sscd_extractor.extract_embedding(cropped_poster_path)
            logger.info(f"✅ Embedding extracted ({embedding_result.processing_time:.3f}s)")
            
            # Step 3: Check for duplicates
            logger.info("🔍 Step 3: Checking for duplicates...")
            similar_poster = await self._find_similar(embedding_result.embedding)
            
            if similar_poster:
                duplicate_id, similarity = similar_poster
                logger.info(f"🔄 Duplicate detected: poster_id={duplicate_id}, similarity={similarity:.3f}")
                
                self.stats['rejected_duplicate'] += 1
                self.stats['total_processed'] += 1
                
                return ProcessingResult(
                    accepted=False,
                    is_duplicate=True,
                    duplicate_poster_id=duplicate_id,
                    sscd_similarity=similarity,
                    rejection_reason=f"Duplicate poster (similarity: {similarity:.1%})",
                    processing_time=time.time() - start_time
                )
            
            # Step 4: Store poster
            logger.info("💾 Step 4: Storing poster...")
            embedding_hash = hashlib.md5(embedding_result.embedding.tobytes()).hexdigest()[:8]
            stored_path = self._store_poster(cropped_poster_path, embedding_hash)
            logger.info(f"✅ Stored: {stored_path}")
            
            # Step 5: QR code detection
            logger.info("🔍 Step 5: Detecting QR codes...")
            qr_url = await decode_qr_code(
                cropped_poster_path,
                api_key=self.config.vision_api_key,
                vision_model=self.config.vision_model
            )
            if qr_url:
                logger.info(f"✅ QR detected: {qr_url}")
            else:
                logger.info("ℹ️  No QR code found")
            
            # Step 6: Vision analysis
            logger.info("👁️  Step 6: Running vision analysis...")
            vision_result = await self._run_vision_analysis(cropped_poster_path, qr_url)
            logger.info(f"✅ Vision complete ({len(vision_result['entities'])} entities)")
            
            # Step 6.5: Scrape website if QR detected
            website_content = ""
            if qr_url:
                logger.info("🌐 Step 6.5: Scraping QR website...")
                from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_website
                
                website_content = await scrape_and_synthesize_website(
                    url=qr_url,
                    poster_text=vision_result.get('poster_text', ''),
                    vision_context=vision_result.get('vision_context', {}),
                    api_key=self.config.vision_api_key,
                    model=self.config.vision_model
                )
                
                if website_content:
                    logger.info(f"✅ Website scraped and synthesized: {len(website_content)} chars")
                else:
                    logger.warning(f"⚠️  Website scraping failed for {qr_url}")
            
            # Step 7: Store to database with vision results
            logger.info("💾 Step 7: Storing to database...")
            poster_id = await self._store_to_database(
                stored_path=stored_path,
                embedding=embedding_result.embedding,
                processing_time=time.time() - start_time,
                vision_result=vision_result,
                qr_url=qr_url,
                website_content=website_content
            )
            logger.info(f"✅ Database stored: poster_id={poster_id}")
            
            self.stats['accepted'] += 1
            self.stats['vision_completed'] += 1
            self.stats['total_processed'] += 1
            
            # Step 8: Trigger enrichment via Pub/Sub
            await self._trigger_enrichment_pubsub(poster_id)
            
            # Extract event info for URL slug generation
            event_title, venue_name = _extract_event_info_from_vision(vision_result)
            logger.info(f"📝 Extracted for slug: title='{event_title}', venue='{venue_name}'")
            
            return ProcessingResult(
                accepted=True,
                poster_id=poster_id,
                vision_completed=True,
                processing_time=time.time() - start_time,
                qr_url=qr_url,
                event_title=event_title,
                venue_name=venue_name
            )
            
        except Exception as e:
            logger.error(f"❌ Pipeline failed: {e}", exc_info=True)
            self.stats['total_processed'] += 1
            return ProcessingResult(
                accepted=False,
                rejection_reason=f"Pipeline error: {str(e)}",
                processing_time=time.time() - start_time
            )
    
    async def process_existing_poster(self, poster_id: str, file_path: str) -> ProcessingResult:
        """
        Process existing poster from database through pipeline.
        
        @param poster_id: Existing poster UUID
        @param file_path: Path to poster file (local or GCS)
        @return: ProcessingResult
        """
        logger.info(f"📸 Reprocessing poster_id={poster_id}")
        
        # Download from GCS if needed
        local_path = await self._get_local_path(file_path)
        
        try:
            # Run full pipeline on existing file
            result = await self.process_image(local_path)
            
            # Update existing poster record if successful
            if result.accepted and result.poster_id:
                async with self.db_pool.acquire() as conn:
                    await conn.execute("""
                        UPDATE posters
                        SET status = 'pending_enrichment',
                            updated_at = NOW()
                        WHERE poster_id = $1
                    """, poster_id)
            
            return result
            
        finally:
            # Cleanup temp file if downloaded from GCS
            if file_path.startswith('gs://') and local_path.startswith('/tmp/'):
                try:
                    Path(local_path).unlink(missing_ok=True)
                except Exception as e:
                    logger.warning(f"Failed to cleanup temp file: {e}")
    
    async def _find_similar(self, embedding: np.ndarray) -> Optional[Tuple[str, float]]:
        """
        Find similar poster in database using cosine similarity.
        
        @param embedding: Query embedding (2048-dim normalized)
        @return: Tuple of (poster_id, similarity) if similar found
        """
        query = """
            SELECT poster_id, sscd_embedding
            FROM posters
            WHERE sscd_embedding IS NOT NULL
        """
        
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(query)
        
        if not rows:
            return None
        
        best_match = None
        best_similarity = 0.0
        
        for row in rows:
            poster_id = str(row['poster_id'])
            stored_embedding = np.array(row['sscd_embedding'], dtype=np.float32)
            
            similarity = float(np.dot(embedding, stored_embedding))
            
            if similarity > best_similarity:
                best_similarity = similarity
                best_match = poster_id
        
        if best_similarity >= self.config.similarity_threshold:
            return best_match, best_similarity
        
        return None
    
    def _store_poster(self, image_path: str, embedding_hash: str) -> str:
        """
        Store poster using configured backend.
        
        @param image_path: Path to poster image
        @param embedding_hash: Hash for filename
        @return: Stored path/URI
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(image_path).suffix
        filename = f"{timestamp}_{embedding_hash}{file_extension}"
        destination_key = f"{self.config.storage_dir}/accepted/{filename}"
        
        return self.storage_backend.store_file(str(image_path), destination_key)
    
    async def _run_vision_analysis(self, image_path: str, qr_url: Optional[str]) -> dict:
        """
        Run vision analysis on poster.
        
        @param image_path: Path to cropped poster
        @param qr_url: Detected QR URL (if any)
        @return: Vision analysis JSON
        """
        # Run vision model
        vision_prompt = _build_vision_prompt()
        raw_response = self.image_ingestor.ingest_and_extract(
            image_source=image_path,
            custom_prompt=vision_prompt,
            max_tokens=4096,
            temperature=0.2,
            display_progress=False
        )
        
        # Parse response
        vision_json = self._parse_vision_response(raw_response)
        
        # Add QR URL to website field if detected
        if qr_url:
            vision_json['website'] = {
                'url': qr_url,
                'source': 'qr_code'
            }
        
        # Note: website_content is NOT populated here
        # Website scraping happens in Stage 3 enrichment
        
        return vision_json
    
    def _parse_vision_response(self, raw_response: str) -> dict:
        """
        Parse vision model response into structured JSON.
        
        @param raw_response: Raw text response
        @return: Parsed JSON structure
        """
        import json
        import re
        
        # Sanitize response
        sanitized = raw_response.strip()
        
        # Remove markdown code fences
        if sanitized.startswith("```"):
            first_newline = sanitized.find("\n")
            sanitized = sanitized[first_newline + 1:] if first_newline != -1 else ""
        
        if sanitized.endswith("```"):
            sanitized = sanitized[:-3]
        
        sanitized = sanitized.strip()
        
        try:
            vision_json = json.loads(sanitized)
            
            # Normalize entity types
            for entity in vision_json.get('entities', []):
                raw_type = entity.get('entity_type', '')
                if raw_type:
                    normalized = EntityType.normalize(raw_type)
                    entity['entity_type'] = normalized.value
            
            return vision_json
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse vision JSON: {e}")
            
            # Try to extract JSON
            json_match = re.search(r'\{.*\}', raw_response, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass
            
            # Return minimal valid structure
            return {
                "vision_context": {},
                "poster_text": "",
                "entities": [],
                "events": [],
                "website": {"url": "", "source": ""}
            }
    
    async def _store_to_database(
        self,
        stored_path: str,
        embedding: np.ndarray,
        processing_time: float,
        vision_result: dict,
        qr_url: Optional[str],
        website_content: str = ""
    ) -> str:
        """
        Store poster and vision results to database in single transaction.
        
        Creates records in both 'posters' and 'vision_analysis' tables.
        Sets status='pending_enrichment' directly (no vision_status).
        
        @param stored_path: Path to stored poster
        @param embedding: SSCD embedding
        @param processing_time: Total processing time
        @param vision_result: Vision analysis JSON
        @param qr_url: QR URL if detected
        @param website_content: Scraped and synthesized website content
        @return: Created poster_id
        """
        # Convert processing time to interval for database
        time_interval = timedelta(seconds=processing_time)
        embedding_list = embedding.tolist()
        
        async with self.db_pool.acquire() as conn:
            # First, check if poster with this text_hash already exists
            embedding_bytes = embedding.tobytes()
            text_hash = hashlib.md5(embedding_bytes).hexdigest()
            existing_poster_id = await conn.fetchval(
                "SELECT poster_id FROM posters WHERE text_hash = $1",
                text_hash
            )
            
            if existing_poster_id:
                logger.warning(f"⚠️  Poster with text_hash already exists (poster_id={existing_poster_id}), using existing poster and updating vision data...")
                poster_id = existing_poster_id
                # Delete existing vision_analysis to replace with new data
                await conn.execute(
                    "DELETE FROM vision_analysis WHERE poster_id = $1",
                    poster_id
                )
            else:
                # Insert new poster record
                async with conn.transaction():
                    poster_query = """
                        INSERT INTO posters (
                            text_hash, file_path, processing_date, total_processing_time,
                            vision_model, enrichment_providers, status,
                            sscd_embedding, embedding_model, embedding_extracted_at,
                            poster_text, overall_theme, visual_style
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                        RETURNING poster_id
                    """
                    
                    poster_id = await conn.fetchval(
                        poster_query,
                        text_hash,
                        stored_path,
                        datetime.now(),
                        time_interval,
                        self.config.vision_model,
                        [],
                        "pending_enrichment",  # Direct to enrichment, no vision_status
                        embedding_list,
                        "resnet50",
                        datetime.now(),
                        vision_result.get('poster_text', ''),
                        vision_result.get('vision_context', {}).get('overall_theme', ''),
                        vision_result.get('vision_context', {}).get('visual_style', '')
                    )
            
            # Insert vision_analysis record (outside transaction if we're updating existing poster)
            # Note: website_url/website_source stored in vision_result JSON for now
            vision_query = """
                INSERT INTO vision_analysis (
                    poster_id, vision_model, prompt_version, vision_result,
                    poster_text, text_hash, extracted_entities, extracted_events,
                    vision_context, processing_time, website_content,
                    created_at, updated_at
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            """
            
            import json
            
            # Add QR URL to vision_result JSON (since no dedicated columns yet)
            vision_result_with_qr = vision_result.copy()
            if qr_url:
                vision_result_with_qr['website'] = {
                    'url': qr_url,
                    'source': 'qr_code'
                }
            
            await conn.execute(
                vision_query,
                poster_id,
                self.config.vision_model,
                "v1",
                json.dumps(vision_result_with_qr),
                vision_result.get('poster_text', ''),
                text_hash,
                json.dumps(vision_result.get('entities', [])),
                json.dumps(vision_result.get('events', [])),
                json.dumps(vision_result.get('vision_context', {})),
                processing_time,
                website_content,  # Scraped website content from QR URL
                datetime.now(),
                datetime.now()
            )
        
        logger.info(f"💾 Created poster_id={poster_id} with vision analysis")
        return str(poster_id)
    
    
    async def _trigger_enrichment_pubsub(self, poster_id: str):
        """
        Trigger enrichment via Cloud Pub/Sub.
        
        Publishes message to 'poster-enrichment' topic.
        Enrichment worker subscribes and processes immediately.
        Falls back gracefully if Pub/Sub unavailable.
        
        @param poster_id: UUID of poster to enrich
        """
        try:
            from google.cloud import pubsub_v1
            
            project_id = os.getenv('GCP_PROJECT_ID', 'localpulse-469114')
            topic_name = os.getenv('ENRICHMENT_TOPIC', 'poster-enrichment')
            
            publisher = pubsub_v1.PublisherClient()
            topic_path = publisher.topic_path(project_id, topic_name)
            
            # Publish message with poster_id as attribute
            future = publisher.publish(
                topic_path,
                b'',  # Empty data payload
                poster_id=poster_id  # Metadata attribute
            )
            
            # Wait for publish to complete (usually <10ms)
            message_id = future.result(timeout=2.0)
            
            logger.info(f"✅ Published to Pub/Sub: poster_id={poster_id}, message_id={message_id}")
            
        except Exception as e:
            logger.warning(f"⚠️  Pub/Sub trigger failed: {e}")
            logger.info(f"   Poster {poster_id} stored with status='pending_enrichment'")
            logger.info(f"   Will be picked up by polling backup or manual trigger")
    
    async def _get_local_path(self, file_path: str) -> str:
        """
        Get local path to file, downloading from GCS if needed.
        
        @param file_path: Local or GCS path
        @return: Local file path
        """
        if file_path.startswith('gs://'):
            from google.cloud import storage
            
            logger.info(f"Downloading from GCS: {file_path}")
            
            bucket_name = file_path.split('/')[2]
            blob_path = '/'.join(file_path.split('/')[3:])
            
            client = storage.Client()
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(blob_path)
            
            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.jpg')
            blob.download_to_filename(temp_file.name)
            temp_file.close()
            
            return temp_file.name
        else:
            return file_path
    
    def get_stats(self) -> dict:
        """Get processing statistics."""
        return self.stats.copy()

