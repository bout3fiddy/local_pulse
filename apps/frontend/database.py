"""
Database access layer.

@summary: PostgreSQL queries for fetching event data from Cloud SQL.
"""

import asyncpg
from typing import List, Optional, Dict, Any
import logging
import json
from datetime import timedelta
from google.cloud import storage

from apps.frontend.models import EventDetail, EventSummary, Poster, Event, Entity, VisionContext
from apps.frontend.config import get_settings
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)
settings = get_settings()

# Confidence threshold for entity filtering (filter out low-confidence entities)
CONFIDENCE_THRESHOLD = 0.80


class Database:
    """
    Database connection and query methods.
    
    @type pool: Optional[asyncpg.Pool]
    @ivar pool: Connection pool to PostgreSQL
    
    @type gcs_client: storage.Client
    @ivar gcs_client: Google Cloud Storage client for signed URLs
    """
    
    def __init__(self):
        """Initialize database connection."""
        self.pool: Optional[asyncpg.Pool] = None
        self.gcs_client: Optional[storage.Client] = None
    
    async def connect(self):
        """
        Create connection pool to PostgreSQL.
        
        @raise Exception: If connection fails
        """
        try:
            self.pool = await asyncpg.create_pool(
                settings.database_url,
                min_size=2,
                max_size=10,
                command_timeout=60
            )
            logger.info(f"✅ Connected to PostgreSQL database")
            
            # Initialize GCS client
            self.gcs_client = storage.Client()
            logger.info(f"✅ Initialized GCS client for bucket: {settings.gcs_bucket}")
            
        except Exception as e:
            logger.error(f"❌ Failed to connect to database: {e}")
            raise
    
    async def disconnect(self):
        """Close connection pool."""
        if self.pool:
            await self.pool.close()
            logger.info("Database connection pool closed")
    
    def _parse_json(self, json_text: Optional[Any]) -> Optional[Dict[str, Any]]:
        """
        Parse JSON string to dict.
        
        @type json_text: Optional[Any]
        @param json_text: JSON string from JSONB field (can be str, dict, or None)
        
        @rtype: Optional[Dict[str, Any]]
        @return: Parsed dict or None
        """
        if not json_text:
            return None
        
        # Already a dict (asyncpg sometimes returns dicts directly)
        if isinstance(json_text, dict):
            if not any(json_text.values()):
                return None
            return json_text
        
        # String that needs parsing
        if isinstance(json_text, str):
            if json_text == '{}' or json_text == 'null':
                return None
            try:
                parsed = json.loads(json_text)
                # Return None if empty dict/list
                if not parsed or (isinstance(parsed, dict) and not any(parsed.values())):
                    return None
                return parsed
            except (json.JSONDecodeError, TypeError) as e:
                logger.warning(f"Failed to parse JSON: {json_text[:100]}... Error: {e}")
                return None
        
        return None
    
    def get_signed_url(self, gcs_path: str) -> str:
        """
        Generate public URL for poster image.
        
        Note: Bucket is publicly readable, so we use direct public URLs
        instead of signed URLs (simpler and faster for public websites).
        
        @type gcs_path: str
        @param gcs_path: GCS path (gs://bucket/path/to/file.jpg)
        
        @rtype: str
        @return: Public URL to the image
        """
        try:
            # Remove gs:// prefix and bucket name to get the blob path
            blob_path = gcs_path.replace(f"gs://{settings.gcs_bucket}/", "")
            
            # Public URL format: https://storage.googleapis.com/bucket/path
            public_url = f"https://storage.googleapis.com/{settings.gcs_bucket}/{blob_path}"
            
            return public_url
            
        except Exception as e:
            logger.error(f"Failed to generate public URL for {gcs_path}: {e}")
            return ""
    
    async def get_all_events(self, limit: int = 50) -> List[EventSummary]:
        """
        Get all enriched events for landing page.
        
        Shows only the first event per poster to avoid duplicate poster images.
        Includes vision_context for rich tagging.
        
        @type limit: int
        @param limit: Maximum number of events to return
        
        @rtype: List[EventSummary]
        @return: List of event summaries
        """
        async with self.pool.acquire() as conn:
            # Use subquery to get only the first event per poster, then order by date
            rows = await conn.fetch("""
                WITH first_events AS (
                    SELECT DISTINCT ON (p.poster_id)
                        p.poster_id,
                        p.file_path,
                        p.overall_theme,
                        p.atmosphere,
                        p.atmosphere_tags,
                        p.enriched_at,
                        e.title,
                        e.schedule,
                        e.event_datetime,
                        e.location,
                        e.performers,
                        v.vision_context
                    FROM posters p
                    JOIN events e ON p.poster_id = e.poster_id
                    LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                    WHERE p.status = 'enriched'
                    ORDER BY p.poster_id, e.event_id
                )
                SELECT * FROM first_events
                ORDER BY 
                    CASE WHEN event_datetime IS NOT NULL 
                         THEN event_datetime 
                         ELSE enriched_at 
                    END DESC
                LIMIT $1
            """, limit)
            
            events = []
            for row in rows:
                poster_url = self.get_signed_url(row['file_path'])
                
                # Parse vision_context (asyncpg returns JSONB as dict)
                vision_context = None
                vc_raw = row.get('vision_context')
                if vc_raw:
                    vc_data = self._parse_json(vc_raw)
                    if vc_data and isinstance(vc_data, dict):
                        try:
                            vision_context = VisionContext(**vc_data)
                        except Exception as e:
                            logger.warning(f"Failed to parse vision_context in summary: {e}")
                
                events.append(EventSummary(
                    poster_id=str(row['poster_id']),
                    title=row['title'],
                    schedule=row['schedule'],
                    event_datetime=row['event_datetime'],
                    location=row['location'],
                    performers=row['performers'],
                    overall_theme=row['overall_theme'],
                    atmosphere=row['atmosphere'],
                    atmosphere_tags=row['atmosphere_tags'],
                    poster_url=poster_url,
                    vision_context=vision_context
                ))
            
            return events
    
    async def get_event_detail(self, poster_id: str) -> Optional[EventDetail]:
        """
        Get complete event details for event page.
        
        Filters entities by confidence >= 0.80 to show only high-quality data.
        Includes vision_context for rich tagging and categorization.
        
        @type poster_id: str
        @param poster_id: Poster UUID
        
        @rtype: Optional[EventDetail]
        @return: Complete event data or None if not found
        """
        async with self.pool.acquire() as conn:
            # Get poster + event + vision context
            # Note: CAST pricing to TEXT then parse in Python to handle JSONB properly
            event_row = await conn.fetchrow("""
                SELECT 
                    p.poster_id, p.file_path, p.status,
                    p.poster_text, p.overall_theme, p.visual_style,
                    p.target_audience, p.atmosphere, 
                    p.atmosphere_tags, p.audience_tags,
                    p.website_url, p.website_source,
                    p.enriched_at,
                    e.event_id, e.title, e.description,
                    e.schedule, e.event_datetime, e.event_datetimes,
                    e.location, e.performers, 
                    e.pricing,
                    v.vision_context
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.poster_id = $1 AND p.status = 'enriched'
            """, poster_id)
            
            if not event_row:
                logger.warning(f"Event not found: {poster_id}")
                return None
            
            # Get all entities (filter by confidence)
            # Cast JSONB to TEXT to handle asyncpg returning them as strings
            entity_rows = await conn.fetch("""
                SELECT 
                    entity_id, name, entity_type, confidence,
                    is_musical, description, search_query,
                    social_media::text as social_media_text,
                    google_places::text as google_places_text,
                    spotify::text as spotify_text,
                    google_kg::text as google_kg_text,
                    enriched_at
                FROM entities
                WHERE poster_id = $1
                AND (confidence IS NULL OR confidence >= $2)
                ORDER BY 
                    CASE entity_type
                        WHEN 'Venue' THEN 1
                        WHEN 'Musician' THEN 2
                        WHEN 'Band' THEN 3
                        WHEN 'DJ' THEN 4
                        WHEN 'Performer' THEN 5
                        ELSE 6
                    END,
                    confidence DESC NULLS LAST,
                    name
            """, poster_id, CONFIDENCE_THRESHOLD)
            
            # Build Poster object with new fields (safe access for nullable columns)
            poster = Poster(
                poster_id=str(event_row['poster_id']),
                file_path=event_row['file_path'],
                status=event_row['status'],
                poster_text=event_row.get('poster_text'),
                overall_theme=event_row.get('overall_theme'),
                visual_style=event_row.get('visual_style'),
                atmosphere=event_row.get('atmosphere'),
                atmosphere_tags=event_row.get('atmosphere_tags'),
                target_audience=event_row.get('target_audience'),
                audience_tags=event_row.get('audience_tags'),
                website_url=event_row.get('website_url'),
                website_source=event_row.get('website_source'),
                enriched_at=event_row.get('enriched_at')
            )
            
            # Parse pricing (asyncpg returns JSONB as dict or str)
            pricing_value = self._parse_json(event_row.get('pricing'))
            
            # Parse vision_context (safe handling for partial/missing data)
            vision_context = None
            vc_raw = event_row.get('vision_context')
            if vc_raw:
                vc_data = self._parse_json(vc_raw)
                if vc_data and isinstance(vc_data, dict):
                    try:
                        # Only pass fields that VisionContext expects
                        vision_context = VisionContext(
                            event_type=vc_data.get('event_type'),
                            overall_theme=vc_data.get('overall_theme'),
                            visual_style=vc_data.get('visual_style'),
                            atmosphere_tags=vc_data.get('atmosphere_tags'),
                            audience_tags=vc_data.get('audience_tags'),
                            genre_hints=vc_data.get('genre_hints'),
                            movement_tags=vc_data.get('movement_tags'),
                            art_style_tags=vc_data.get('art_style_tags'),
                            notable_clues=vc_data.get('notable_clues')
                        )
                    except Exception as e:
                        logger.warning(f"Failed to parse vision_context: {e}, data: {vc_data}")
            
            # Build Event object with new datetime fields (safe access)
            event = Event(
                event_id=str(event_row['event_id']),
                title=event_row['title'],
                description=event_row.get('description'),
                schedule=event_row.get('schedule'),
                event_datetime=event_row.get('event_datetime'),
                event_datetimes=event_row.get('event_datetimes'),
                location=event_row.get('location'),
                performers=event_row.get('performers'),
                pricing=pricing_value
            )
            
            # Build Entity objects - parse JSONB strings (safe parsing)
            entities = []
            for row in entity_rows:
                # Parse JSONB fields from text (handles both str and dict)
                social_media = self._parse_json(row.get('social_media_text'))
                google_places = self._parse_json(row.get('google_places_text'))
                spotify = self._parse_json(row.get('spotify_text'))
                google_kg = self._parse_json(row.get('google_kg_text'))
                
                # Ensure JSONB fields are dicts or None (not strings)
                entities.append(Entity(
                    entity_id=str(row['entity_id']),
                    name=row['name'],
                    entity_type=row['entity_type'],
                    confidence=row.get('confidence'),
                    is_musical=row.get('is_musical', False),
                    description=row.get('description'),
                    social_media=social_media if isinstance(social_media, dict) else None,
                    google_places=google_places if isinstance(google_places, dict) else None,
                    spotify=spotify if isinstance(spotify, dict) else None,
                    google_kg=google_kg if isinstance(google_kg, dict) else None,
                    enriched_at=row.get('enriched_at')
                ))
            
            # Separate performers and venue using enum normalization
            # Performers = any entity that's NOT a venue (flexible for all event types)
            venues = [e for e in entities if EntityType.normalize(e.entity_type).is_venue]
            performers = [e for e in entities if not EntityType.normalize(e.entity_type).is_venue]
            
            logger.info(f"📊 Event detail loaded: {len(entities)} entities total, {len(performers)} performers, {len(venues)} venues")
            logger.info(f"   Confidence threshold: >= {CONFIDENCE_THRESHOLD}")
            
            # Generate signed URL
            poster_url = self.get_signed_url(event_row['file_path'])
            
            return EventDetail(
                poster=poster,
                event=event,
                performers=performers,
                venue=venues[0] if venues else None,
                poster_url=poster_url,
                vision_context=vision_context
            )


# Global database instance
db = Database()

