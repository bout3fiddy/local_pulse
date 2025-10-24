"""
Vision Processor - Stage 2: Vision/OCR Analysis Only

Purpose:
    Runs vision analysis on posters to extract structured data.
    No external enrichment - just vision model output.
    
    Outputs: entities, events, poster_text, vision_context
"""

import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import asyncpg
from google.cloud import storage

from apps.de_onderbuik.scrapers.ingest_image import ImageIngestor
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)


# Build vision prompt dynamically with valid entity types from enum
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

For "entity_type": Classify each entity using EXACTLY one of these types:
  * "musical_performer" - Bands, DJs, musicians, musical acts (use for ALL music performers)
  * "visual_artist" - Illustrators, designers, visual artists, non-musical performers
  * "venue" - Physical locations (clubs, theaters, galleries, pubs, cultural centers)
  * "organization" - NGOs, collectives, activist groups, sponsors, funders
  * "event" - Event series, festivals, recurring event brands

For "event_type": Detect the primary event category based on visual cues and content:
  * "music" - Concerts, festivals, band names, music venues, musical instruments
  * "activism" - Protests, demonstrations, political messaging, QR codes, activist organizations
  * "art" - Exhibitions, galleries, artist names, illustration markets, visual art
  * "educational" - Workshops, seminars, talks, classes, lectures
  * "market" - Fairs, bazaars, vendor events, craft markets
  * "community" - Neighborhood gatherings, community events, local celebrations
  * "general" - If unclear or doesn't fit above categories

For "genre_hints": Only populate for MUSIC events (punk, metal, jazz, electronic, etc.)
For "movement_tags": Only populate for ACTIVISM events (environmental, social justice, etc.)
For "art_style_tags": Only populate for ART events (illustration, contemporary, abstract, etc.)

For "search_query" (per entity): Create a context-aware search query using:
  * Entity name (always)
  * Entity type (musician, illustrator, organization, etc.)  
  * 1-2 relevant tags based on event_type (genre_hints, movement_tags, or art_style_tags)
  * Location if helpful for disambiguation
  * Example: "ORTEGA musician doom metal" or "Jane Smith illustrator contemporary art"
  * Keep concise (4-6 words) but SPECIFIC enough to disambiguate

CRITICAL: DO NOT extract these as entities (metadata only):
- Dates, times, schedules
- Addresses, street names
- Prices, costs
- Website URLs, emails, phone numbers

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
class VisionResult:
    """
    Result from vision analysis.
    
    @param poster_text: Extracted OCR text
    @type poster_text: str
    @param entities: List of detected entities with search queries
    @type entities: List[Dict[str, Any]]
    @param events: List of extracted events
    @type events: List[Dict[str, Any]]
    @param vision_context: Vision analysis context
    @type vision_context: Dict[str, Any]
    @param raw_json: Full raw JSON response
    @type raw_json: Dict[str, Any]
    @param processing_time: Time taken for vision analysis
    @type processing_time: float
    @param website_content: LLM-synthesized event context from scraped website
    @type website_content: str
    """
    poster_text: str
    entities: List[Dict[str, Any]]
    events: List[Dict[str, Any]]
    vision_context: Dict[str, Any]
    raw_json: Dict[str, Any]
    processing_time: float
    website_content: str = ""


class VisionProcessor:
    """
    Vision analysis processor for Stage 2.
    
    Includes vision/OCR, QR code detection, and website scraping/synthesis.
    """
    
    def __init__(self, vision_model: Optional[str] = None, vision_api_key: Optional[str] = None):
        """
        Initialize vision processor.
        
        @param vision_model: Vision model name
        @type vision_model: Optional[str]
        @param vision_api_key: API key for vision model
        @type vision_api_key: Optional[str]
        """
        # Load environment variables
        from dotenv import load_dotenv
        load_dotenv()
        
        from apps.vision_worker.config import load_config
        
        # Load config if not provided
        if vision_model is None or vision_api_key is None:
            config = load_config()
            vision_model = vision_model or config.vision_model
            vision_api_key = vision_api_key or config.vision_api_key
        
        self.vision_model = vision_model
        self.prompt_version = os.getenv("PROMPT_VERSION", "v1")
        self.vision_api_key = vision_api_key
        
        self.ingestor = ImageIngestor(
            api_key=vision_api_key,
            model=vision_model
        )
        
        logger.info(f"Vision processor initialized: {vision_model}")
    
    async def process(self, poster_id: str, db_pool: asyncpg.Pool, gcs_path: str) -> VisionResult:
        """
        Process poster through vision analysis.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param gcs_path: GCS path to poster image
        @type gcs_path: str
        @return: Vision analysis result
        @rtype: VisionResult
        """
        start_time = time.time()
        
        # Download from GCS or use local path
        image_path = await self._get_image_path(gcs_path)
        
        try:
            # Run vision analysis
            logger.info(f"Running vision analysis on: {image_path}")
            
            raw_response = self.ingestor.ingest_and_extract(
                image_source=image_path,
                custom_prompt=VISION_ANALYSIS_PROMPT,
                max_tokens=4096,
                temperature=0.2,
                display_progress=False
            )
            
            # Parse JSON response
            vision_json = self._parse_vision_response(raw_response)
            
            # Handle QR code decoding if vision detected QR but no URL
            website = vision_json.get('website', {})
            if website.get('source') == 'qr_code' and not website.get('url'):
                logger.info("🔍 QR code detected but not decoded - using QReader with LLM fallback...")
                
                # Use the new robust QR decoder
                from apps.vision_worker.qr_decoder import decode_qr_code
                
                qr_url = await decode_qr_code(
                    image_path,
                    api_key=self.vision_api_key,
                    vision_model=self.vision_model
                )
                
                if qr_url:
                    vision_json['website']['url'] = qr_url
                    logger.info(f"✅ QR code decoded: {qr_url}")
            
            # Scrape and synthesize website content if URL was detected
            website_content = ""
            website = vision_json.get('website', {})
            if website.get('url'):
                website_url = website['url']
                logger.info(f"🌐 Website detected from vision: {website_url}")
                
                # Scrape and synthesize website content
                website_content = self._scrape_and_synthesize_website(
                    website_url,
                    vision_json.get('poster_text', ''),
                    vision_json.get('vision_context', {})
                )
                
                if website_content:
                    logger.info(f"✅ Website content synthesized ({len(website_content)} chars)")
                else:
                    logger.warning(f"⚠️ Failed to scrape/synthesize website content")
            
            processing_time = time.time() - start_time
            
            # Build result
            result = VisionResult(
                poster_text=vision_json.get('poster_text', ''),
                entities=vision_json.get('entities', []),
                events=vision_json.get('events', []),
                vision_context=vision_json.get('vision_context', {}),
                raw_json=vision_json,
                processing_time=processing_time,
                website_content=website_content
            )
            
            logger.info(
                f"Vision analysis complete: {len(result.entities)} entities, "
                f"{len(result.events)} events, {processing_time:.2f}s"
            )
            
            return result
            
        finally:
            # Cleanup temp file if created
            if image_path.startswith('/tmp/'):
                try:
                    Path(image_path).unlink(missing_ok=True)
                except Exception as e:
                    logger.warning(f"Failed to cleanup temp file: {e}")
    
    async def _get_image_path(self, gcs_path: str) -> str:
        """
        Get local path to image (download from GCS if needed).
        
        @param gcs_path: GCS path or local path
        @type gcs_path: str
        @return: Local file path
        @rtype: str
        """
        if gcs_path.startswith('gs://'):
            # Download from GCS
            logger.info(f"Downloading from GCS: {gcs_path}")
            
            # Parse GCS URI
            bucket_name = gcs_path.split('/')[2]
            blob_path = '/'.join(gcs_path.split('/')[3:])
            
            # Download to temp file
            client = storage.Client()
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(blob_path)
            
            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.jpg')
            blob.download_to_filename(temp_file.name)
            temp_file.close()
            
            return temp_file.name
        else:
            # Local path
            return gcs_path
    
    def _parse_vision_response(self, raw_response: str) -> Dict[str, Any]:
        """
        Parse vision model response into structured JSON.
        
        @param raw_response: Raw text response from vision model
        @type raw_response: str
        @return: Parsed JSON structure
        @rtype: Dict[str, Any]
        """
        # Sanitize response (remove markdown, clean JSON)
        sanitized = raw_response.strip()
        
        # Remove markdown code fences
        if sanitized.startswith("```"):
            first_newline = sanitized.find("\n")
            sanitized = sanitized[first_newline + 1:] if first_newline != -1 else ""
        
        if sanitized.endswith("```"):
            sanitized = sanitized[:-3]
        
        sanitized = sanitized.strip()
        
        try:
            # Parse JSON
            vision_json = json.loads(sanitized)
            
            # Normalize entity types to standard enum values
            for entity in vision_json.get('entities', []):
                raw_type = entity.get('entity_type', '')
                if raw_type:
                    normalized = EntityType.normalize(raw_type)
                    entity['entity_type'] = normalized.value
                    
                    if raw_type.lower() != normalized.value:
                        logger.info(f"🔄 Normalized entity type: '{raw_type}' → '{normalized.value}' for entity '{entity.get('name', 'unknown')}'")
            
            return vision_json
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse vision JSON: {e}")
            logger.error(f"Raw response: {raw_response[:500]}...")
            
            # Try to extract JSON from response
            import re
            json_match = re.search(r'\{.*\}', raw_response, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass
            
            # Return minimal valid structure
            return {
                "vision_context": {
                    "overall_theme": "Vision analysis failed",
                    "event_type": "general",
                    "visual_style": "Unknown",
                    "atmosphere_tags": [],
                    "audience_tags": [],
                    "notable_clues": [],
                    "genre_hints": [],
                    "movement_tags": [],
                    "art_style_tags": []
                },
                "poster_text": "",
                "entities": [],
                "events": [],
                "website": {"url": "", "source": ""}
            }
    
    def _scrape_and_synthesize_website(
        self,
        url: str,
        poster_text: str,
        vision_context: Dict[str, Any]
    ) -> str:
        """
        Scrape website and synthesize content into event context.
        Handles URL shorteners and dead links intelligently.
        
        @param url: Website URL to scrape
        @type url: str
        @param poster_text: Poster text for context
        @type poster_text: str
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @return: Synthesized event context from website
        @rtype: str
        """
        try:
            import requests
            from bs4 import BeautifulSoup
            from urllib.parse import urlparse
            
            logger.info(f"🌐 Scraping website: {url}")
            
            # Try scraping the URL with redirects
            try:
                response = requests.get(
                    url,
                    timeout=10,
                    allow_redirects=True,
                    headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}
                )
                response.raise_for_status()
                logger.info(f"✅ Website loaded (final URL: {response.url})")
                
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                # URL shortener or dead link - try to infer actual domain
                logger.warning(f"⚠️ Original URL failed: {e}")
                
                # Extract domain hints from URL path and poster text
                parsed = urlparse(url)
                path_parts = parsed.path.strip('/').split('/')
                
                # Look for domain hints in path (e.g., qr.link/e/Vogelfrei → vogelfrei)
                # or in poster text
                domain_hint = None
                for part in path_parts:
                    if len(part) > 3 and part.lower() in poster_text.lower():
                        domain_hint = part.lower()
                        break
                
                if domain_hint:
                    # Try common TLDs
                    for tld in ['.nl', '.com', '.org']:
                        fallback_url = f'https://www.{domain_hint}{tld}'
                        logger.info(f"🔄 Trying fallback URL: {fallback_url}")
                        
                        try:
                            response = requests.get(
                                fallback_url,
                                timeout=10,
                                allow_redirects=True,
                                headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}
                            )
                            response.raise_for_status()
                            logger.info(f"✅ Fallback successful: {response.url}")
                            break
                        except:
                            continue
                    else:
                        raise  # Re-raise original exception if all fallbacks fail
                else:
                    raise  # Re-raise if no domain hint found
            
            # Parse HTML
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove script, style, nav, footer elements
            for element in soup(['script', 'style', 'nav', 'footer', 'header']):
                element.decompose()
            
            # Extract text content
            page_text = soup.get_text(separator=' ', strip=True)
            
            # Clean up whitespace
            page_text = ' '.join(page_text.split())
            
            # Limit to first 3000 chars for LLM processing
            page_text = page_text[:3000]
            
            logger.info(f"📄 Scraped {len(page_text)} characters from website")
            
            # Synthesize with LLM
            from apps.de_onderbuik.core.openrouter import OpenRouterClient
            
            openrouter = OpenRouterClient(
                api_key=self.vision_api_key,
                model=self.vision_model
            )
            
            synthesis_prompt = f"""You are synthesizing website content into event context.

POSTER CONTEXT:
{poster_text}

POSTER THEME: {vision_context.get('overall_theme', 'Unknown')}

WEBSITE CONTENT:
{page_text}

YOUR TASK:
Extract and synthesize event-relevant information from the website that adds value beyond what's on the poster.

Focus on:
- Event background and purpose
- Organizer information and mission
- Additional context about performers/participants
- Important details not visible on poster
- Practical information for attendees

Create a concise 2-3 paragraph summary that enriches understanding of this event.
Write in clear, informative prose suitable for event descriptions.

Return ONLY the synthesized text, no JSON, no explanations."""

            synthesized = openrouter.generate_text(
                synthesis_prompt,
                max_tokens=500,
                temperature=0.3
            )
            
            logger.info(f"✅ Synthesized {len(synthesized)} characters from website content")
            
            return synthesized.strip()
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Failed to scrape website {url}: {e}")
            return ""
        except Exception as e:
            logger.error(f"Website scraping/synthesis failed: {e}")
            return ""
    
    async def store_vision_result(
        self,
        poster_id: str,
        vision_result: VisionResult,
        db_pool: asyncpg.Pool
    ) -> None:
        """
        Store vision analysis result in database.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @param vision_result: Vision analysis result
        @type vision_result: VisionResult
        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        import hashlib
        
        # Generate text hash from poster text
        text_hash = hashlib.md5(vision_result.poster_text.encode()).hexdigest()
        
        async with db_pool.acquire() as conn:
            async with conn.transaction():
                # Store in vision_analysis table
                await conn.execute("""
                    INSERT INTO vision_analysis (
                        poster_id, vision_model, prompt_version,
                        vision_result, poster_text, text_hash,
                        extracted_entities, extracted_events, vision_context,
                        processing_time, website_content
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                    ON CONFLICT (poster_id) DO UPDATE SET
                        vision_result = EXCLUDED.vision_result,
                        poster_text = EXCLUDED.poster_text,
                        text_hash = EXCLUDED.text_hash,
                        extracted_entities = EXCLUDED.extracted_entities,
                        extracted_events = EXCLUDED.extracted_events,
                        vision_context = EXCLUDED.vision_context,
                        processing_time = EXCLUDED.processing_time,
                        website_content = EXCLUDED.website_content,
                        updated_at = NOW()
                """,
                    poster_id,
                    self.vision_model,
                    self.prompt_version,
                    json.dumps(vision_result.raw_json),
                    vision_result.poster_text,
                    text_hash,
                    json.dumps(vision_result.entities),
                    json.dumps(vision_result.events),
                    json.dumps(vision_result.vision_context),
                    vision_result.processing_time,
                    vision_result.website_content
                )
                
                # Update poster status
                await conn.execute("""
                    UPDATE posters 
                    SET vision_status = 'completed',
                        status = 'pending_enrichment',
                        vision_completed_at = NOW(),
                        poster_text = $2
                    WHERE poster_id = $1
                """, poster_id, vision_result.poster_text)
        
        logger.info(f"Stored vision analysis for poster_id={poster_id}")
        
        # Auto-trigger enrichment worker
        enrichment_url = os.getenv('ENRICHMENT_WORKER_URL', 
                                   'https://enrichment-worker-940133235587.europe-west1.run.app')
        
        if enrichment_url:
            try:
                import httpx
                logger.info(f"🚀 Auto-triggering enrichment for poster_id={poster_id}")
                
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.post(
                        f"{enrichment_url}/process",
                        json={"poster_id": poster_id}
                    )
                    
                    if response.status_code == 200:
                        logger.info(f"✅ Enrichment auto-triggered for {poster_id}")
                    else:
                        logger.warning(f"⚠️  Enrichment trigger returned {response.status_code}")
                        
            except Exception as e:
                logger.warning(f"⚠️  Failed to auto-trigger enrichment: {e}")
        else:
            logger.warning(f"⚠️  ENRICHMENT_WORKER_URL not set, enrichment not auto-triggered")

