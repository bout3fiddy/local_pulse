"""
Enrichment Worker - Stage 3 with Pre-Computed Vision Data

Purpose:
    Enrichment logic that loads vision analysis from database
    instead of running vision analysis itself.
    
    Uses smart search query generation and LLM consolidation.
"""

import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import asyncpg

from apps.enrichment.enrichment.smart_search import SmartSearchQueryBuilder
from apps.enrichment.enrichment.consolidator import EnrichmentConsolidator

logger = logging.getLogger(__name__)


class EnrichmentWithVision:
    """
    Enrichment processor for Stage 3.
    
    Loads pre-computed vision data and runs smart enrichment.
    """
    
    def __init__(self, db_pool: asyncpg.Pool):
        """
        Initialize enrichment processor.
        
        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self.db_pool = db_pool
        self.query_builder = SmartSearchQueryBuilder()
        self.consolidator = EnrichmentConsolidator()
    
    async def load_vision_data(self, poster_id: str) -> Optional[Dict[str, Any]]:
        """
        Load vision analysis data from database.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @return: Vision analysis data
        @rtype: Optional[Dict[str, Any]]
        """
        query = """
            SELECT 
                vision_model,
                prompt_version,
                vision_result,
                poster_text,
                extracted_entities,
                extracted_events,
                vision_context,
                processing_time,
                website_content
            FROM vision_analysis
            WHERE poster_id = $1
        """
        
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)
        
        if not row:
            logger.warning(f"No vision data found for poster_id={poster_id}")
            return None
        
        # Parse JSONB fields
        vision_data = {
            'vision_model': row['vision_model'],
            'prompt_version': row['prompt_version'],
            'poster_text': row['poster_text'],
            'entities': json.loads(row['extracted_entities']) if row['extracted_entities'] else [],
            'events': json.loads(row['extracted_events']) if row['extracted_events'] else [],
            'vision_context': json.loads(row['vision_context']) if row['vision_context'] else {},
            'processing_time': row['processing_time'],
            'website_content': row['website_content'] or ''
        }
        
        logger.info(
            f"Loaded vision data for poster_id={poster_id}: "
            f"{len(vision_data['entities'])} entities, "
            f"{len(vision_data['events'])} events, "
            f"website_content: {len(vision_data['website_content'])} chars"
        )
        
        return vision_data
    
    async def enrich_poster(self, poster_id: str) -> Tuple[bool, Optional[Dict], Optional[str]]:
        """
        Enrich poster using pre-computed vision data.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @return: Tuple of (success, enrichment_data, error_message)
        @rtype: Tuple[bool, Optional[Dict], Optional[str]]
        """
        try:
            logger.info(f"📸 Enriching poster_id={poster_id}")
            
            # Load vision data from database
            vision_data = await self.load_vision_data(poster_id)
            
            if not vision_data:
                return False, None, "No vision data found - run Stage 2 first"
            
            logger.info(f"   Vision model: {vision_data['vision_model']}")
            logger.info(f"   Prompt version: {vision_data['prompt_version']}")
            
            # Extract data
            entities = vision_data['entities']
            poster_text = vision_data['poster_text']
            vision_context = vision_data['vision_context']
            events = vision_data['events']
            website_content = vision_data.get('website_content', '')
            
            # Parse website content for structured event data (dates, times, pricing)
            if website_content and len(website_content) > 100:
                logger.info(f"🌐 Parsing website content for structured event data...")
                from apps.enrichment.scrapers.website_event_parser import parse_website_for_event_data
                import os
                
                try:
                    parsed_event_data = await parse_website_for_event_data(
                        website_content=website_content,
                        poster_text=poster_text,
                        vision_context=vision_context,
                        api_key=os.getenv('OPENROUTER_API_KEY'),
                        model=os.getenv('OPENROUTER_MODEL', 'google/gemini-2.5-flash-lite')
                    )
                    
                    if parsed_event_data:
                        # Merge parsed data with vision-extracted events
                        if events:
                            # Augment first event with structured data from website
                            events[0].update(parsed_event_data)
                            logger.info(f"✅ Augmented event with parsed website data: {parsed_event_data.get('event_datetime', 'no datetime')}")
                            logger.info(f"   Event now has: title={events[0].get('title')}, event_datetime={events[0].get('event_datetime')}, schedule={events[0].get('schedule')}")
                        else:
                            # Create new event from website data
                            events = [parsed_event_data]
                            logger.info(f"✅ Created event from parsed website data: {parsed_event_data.get('title', 'Untitled')}")
                except Exception as e:
                    logger.error(f"⚠️  Website parsing failed: {e}", exc_info=True)
                    logger.warning("Continuing with vision-extracted event data")
            
            # Note: Event description enhancement happens after entity enrichment
            # to utilize all enriched entity data (see below)
            
            if not entities:
                logger.warning("No entities to enrich")
                return True, {
                    'entities': [],
                    'events': events,
                    'already_stored': False
                }, None
            
            logger.info(f"   Enriching {len(entities)} entities...")
            
            # Entity types that should not be enriched (festivals, organizers, etc.)
            SKIP_ENTITY_TYPES = [
                "Event Organizer",
                "Festival",
                "Festival Name",
                "Event Series",
                "Organizing Collective",
                "Event Organizer/Festival Name",
                "Festival/Event Series"
            ]
            
            # Enrich each entity
            enriched_entities = []
            total_api_calls = 0
            
            for entity in entities:
                entity_name = entity['name']
                entity_type = entity['entity_type']
                entity_confidence = entity.get('confidence', 0.9)
                entity_insights = entity.get('insights', '')
                
                logger.info(f"   Processing: {entity_name} ({entity_type})")
                
                # Skip festival/event organizer entities
                if entity_type in SKIP_ENTITY_TYPES:
                    logger.info(f"   ⏭️  Skipping: {entity_type} (not a performer)")
                    continue
                
                # USE VISION-GENERATED QUERY (Stage 1 already did the smart work!)
                # Vision sees full poster and generates context-aware queries per entity
                vision_search_query = entity.get('search_query', '').strip()
                
                # Fallback: Generate query if vision didn't provide one
                if not vision_search_query:
                    queries = self.query_builder.generate_contextual_query(
                        entity_name, entity_type, vision_context, poster_text,
                        entity_confidence, entity_insights
                    )
                    vision_search_query = queries.get('google_cse_query', entity_name.title())
                
                logger.info(f"     Search query: {vision_search_query}")
                
                # Step 2: Run enrichment providers with vision query
                raw_results = await self._run_enrichment_providers(
                    entity,
                    vision_search_query,  # Pass the actual query string
                    vision_context
                )
                
                api_calls = sum([
                    1 if raw_results.get('spotify') else 0,
                    1 if raw_results.get('google_cse') else 0,
                    1 if raw_results.get('google_places') else 0
                ])
                total_api_calls += api_calls
                
                # Step 3: Consolidate with LLM
                consolidated = self.consolidator.consolidate_enrichment(
                    entity_name,
                    entity_type,
                    entity_confidence,
                    entity_insights,
                    vision_context,
                    raw_results
                )
                
                # Store consolidated data (retain raw provider payload for re-evaluation)
                # FIX: Hybrid approach - merge consolidator's validated data with raw Google CSE (MAK-52)
                # This preserves social media links while keeping consolidator's domain filtering
                raw_social_media = raw_results.get('google_cse', {}).get('entity', {}).get('social_media', {})
                consolidated_social_media = consolidated.get('filtered_data', {}).get('social_media', {})
                
                # Merge: Use consolidator for validation, but preserve ALL raw social links
                merged_social_media = {}
                for platform in ['website', 'instagram', 'facebook', 'twitter', 'tiktok', 'youtube', 'linkedin', 'behance', 'pinterest', 'dribbble']:
                    # Prefer raw Google CSE data (has more complete extraction)
                    if raw_social_media.get(platform):
                        merged_social_media[platform] = raw_social_media[platform]
                    # Fall back to consolidator if raw is empty
                    elif consolidated_social_media.get(platform):
                        merged_social_media[platform] = consolidated_social_media[platform]
                
                # Merge news articles from BOTH sources (raw CSE + consolidator)
                articles = []
                
                # Get articles from raw Google CSE
                if raw_social_media.get('articles'):
                    articles.extend(raw_social_media['articles'])
                
                # Get news articles from consolidator (often has better metadata)
                consolidated_news = consolidated.get('filtered_data', {}).get('news_articles', [])
                if consolidated_news:
                    # Deduplicate by URL
                    existing_urls = {a.get('url') for a in articles if isinstance(a, dict)}
                    for article in consolidated_news:
                        if article.get('url') not in existing_urls:
                            articles.append(article)
                
                # Validate and filter articles - only keep those with valid URLs
                def is_valid_url(url: str) -> bool:
                    """
                    Check if a URL is valid (not placeholder text).
                    
                    @param url: URL string to validate
                    @return: True if URL is valid, False otherwise
                    """
                    if not url or not isinstance(url, str):
                        return False
                    # Check if URL starts with http/https and is not placeholder text
                    url_lower = url.lower().strip()
                    if not (url_lower.startswith('http://') or url_lower.startswith('https://')):
                        return False
                    # Reject obvious placeholder patterns like "Source 1", "Source 2"
                    if 'source' in url_lower and any(c.isdigit() for c in url_lower[:20]):
                        return False
                    return True
                
                # Filter articles to only valid ones
                valid_articles = [
                    article for article in articles 
                    if isinstance(article, dict) and is_valid_url(article.get('url'))
                ]
                
                if articles and len(articles) != len(valid_articles):
                    logger.warning(f"     ⚠️  Filtered out {len(articles) - len(valid_articles)} articles with invalid URLs")
                
                # Store filtered articles if any found
                if valid_articles:
                    merged_social_media['articles'] = valid_articles[:10]  # Keep top 10
                
                enriched_entity = {
                    'name': entity_name,
                    'entity_type': entity_type,
                    'confidence': entity_confidence,
                    'is_relevant': consolidated.get('is_relevant', False),
                    'rejection_reason': consolidated.get('rejection_reason'),
                    'consolidation_confidence': consolidated.get('confidence'),
                    'description': consolidated.get('consolidated_description', ''),
                    'search_query': raw_results.get('search_query_used', vision_search_query),
                    'social_media': merged_social_media,
                    'spotify': consolidated.get('filtered_data', {}).get('spotify', {}),
                    'google_places': consolidated.get('filtered_data', {}).get('google_places', {}),
                    'raw_enrichment': consolidated
                }
                
                enriched_entities.append(enriched_entity)
                
                if consolidated.get('is_relevant'):
                    logger.info(f"     ✅ Relevant (confidence={consolidated.get('confidence', 0):.2f})")
                else:
                    logger.info(f"     ❌ Rejected: {consolidated.get('rejection_reason', 'Unknown')}")
            
            processing_time = time.time()
            
            logger.info(f"✅ Enrichment complete: {total_api_calls} API calls")
            
            # Enhance event descriptions with all enriched context (MAK-32)
            logger.info(f"🎨 Enhancing event descriptions with enriched context...")
            
            from apps.enrichment.enrichment.description_enhancer import EventDescriptionEnhancer
            
            try:
                enhancer = EventDescriptionEnhancer()
                
                for event in events:
                    enhanced_desc = enhancer.enhance_description(
                        event=event,
                        enriched_entities=enriched_entities,
                        vision_context=vision_context,
                        poster_text=poster_text,
                        website_content=website_content
                    )
                    event['description'] = enhanced_desc
                    logger.info(f"   ✅ Enhanced '{event.get('title', 'Untitled')}': {len(enhanced_desc)} chars")
                
            except Exception as e:
                logger.error(f"⚠️  Description enhancement failed: {e}", exc_info=True)
                logger.warning("Continuing with original descriptions")
            
            enrichment_data = {
                'entities': enriched_entities,
                'events': events,
                'poster_text': poster_text,
                'vision_context': vision_context,
                'total_api_calls': total_api_calls,
                'already_stored': False
            }
            
            return True, enrichment_data, None
            
        except Exception as e:
            error_msg = f"Enrichment failed: {str(e)}"
            logger.error(f"❌ {error_msg}", exc_info=True)
            return False, None, error_msg
    
    async def _run_enrichment_providers(
        self,
        entity: Dict[str, Any],
        search_query: str,
        vision_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Run enrichment providers with search query.
        
        @param entity: Entity to enrich
        @type entity: Dict[str, Any]
        @param search_query: Search query to use (from vision or fallback)
        @type search_query: str
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @return: Raw enrichment results including the query used
        @rtype: Dict[str, Any]
        """
        results = {'search_query_used': search_query}
        
        entity_name = entity['name']
        entity_type = entity['entity_type']
        
        # Use EntityType enum to check if entity is musical
        from apps.shared.entity_types import EntityType
        normalized_type = EntityType.normalize(entity_type)
        
        # Spotify for musical entities (use simple name query)
        if normalized_type.is_musical:
            try:
                from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor
                spotify = SpotifyExtractor()
                artists = spotify.search_artists(entity_name, limit=5)
                if artists:
                    # Extract web URL instead of URI
                    artist = artists[0]
                    
                    # Construct Spotify web URL from artist ID
                    # Search API doesn't return external_urls, so we build it from the ID
                    artist_id = artist.get('id', '')
                    spotify_url = f"https://open.spotify.com/artist/{artist_id}" if artist_id else ''
                    
                    artist_data = {
                        'url': spotify_url,
                        'uri': artist.get('uri', ''),
                        'genres': artist.get('genres', []),
                        'followers': artist.get('followers', {}).get('total', 0),
                        'popularity': artist.get('popularity', 0),
                        'name': artist.get('name', entity_name)
                    }
                    results['spotify'] = artist_data
                    logger.info(f"   🎵 Spotify: Found {artist_data['name']} ({artist_data['followers']} followers, {spotify_url})")
            except Exception as e:
                logger.error(f"❌ Spotify search failed: {e}", exc_info=True)
                raise
        
        # Google CSE - Use vision-generated or fallback query
        if search_query:
            try:
                from apps.enrichment.extractors.google_custom_search_extractor import (
                    GoogleCustomSearchExtractor
                )
                cse = GoogleCustomSearchExtractor()
                
                # USE VISION-GENERATED SEARCH QUERY (Stage 1 is smarter!)
                # Vision sees full poster context and generates optimal queries per entity
                # Examples: "Kapitaal Utrecht", "Zuza Loch", "Vogelfrei Utrecht"
                vision_query = entity.get('search_query', '').strip()
                
                # Fallback: Use simple name if vision didn't provide query
                search_query = vision_query if vision_query else entity_name.title()
                
                logger.info(f"   🔍 Search query: {search_query} {'(vision)' if vision_query else '(fallback)'}")
                
                search_results = cse.search_with_ai_synthesis(
                    query=search_query,
                    entity_name=entity_name,
                    entity_type=entity_type,
                    num_results=10,
                    language="nl",
                    country="NL"
                )
                
                results['google_cse'] = search_results
            except Exception as e:
                logger.warning(f"Google CSE search failed: {e}")
        
        # Google Places for venues
        if normalized_type.is_venue:
            try:
                from apps.enrichment.extractors.google_places_extractor import (
                    GooglePlacesExtractor
                )
                places = GooglePlacesExtractor()
                # Use search_query or fallback to name + Netherlands
                places_query = search_query if search_query else f"{entity_name} Netherlands"
                places_results = places.search_places(places_query)
                if places_results:
                    results['google_places'] = places_results[0]
            except Exception as e:
                logger.warning(f"Google Places search failed: {e}")
        
        return results
    
    async def store_enrichment_results(
        self,
        poster_id: str,
        enrichment_data: Dict[str, Any]
    ) -> bool:
        """
        Store enrichment results in database.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @param enrichment_data: Enrichment results
        @type enrichment_data: Dict[str, Any]
        @return: Success status
        @rtype: bool
        """
        try:
            async with self.db_pool.acquire() as conn:
                async with conn.transaction():
                    # Store entities (persist even when consolidator marks them low confidence)
                    entities = enrichment_data.get('entities', [])
                    for entity in entities:
                        await conn.execute("""
                            INSERT INTO entities (
                                poster_id, name, entity_type, confidence,
                                description, search_query,
                                social_media, spotify, google_places,
                                enrichment_queries,
                                consolidation_flags,
                                enriched_at, enrichment_version
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, NOW(), $12)
                            ON CONFLICT (name, entity_type) DO UPDATE SET
                                description = EXCLUDED.description,
                                search_query = EXCLUDED.search_query,
                                social_media = EXCLUDED.social_media,
                                spotify = EXCLUDED.spotify,
                                google_places = EXCLUDED.google_places,
                                enrichment_queries = EXCLUDED.enrichment_queries,
                                consolidation_flags = EXCLUDED.consolidation_flags,
                                enriched_at = EXCLUDED.enriched_at,
                                enrichment_version = EXCLUDED.enrichment_version,
                                updated_at = NOW()
                        """,
                            poster_id,
                            entity['name'],
                            entity['entity_type'],
                            entity['confidence'],
                            entity.get('description', ''),
                            entity.get('search_query', ''),
                            json.dumps(entity.get('social_media', {})),
                            json.dumps(entity.get('spotify', {})),
                            json.dumps(entity.get('google_places', {})),
                            json.dumps(entity.get('enrichment_queries', {})),
                            json.dumps({
                                'is_relevant': entity.get('is_relevant', False),
                                'rejection_reason': entity.get('rejection_reason'),
                                'consolidation_confidence': entity.get('consolidation_confidence'),
                                'raw_enrichment': entity.get('raw_enrichment')
                            }),
                            'v3_strategy_based'
                        )
                    
                    # Delete existing events for this poster (critical for re-enrichment)
                    await conn.execute('DELETE FROM events WHERE poster_id = $1', poster_id)
                    logger.info(f"🗑️  Deleted existing events for re-enrichment")
                    
                    # Store events
                    events = enrichment_data.get('events', [])
                    logger.info(f"📝 Storing {len(events)} events...")
                    for i, event in enumerate(events):
                        logger.info(f"   Event {i+1}: title={event.get('title')}, event_datetime={event.get('event_datetime')}, schedule={event.get('schedule')}")
                        # Parse event_datetime if provided as string (from website parser)
                        event_datetime = event.get('event_datetime')
                        if event_datetime and isinstance(event_datetime, str):
                            from dateutil import parser as dateutil_parser
                            try:
                                event_datetime = dateutil_parser.isoparse(event_datetime)
                            except (ValueError, TypeError):
                                logger.warning(f"Failed to parse event_datetime: {event_datetime}")
                                event_datetime = None
                        
                        # Parse event_datetimes array if provided
                        event_datetimes = event.get('event_datetimes', [])
                        parsed_datetimes = []
                        if event_datetimes:
                            from dateutil import parser as dateutil_parser
                            for dt_str in event_datetimes:
                                try:
                                    if isinstance(dt_str, str):
                                        parsed_datetimes.append(dateutil_parser.isoparse(dt_str))
                                    else:
                                        parsed_datetimes.append(dt_str)
                                except (ValueError, TypeError):
                                    continue
                        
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
                            event.get('schedule', []),
                            event_datetime,
                            parsed_datetimes if parsed_datetimes else None,
                            event.get('location', ''),
                            event.get('performers', []),
                            json.dumps(event.get('pricing', {}))
                        )
                    
                    # Update poster status
                    await conn.execute("""
                        UPDATE posters
                        SET status = 'enriched',
                            enriched_at = NOW(),
                            poster_text = $2,
                            overall_theme = $3
                        WHERE poster_id = $1
                    """,
                        poster_id,
                        enrichment_data.get('poster_text', ''),
                        enrichment_data.get('vision_context', {}).get('overall_theme', '')
                    )
            
            logger.info(f"💾 Stored enrichment results for poster_id={poster_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to store enrichment results: {e}", exc_info=True)
            return False

