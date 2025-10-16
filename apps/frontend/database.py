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

from apps.frontend.models import EventDetail, EventSummary, Poster, Event, Entity
from apps.frontend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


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
    
    def _parse_json(self, json_text: Optional[str]) -> Optional[Dict[str, Any]]:
        """
        Parse JSON string to dict.
        
        @type json_text: Optional[str]
        @param json_text: JSON string from JSONB field
        
        @rtype: Optional[Dict[str, Any]]
        @return: Parsed dict or None
        """
        if not json_text or json_text == '{}':
            return None
        
        try:
            parsed = json.loads(json_text)
            # Return None if empty dict/list
            if not parsed or (isinstance(parsed, dict) and not any(parsed.values())):
                return None
            return parsed
        except (json.JSONDecodeError, TypeError):
            logger.warning(f"Failed to parse JSON: {json_text}")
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
                        p.enriched_at,
                        e.title,
                        e.schedule,
                        e.location,
                        e.performers
                    FROM posters p
                    JOIN events e ON p.poster_id = e.poster_id
                    WHERE p.status = 'enriched'
                    ORDER BY p.poster_id, e.event_id
                )
                SELECT * FROM first_events
                ORDER BY enriched_at DESC
                LIMIT $1
            """, limit)
            
            events = []
            for row in rows:
                poster_url = self.get_signed_url(row['file_path'])
                
                events.append(EventSummary(
                    poster_id=str(row['poster_id']),
                    title=row['title'],
                    schedule=row['schedule'],
                    location=row['location'],
                    performers=row['performers'],
                    overall_theme=row['overall_theme'],
                    atmosphere=row['atmosphere'],
                    poster_url=poster_url
                ))
            
            return events
    
    async def get_event_detail(self, poster_id: str) -> Optional[EventDetail]:
        """
        Get complete event details for event page.
        
        @type poster_id: str
        @param poster_id: Poster UUID
        
        @rtype: Optional[EventDetail]
        @return: Complete event data or None if not found
        """
        async with self.pool.acquire() as conn:
            # Get poster + event
            # Note: CAST pricing to TEXT then parse in Python to handle JSONB properly
            event_row = await conn.fetchrow("""
                SELECT 
                    p.poster_id, p.file_path, p.status,
                    p.poster_text, p.overall_theme, p.visual_style,
                    p.target_audience, p.atmosphere, p.enriched_at,
                    e.event_id, e.title, e.description,
                    e.schedule, e.location, e.performers, 
                    e.pricing::text as pricing_text
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                WHERE p.poster_id = $1 AND p.status = 'enriched'
            """, poster_id)
            
            if not event_row:
                logger.warning(f"Event not found: {poster_id}")
                return None
            
            # Get all entities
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
                ORDER BY 
                    CASE entity_type
                        WHEN 'Venue' THEN 1
                        WHEN 'Musician' THEN 2
                        WHEN 'Band' THEN 3
                        WHEN 'DJ' THEN 4
                        WHEN 'Performer' THEN 5
                        ELSE 6
                    END,
                    name
            """, poster_id)
            
            # Build Poster object
            poster = Poster(
                poster_id=str(event_row['poster_id']),
                file_path=event_row['file_path'],
                status=event_row['status'],
                poster_text=event_row['poster_text'],
                overall_theme=event_row['overall_theme'],
                visual_style=event_row['visual_style'],
                atmosphere=event_row['atmosphere'],
                target_audience=event_row['target_audience'],
                enriched_at=event_row['enriched_at']
            )
            
            # Parse pricing from JSONB text
            pricing_value = None
            if event_row['pricing_text']:
                try:
                    pricing_value = json.loads(event_row['pricing_text'])
                except json.JSONDecodeError:
                    pricing_value = event_row['pricing_text']
            
            # Build Event object
            event = Event(
                event_id=str(event_row['event_id']),
                title=event_row['title'],
                description=event_row['description'],
                schedule=event_row['schedule'],
                location=event_row['location'],
                performers=event_row['performers'],
                pricing=pricing_value
            )
            
            # Build Entity objects - parse JSONB strings
            entities = []
            for row in entity_rows:
                # Parse JSONB fields from text
                social_media = self._parse_json(row['social_media_text'])
                google_places = self._parse_json(row['google_places_text'])
                spotify = self._parse_json(row['spotify_text'])
                google_kg = self._parse_json(row['google_kg_text'])
                
                entities.append(Entity(
                    entity_id=str(row['entity_id']),
                    name=row['name'],
                    entity_type=row['entity_type'],
                    confidence=row['confidence'],
                    is_musical=row['is_musical'],
                    description=row['description'],
                    social_media=social_media,
                    google_places=google_places,
                    spotify=spotify,
                    google_kg=google_kg,
                    enriched_at=row['enriched_at']
                ))
            
            # Separate performers and venue
            # Performers = any entity that's NOT a venue (flexible for all event types)
            venues = [e for e in entities if e.entity_type == 'Venue']
            performers = [e for e in entities if e.entity_type != 'Venue']
            
            # Generate signed URL
            poster_url = self.get_signed_url(event_row['file_path'])
            
            return EventDetail(
                poster=poster,
                event=event,
                performers=performers,
                venue=venues[0] if venues else None,
                poster_url=poster_url
            )


# Global database instance
db = Database()

