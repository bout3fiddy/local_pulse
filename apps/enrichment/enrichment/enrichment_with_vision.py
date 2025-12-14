"""
Enrichment Worker - Stage 3 with Pre-Computed Vision Data

Purpose:
    Enrichment logic that loads vision analysis from database
    instead of running vision analysis itself.
    
    Uses smart search query generation and LLM consolidation.
"""

import json
import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import asyncpg

from apps.enrichment.enrichment.smart_search import SmartSearchQueryBuilder
from apps.enrichment.enrichment.consolidator import EnrichmentConsolidator
from apps.enrichment.utils.pricing_utils import normalize_pricing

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
                context_document
            FROM vision_analysis
            WHERE poster_id = $1
        """
        
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)
        
        if not row:
            logger.warning(f"No vision data found for poster_id={poster_id}")
            return None
        
        # Parse JSONB fields
        vision_result = json.loads(row['vision_result']) if row['vision_result'] else {}
        
        # Extract QR URL from vision_result if available
        qr_url = None
        if vision_result.get('website') and isinstance(vision_result['website'], dict):
            qr_url = vision_result['website'].get('url')
            if qr_url and vision_result['website'].get('source') == 'qr_code':
                logger.info(f"   📱 Found QR code URL: {qr_url}")
        
        vision_data = {
            'vision_model': row['vision_model'],
            'prompt_version': row['prompt_version'],
            'poster_text': row['poster_text'],
            'entities': json.loads(row['extracted_entities']) if row['extracted_entities'] else [],
            'events': json.loads(row['extracted_events']) if row['extracted_events'] else [],
            'vision_context': json.loads(row['vision_context']) if row['vision_context'] else {},
            'processing_time': row['processing_time'],
            'context_document': row['context_document'] or '',
            'qr_url': qr_url
        }
        
        logger.info(
            f"Loaded vision data for poster_id={poster_id}: "
            f"{len(vision_data['entities'])} entities, "
            f"{len(vision_data['events'])} events, "
            f"context_document: {len(vision_data['context_document'])} chars"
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
            context_document = vision_data.get('context_document', '')
            qr_url = vision_data.get('qr_url')
            
            # Get user-provided URLs early (needed for event URL identification)
            async with self.db_pool.acquire() as conn:
                poster_row = await conn.fetchrow("""
                    SELECT user_provided_urls
                    FROM posters
                    WHERE poster_id = $1
                """, poster_id)
                
                user_provided_urls = poster_row.get('user_provided_urls') if poster_row else None
            
            # Parse website content OR poster text for structured event data (dates, times, pricing)
            # Try website first, fallback to poster text if website content is insufficient
            logger.info(f"🔍 Checking if parsing should run:")
            logger.info(f"   context_document length: {len(context_document) if context_document else 0}")
            logger.info(f"   poster_text length: {len(poster_text) if poster_text else 0}")
            logger.info(f"   poster_text preview: {poster_text[:100] if poster_text else 'None'}")
            
            should_parse = (context_document and len(context_document) > 100) or (poster_text and len(poster_text.strip()) > 10)
            
            logger.info(f"   should_parse: {should_parse}")
            
            # Track event_page_url from parsing
            event_page_url = None
            
            if should_parse:
                logger.info(f"🌐 Parsing {'context document' if context_document and len(context_document) > 100 else 'poster text'} for structured event data...")
                from apps.enrichment.scrapers.website_event_parser import parse_website_for_event_data
                import os
                
                try:
                    parsed_event_data = await parse_website_for_event_data(
                        context_document=context_document if context_document and len(context_document) > 100 else '',
                        poster_text=poster_text,
                        vision_context=vision_context,
                        api_key=os.getenv('OPENROUTER_API_KEY'),
                        model=os.getenv('OPENROUTER_MODEL', 'google/gemini-2.5-flash-lite'),
                        use_poster_text_fallback=True,
                        user_provided_urls=user_provided_urls
                    )
                    
                    if parsed_event_data:
                        # Merge parsed data with vision-extracted events
                        if events:
                            # Augment first event with structured data from website/poster
                            # CRITICAL: Use update() to merge, but ensure parsed fields override vision fields
                            # This ensures date/time from parsing takes precedence
                            event_datetime = parsed_event_data.get('event_datetime')
                            schedule = parsed_event_data.get('schedule', [])
                            time_info = parsed_event_data.get('time_info', [])
                            pricing = parsed_event_data.get('pricing', {})
                            
                            if event_datetime:
                                events[0]['event_datetime'] = event_datetime
                                events[0]['datetime'] = event_datetime  # Also set 'datetime' for vision prompt compatibility
                                logger.info(f"   ✅ Set event_datetime from parsing: {event_datetime}")
                            
                            if schedule:
                                events[0]['schedule'] = schedule
                                logger.info(f"   ✅ Set schedule from parsing: {schedule}")
                            
                            if time_info:
                                events[0]['time_info'] = time_info
                                logger.info(f"   ✅ Set time_info from parsing: {time_info}")
                            
                            if pricing:
                                normalized_pricing = normalize_pricing(pricing)
                                events[0]['pricing'] = normalized_pricing
                                logger.info(f"   ✅ Set pricing from parsing: {normalized_pricing}")
                            
                            # Extract event_page_url if identified during parsing
                            if parsed_event_data.get('event_page_url'):
                                event_page_url = parsed_event_data.get('event_page_url')
                                logger.info(f"   ✅ Identified event page URL during parsing: {event_page_url}")
                            
                            # Merge other fields (but don't override the ones we just set)
                            for key, value in parsed_event_data.items():
                                if key not in ['event_datetime', 'datetime', 'schedule', 'time_info', 'pricing', 'event_page_url']:
                                    events[0][key] = value
                            
                            logger.info(f"✅ Augmented event with parsed {'context document' if context_document and len(context_document) > 100 else 'poster'} data: {parsed_event_data.get('event_datetime', 'no datetime')}")
                            logger.info(f"   Event now has: title={events[0].get('title')}, event_datetime={events[0].get('event_datetime')}, schedule={events[0].get('schedule')}, time_info={events[0].get('time_info')}")
                        else:
                            # Create new event from website/poster data
                            events = [parsed_event_data]
                            # Extract event_page_url if identified during parsing
                            if parsed_event_data.get('event_page_url'):
                                event_page_url = parsed_event_data.get('event_page_url')
                                logger.info(f"   ✅ Identified event page URL during parsing: {event_page_url}")
                            logger.info(f"✅ Created event from parsed {'context document' if context_document and len(context_document) > 100 else 'poster'} data: {parsed_event_data.get('title', 'Untitled')}")
                    else:
                        logger.warning("⚠️  Parsing returned no data, continuing with vision-extracted event data")
                        if events:
                            logger.warning(f"   Vision-extracted event has: event_datetime={events[0].get('event_datetime')}, schedule={events[0].get('schedule')}")
                except Exception as e:
                    logger.error(f"⚠️  {'Context document/poster' if context_document and len(context_document) > 100 else 'Poster'} parsing failed: {e}", exc_info=True)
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
            
            # Phase 1: Run enrichment providers for all entities (no LLM consolidation yet)
            entities_with_raw_data = []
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
                
                # Run enrichment providers with vision query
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
                
                # Store entity with raw enrichment data for batch processing
                entities_with_raw_data.append({
                    'name': entity_name,
                    'entity_type': entity_type,
                    'confidence': entity_confidence,
                    'insights': entity_insights,
                    'raw_enrichment_results': raw_results,
                    'search_query': raw_results.get('search_query_used', vision_search_query)
                })
            
            # Phase 2: Batch consolidate and screen all entities in a single LLM call
            logger.info(f"🔄 Batch consolidating {len(entities_with_raw_data)} entities...")
            consolidated_entities = self.consolidator.consolidate_and_screen_batch(
                entities=entities_with_raw_data,
                vision_context=vision_context,
                events=events,
                poster_text=poster_text,
                context_document=context_document
            )
            
            # Phase 3: Build enriched entities from consolidated results
            enriched_entities = []
            for consolidated in consolidated_entities:
                entity_name = consolidated.get('name', '')
                raw_results = consolidated.get('raw_enrichment_results', {})
                
                # Merge social media links (preserve raw Google CSE data)
                raw_social_media = raw_results.get('google_cse', {}).get('entity', {}).get('social_media', {}) or {}
                consolidated_social_media = consolidated.get('filtered_data', {}).get('social_media', {}) or {}
                
                # Merge: Use consolidator for validation, but preserve ALL raw social links
                merged_social_media = {}
                for platform in ['website', 'instagram', 'facebook', 'twitter', 'tiktok', 'youtube', 'linkedin', 'behance', 'pinterest', 'dribbble']:
                    # Prefer raw Google CSE data (has more complete extraction)
                    if raw_social_media.get(platform):
                        merged_social_media[platform] = raw_social_media[platform]
                    # Fall back to consolidator if raw is empty
                    elif consolidated_social_media and consolidated_social_media.get(platform):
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
                    'entity_type': consolidated.get('entity_type', ''),
                    'confidence': consolidated.get('confidence', 0.9),
                    'is_relevant': consolidated.get('is_relevant', False),
                    'rejection_reason': consolidated.get('rejection_reason'),
                    'consolidation_confidence': consolidated.get('confidence'),
                    'description': consolidated.get('consolidated_description', ''),
                    'search_query': consolidated.get('search_query', ''),
                    'social_media': merged_social_media,
                    'spotify': consolidated.get('filtered_data', {}).get('spotify', {}),
                    'google_places': consolidated.get('filtered_data', {}).get('google_places', {}),
                    'raw_enrichment': consolidated
                }
                
                enriched_entities.append(enriched_entity)
                
                if consolidated.get('is_relevant'):
                    logger.info(f"     ✅ {entity_name}: Relevant (confidence={consolidated.get('confidence', 0):.2f})")
                else:
                    logger.info(f"     ❌ {entity_name}: Rejected - {consolidated.get('rejection_reason', 'Unknown')}")
            
            # STEP: Extract venue entity from event.location if no venue entities exist
            logger.info(f"🏢 Checking for venue entities in extracted entities...")
            from apps.shared.entity_types import EntityType
            
            has_venue_entity = False
            for entity in enriched_entities:
                normalized_type = EntityType.normalize(entity.get('entity_type', ''))
                if normalized_type.is_venue:
                    has_venue_entity = True
                    logger.info(f"   ✅ Found venue entity: {entity.get('name')}")
                    break
            
            # If no venue entity exists, try to extract from event.location
            if not has_venue_entity and events:
                logger.info(f"   ⚠️  No venue entity found in enriched entities")
                for event in events:
                    event_location = event.get('location', '')
                    if event_location and len(event_location.strip()) > 3:
                        logger.info(f"🏢 Attempting to extract venue from event.location: '{event_location}'")
                        venue_entity = await self._extract_venue_from_location(
                            event_location=event_location,
                            vision_context=vision_context,
                            poster_text=poster_text,
                            context_document=context_document
                        )
                        if venue_entity:
                            enriched_entities.append(venue_entity)
                            logger.info(f"   ✅ Created venue entity: {venue_entity['name']}")
                            break  # Only extract venue from first event
                    else:
                        logger.warning(f"   ⚠️  Event location is empty or too short: '{event_location}'")
                        # Fallback: Try to extract venue name from poster text
                        if poster_text:
                            logger.info(f"   🔍 Attempting venue extraction from poster text...")
                            logger.info(f"   Poster text: {poster_text[:200]}")
                            # Extract venue name from poster text (e.g., "TIVOLI VREDENBURG")
                            import re
                            # Try multiple patterns
                            venue_patterns = [
                                r'TIVOLI\s+VREDENBURG',
                                r'Tivoli\s+Vredenburg',
                                r'tivoli\s+vredenburg',
                            ]
                            venue_name = None
                            for pattern in venue_patterns:
                                venue_match = re.search(pattern, poster_text, re.IGNORECASE)
                                if venue_match:
                                    venue_name = venue_match.group(0).strip()
                                    logger.info(f"   Found venue name in poster text: '{venue_name}'")
                                    break
                            
                            if venue_name:
                                venue_entity = await self._extract_venue_from_location(
                                    event_location=venue_name,
                                    vision_context=vision_context,
                                    poster_text=poster_text,
                                    context_document=context_document
                                )
                                if venue_entity:
                                    enriched_entities.append(venue_entity)
                                    logger.info(f"   ✅ Created venue entity from poster text: {venue_entity['name']}")
                                    break
                            else:
                                logger.warning(f"   ⚠️  Could not find venue name in poster text")
            elif has_venue_entity:
                logger.info(f"   ✅ Venue entity already exists, skipping extraction from location")
            
            processing_time = time.time()
            
            logger.info(f"✅ Enrichment complete: {total_api_calls} API calls, {len(enriched_entities)} entities consolidated")
            
            # Note: Entity screening is now done in batch consolidation above
            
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
                        context_document=context_document
                    )
                    event['description'] = enhanced_desc
                    logger.info(f"   ✅ Enhanced '{event.get('title', 'Untitled')}': {len(enhanced_desc)} chars")
                
            except Exception as e:
                logger.error(f"⚠️  Description enhancement failed: {e}", exc_info=True)
                logger.warning("Continuing with original descriptions")
            
            # STEP: Extract website URL with priority: QR > Event-specific URL > Venue homepage > Performer website
            website_url = None
            website_source = None
            event_page_content = ""  # Track event-specific page content for context doc
            
            # Priority 1: QR code URL (always wins if available)
            if qr_url:
                website_url = qr_url
                website_source = 'qr_code'
                logger.info(f"🌐 Using QR code URL: {website_url}")
            else:
                # Priority 2: Search for event-specific venue page
                event_specific_url = await self._find_event_specific_venue_url(
                    enriched_entities=enriched_entities,
                    events=events,
                    vision_context=vision_context
                )
                if event_specific_url:
                    website_url = event_specific_url['url']
                    website_source = event_specific_url['source']
                    logger.info(f"🌐 Found event-specific venue URL: {website_url}")
                    
                    # CRITICAL: Scrape the event-specific page for pricing/time data
                    # This fills gaps when user only provided venue homepage
                    try:
                        from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_website
                        from apps.enrichment.scrapers.website_event_parser import parse_website_for_event_data
                        
                        logger.info(f"🔍 Scraping event-specific page for pricing/time data...")
                        
                        scraped_event_page = await scrape_and_synthesize_website(
                            url=website_url,
                            poster_text=poster_text,
                            vision_context=vision_context,
                            api_key=os.getenv('OPENROUTER_API_KEY'),
                            model=os.getenv('OPENROUTER_MODEL', 'google/gemini-2.5-flash-lite')
                        )
                        
                        if scraped_event_page and len(scraped_event_page) > 50:
                            event_page_content = scraped_event_page  # Save for context doc
                            logger.info(f"   📄 Scraped {len(scraped_event_page)} chars from event page")
                            
                            # Parse the event page for structured data
                            parsed_event_data = await parse_website_for_event_data(
                                context_document=scraped_event_page,
                                poster_text=poster_text,
                                vision_context=vision_context,
                                api_key=os.getenv('OPENROUTER_API_KEY'),
                                model=os.getenv('OPENROUTER_MODEL', 'google/gemini-2.5-flash-lite'),
                                use_poster_text_fallback=False
                            )
                            
                            if parsed_event_data and events:
                                # Update event with extracted pricing/time data
                                # Only update fields that were missing or had placeholder values
                                event = events[0]
                                
                                # Update pricing if it was missing/placeholder
                                new_pricing = parsed_event_data.get('pricing', {})
                                old_pricing = event.get('pricing', {})
                                if new_pricing and isinstance(new_pricing, dict):
                                    # Check if we have actual price data (not just placeholder)
                                    has_new_price = (
                                        new_pricing.get('free') or 
                                        new_pricing.get('min') is not None or 
                                        new_pricing.get('max') is not None or 
                                        new_pricing.get('amount') is not None
                                    )
                                    old_has_placeholder = (
                                        not old_pricing or
                                        (old_pricing.get('details') and 'not visible' in old_pricing.get('details', '').lower())
                                    )
                                    if has_new_price or (old_has_placeholder and new_pricing.get('details')):
                                        event['pricing'] = normalize_pricing(new_pricing)
                                        logger.info(f"   ✅ Updated pricing from event page: {normalize_pricing(new_pricing)}")
                                
                                # Update time_info if missing
                                new_time_info = parsed_event_data.get('time_info', [])
                                if new_time_info and not event.get('time_info'):
                                    event['time_info'] = new_time_info
                                    logger.info(f"   ✅ Updated time_info from event page: {new_time_info}")
                                
                                # Update schedule if it was missing  
                                new_schedule = parsed_event_data.get('schedule', [])
                                if new_schedule and not event.get('schedule'):
                                    event['schedule'] = new_schedule
                                    logger.info(f"   ✅ Updated schedule from event page: {new_schedule}")
                        else:
                            logger.info(f"   ⚠️  Event page scrape returned insufficient content")
                    except Exception as e:
                        logger.warning(f"   ⚠️  Failed to scrape event-specific page: {e}")
                else:
                    # Priority 3: Venue homepage or performer website
                    website_url, website_source = self._extract_website_from_entities(enriched_entities)
                    if website_url:
                        logger.info(f"🌐 Found website URL from entities: {website_url} ({website_source})")
            
            # Update Context Document with enrichment results
            logger.info("📋 Updating Context Document with enrichment results...")
            from apps.enrichment.context.context_document import ContextDocumentBuilder
            
            context_builder = ContextDocumentBuilder()
            updated_context_doc = context_builder.build(
                poster_text=poster_text,
                vision_context=vision_context,
                events=events,
                entities=entities,  # Raw entities from vision
                scraped_content=context_document,
                enriched_entities=enriched_entities,  # Enriched entities
                website_url=website_url,  # Event-specific or venue URL
                event_page_content=event_page_content  # Content from event-specific page
            )
            logger.info(f"   ✅ Context Document updated: {len(updated_context_doc)} characters")
            
            # Note: event_page_url is now extracted during website parsing above
            # Fallback: Try pattern-based extraction from scraped content if not found during parsing
            if not event_page_url and updated_context_doc and '## EXTERNAL CONTEXT' in updated_context_doc:
                from apps.enrichment.scrapers.website_event_parser import extract_event_page_url
                from urllib.parse import urlparse
                
                try:
                    external_section = updated_context_doc.split('## EXTERNAL CONTEXT')[1].split('##')[0]
                    
                    # Find first URL mentioned to get base domain
                    import re
                    url_match = re.search(r'FROM USER URL \((https?://[^)]+)\)', external_section)
                    if url_match:
                        base_url = url_match.group(1)
                        parsed = urlparse(base_url)
                        base_domain = parsed.netloc
                        
                        # Extract event page URL
                        event_page_url = extract_event_page_url(external_section, base_domain)
                        if event_page_url:
                            logger.info(f"   ✅ Extracted event page URL via pattern: {event_page_url}")
                except Exception as e:
                    logger.warning(f"   ⚠️  Failed to extract event page URL: {e}")
            
            enrichment_data = {
                'entities': enriched_entities,
                'events': events,
                'poster_text': poster_text,
                'vision_context': vision_context,
                'total_api_calls': total_api_calls,
                'website_url': website_url,
                'website_source': website_source,
                'context_document': updated_context_doc,  # Include updated context doc
                'event_page_url': event_page_url,  # Add event page URL
                'already_stored': False
            }
            
            return True, enrichment_data, None
            
        except Exception as e:
            error_msg = f"Enrichment failed: {str(e)}"
            logger.error(f"❌ {error_msg}", exc_info=True)
            return False, None, error_msg
    
    async def _identify_event_page_url_with_llm(
        self,
        user_provided_urls: List[str],
        events: List[Dict[str, Any]],
        poster_text: str,
        vision_context: Dict[str, Any]
    ) -> Optional[str]:
        """
        Use LLM to identify which user-provided URL is the event-specific page URL.
        
        @param user_provided_urls: List of URLs provided by user
        @type user_provided_urls: List[str]
        @param events: List of events extracted from poster
        @type events: List[Dict[str, Any]]
        @param poster_text: Poster text
        @type poster_text: str
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @return: Event-specific page URL or None
        @rtype: Optional[str]
        """
        if not user_provided_urls or len(user_provided_urls) == 0:
            return None
        
        # If only one URL, use it if it looks event-specific
        if len(user_provided_urls) == 1:
            if self._is_event_specific_url(user_provided_urls[0]):
                return user_provided_urls[0]
            return None
        
        # Use LLM to identify which URL is event-specific
        try:
            from apps.enrichment.core.openrouter import OpenRouterClient
            import os
            
            api_key = os.getenv('OPENROUTER_API_KEY')
            model = os.getenv('OPENROUTER_MODEL', 'google/gemini-2.0-flash-exp:free')
            
            if not api_key:
                logger.warning("OPENROUTER_API_KEY not set, skipping LLM-based event URL identification")
                return None
            
            openrouter = OpenRouterClient(api_key=api_key, model=model)
            
            # Build prompt
            event_title = events[0].get('title', 'Unknown Event') if events else 'Unknown Event'
            event_date = events[0].get('event_datetime', '') if events else ''
            
            urls_list = '\n'.join([f"{i+1}. {url}" for i, url in enumerate(user_provided_urls)])
            
            prompt = f"""You are helping identify which URL is the event-specific page URL.

EVENT INFORMATION:
- Title: {event_title}
- Date: {event_date}
- Poster text: {poster_text[:500] if poster_text else 'N/A'}

USER-PROVIDED URLs:
{urls_list}

TASK:
Identify which URL is the event-specific page (the page that contains details about THIS specific event, not a general venue homepage or social media page).

Return ONLY the URL number (1, 2, 3, etc.) or "none" if none of them are event-specific pages.

Examples:
- Event-specific: https://venue.nl/agenda/event-123, https://venue.nl/events/2025/new-year-party
- NOT event-specific: https://venue.nl/ (homepage), https://instagram.com/venue (social media), https://venue.nl/info (general info page)

Response (just the number or "none"):"""
            
            response = openrouter.generate_text(
                prompt,
                max_tokens=10,
                temperature=0.1
            )
            
            response = response.strip().lower()
            
            # Parse response
            if response == "none" or response == "n/a":
                return None
            
            try:
                url_index = int(response) - 1
                if 0 <= url_index < len(user_provided_urls):
                    selected_url = user_provided_urls[url_index]
                    logger.info(f"   LLM selected URL #{url_index + 1}: {selected_url}")
                    return selected_url
            except (ValueError, IndexError):
                logger.warning(f"   LLM returned invalid response: {response}")
                return None
            
        except Exception as e:
            logger.warning(f"   ⚠️  Failed to identify event page URL with LLM: {e}")
            return None
        
        return None
    
    def _is_event_specific_url(self, url: str) -> bool:
        """
        Check if URL is event-specific (e.g., /agenda/12345/event-name) vs homepage.
        
        @param url: URL to check
        @type url: str
        @return: True if URL looks like an event-specific page
        @rtype: bool
        """
        if not url:
            return False
        
        url_lower = url.lower()
        
        # Event-specific URL patterns
        event_patterns = [
            '/agenda/',
            '/event/',
            '/program/',
            '/programma/',
            '/tickets/',
            '/ticket/',
            '/programme/',
            '/shows/',
            '/show/',
            '/concerts/',
            '/concert/',
            '/events/',
        ]
        
        # Check if URL contains event-specific path
        for pattern in event_patterns:
            if pattern in url_lower:
                return True
        
        # Check if URL has numeric ID (often event IDs)
        # Pattern: /agenda/12345/event-name or /event/12345
        import re
        if re.search(r'/\d{4,}/', url_lower):
            return True
        
        return False
    
    def _is_homepage_url(self, url: str) -> bool:
        """
        Check if URL is a homepage (root domain or /home, /index).
        
        @param url: URL to check
        @type url: str
        @return: True if URL looks like a homepage
        @rtype: bool
        """
        if not url:
            return False
        
        from urllib.parse import urlparse
        parsed = urlparse(url)
        path = parsed.path.lower().strip('/')
        
        # Homepage patterns
        homepage_paths = ['', 'home', 'index', 'index.html', 'home.html']
        
        return path in homepage_paths
    
    async def _find_event_specific_venue_url(
        self,
        enriched_entities: List[Dict[str, Any]],
        events: List[Dict[str, Any]],
        vision_context: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Search for event-specific venue page URL using "Event Name + Venue Name".
        
        @param enriched_entities: List of enriched entities
        @type enriched_entities: List[Dict[str, Any]]
        @param events: List of events
        @type events: List[Dict[str, Any]]
        @param vision_context: Vision context
        @type vision_context: Dict[str, Any]
        @return: Dict with 'url' and 'source' if found, None otherwise
        @rtype: Optional[Dict[str, Any]]
        """
        # Find venue entity
        venue_entity = None
        for entity in enriched_entities:
            entity_type = entity.get('entity_type', '').lower()
            if 'venue' in entity_type:
                venue_entity = entity
                break
        
        if not venue_entity:
            logger.info("   ⚠️  No venue entity found for event-specific search")
            return None
        
        # Get event title from first event
        if not events or not events[0].get('title'):
            logger.info("   ⚠️  No event title found for event-specific search")
            return None
        
        event_title = events[0]['title']
        venue_name = venue_entity['name']
        
        # Build search query: "Event Name Venue Name"
        search_query = f"{event_title} {venue_name}"
        logger.info(f"   🔍 Searching for event-specific URL: '{search_query}'")
        
        try:
            from apps.enrichment.extractors import get_web_search_extractor
            extractor = get_web_search_extractor()
            
            # Search for event-specific page
            search_response = extractor.search(
                query=search_query,
                num_results=5,
            )
            search_results = search_response.raw_response  # For backward compatibility
            
            # Look for event-specific URLs in search results
            for item in search_results.get('items', []):
                url = item.get('link', '')
                if url and self._is_event_specific_url(url):
                    # Verify URL is from venue domain
                    venue_website = None
                    social_media = venue_entity.get('social_media', {})
                    if isinstance(social_media, dict):
                        venue_website = social_media.get('website')
                        if isinstance(venue_website, dict):
                            venue_website = venue_website.get('url', '')
                    
                    if venue_website:
                        from urllib.parse import urlparse
                        venue_domain = urlparse(venue_website).netloc
                        url_domain = urlparse(url).netloc
                        
                        if venue_domain == url_domain:
                            logger.info(f"   ✅ Found event-specific URL on venue domain: {url}")
                            return {
                                'url': url,
                                'source': 'venue_event_specific'
                            }
            
            logger.info("   ⚠️  No event-specific URL found in search results")
            return None
            
        except Exception as e:
            logger.warning(f"   ⚠️  Event-specific URL search failed: {e}")
            return None
    
    def _extract_website_from_entities(
        self,
        enriched_entities: List[Dict[str, Any]]
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Extract website URL from entities with priority: Venue homepage > Performer website.
        
        @param enriched_entities: List of enriched entities
        @type enriched_entities: List[Dict[str, Any]]
        @return: Tuple of (website_url, website_source) or (None, None)
        @rtype: Tuple[Optional[str], Optional[str]]
        """
        website_url = None
        website_source = None
        
        # First pass: Look for venue homepage
        for entity in enriched_entities:
            entity_type = entity.get('entity_type', '').lower()
            if 'venue' not in entity_type:
                continue
            
            social_media = entity.get('social_media', {})
            if isinstance(social_media, dict):
                # Check direct website field (homepage)
                direct_website = social_media.get('website')
                if direct_website:
                    if isinstance(direct_website, dict):
                        direct_website = direct_website.get('url', '')
                    if direct_website and self._is_homepage_url(direct_website):
                        website_url = direct_website
                        website_source = 'venue_homepage'
                        logger.info(f"   ✅ Found venue homepage: {website_url}")
                        return website_url, website_source
                    
                    # If not homepage, still use it as fallback
                    if direct_website and not website_url:
                        website_url = direct_website
                        website_source = 'venue_social_media'
        
        # Second pass: Look for performer website if no venue found
        if not website_url:
            for entity in enriched_entities:
                entity_type = entity.get('entity_type', '').lower()
                if 'venue' in entity_type:
                    continue
                
                social_media = entity.get('social_media', {})
                if isinstance(social_media, dict):
                    direct_website = social_media.get('website')
                    if direct_website:
                        if isinstance(direct_website, dict):
                            direct_website = direct_website.get('url', '')
                        if direct_website:
                            website_url = direct_website
                            website_source = 'entity_social_media'
                            break
        
        return website_url, website_source
    
    async def _screen_entities_for_relevance(
        self,
        entities: List[Dict[str, Any]],
        events: List[Dict[str, Any]],
        vision_context: Dict[str, Any],
        poster_text: str,
        context_document: str = ""
    ) -> List[Dict[str, Any]]:
        """
        Screen enriched entities and filter out irrelevant ones.
        
        Uses LLM to validate each entity against the event context, removing
        misclassified items like albums classified as events, songs as performers, etc.
        
        @param entities: List of enriched entities to screen
        @type entities: List[Dict[str, Any]]
        @param events: List of events for context
        @type events: List[Dict[str, Any]]
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @param poster_text: Poster text for context
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL
        @type context_document: str
        @return: Filtered list of relevant entities
        @rtype: List[Dict[str, Any]]
        """
        if not entities:
            return entities
        
        try:
            from apps.enrichment.core.openrouter import OpenRouterClient
            
            # Build context summary
            event_title = events[0].get('title', '') if events else ''
            event_desc = events[0].get('description', '') if events else ''
            theme = vision_context.get('overall_theme', '') if vision_context else ''
            
            # Build entity summary for screening
            entity_summaries = []
            MAX_ENTITY_DESCRIPTION_CHARS = 2_000  # Increased from 200 - descriptions are valuable context
            for i, entity in enumerate(entities):
                description = entity.get('biography', '') or entity.get('description', '') or ''
                entity_summaries.append({
                    'index': i,
                    'name': entity.get('name', ''),
                    'type': entity.get('entity_type', ''),
                    'confidence': entity.get('confidence', 0),
                    'description': (
                        description[:MAX_ENTITY_DESCRIPTION_CHARS] 
                        if len(description) > MAX_ENTITY_DESCRIPTION_CHARS 
                        else description
                    )
                })
            
            # Use a capable model for this important screening task
            screening_model = os.getenv('OPENROUTER_MODEL_PREMIUM', 'google/gemini-2.5-flash')
            
            client = OpenRouterClient(
                api_key=os.getenv('OPENROUTER_API_KEY'),
                model=screening_model
            )
            
            # Truncate context_document and poster_text only if extremely large
            MAX_POSTER_TEXT_CHARS = 10_000
            MAX_CONTEXT_DOCUMENT_CHARS = 50_000
            
            truncated_poster_text = (
                poster_text[:MAX_POSTER_TEXT_CHARS] 
                if poster_text and len(poster_text) > MAX_POSTER_TEXT_CHARS 
                else (poster_text or 'N/A')
            )
            truncated_context_document = (
                context_document[:MAX_CONTEXT_DOCUMENT_CHARS] 
                if context_document and len(context_document) > MAX_CONTEXT_DOCUMENT_CHARS 
                else (context_document or 'N/A')
            )
            
            prompt = f"""You are validating extracted entities for an event poster. The event could be ANY type: concert, art market, protest, language cafe, community gathering, workshop, etc.

EVENT CONTEXT:
- Event Title: {event_title}
- Theme: {theme}
- Poster Text: {truncated_poster_text}

CONTEXT DOCUMENT (scraped from user-provided URL):
{truncated_context_document}

ENTITIES TO VALIDATE:
{json.dumps(entity_summaries, indent=2)}

CRITICAL: Analyze each entity against ALL available context (poster text + context document).

REMOVE an entity if ANY of these apply:
1. It's a WORK/PRODUCT name misclassified as an entity:
   - Album, song, book, artwork, recipe, project that the main entity creates/performs/presents
   - Look for patterns: "[Entity] performs/presents/showcases [Work]", "[Work] in its entirety"
2. It's REDUNDANT - essentially the same as another entity or subset of another
3. It's a GENERIC term - not a specific identifiable entity (e.g., "concert", "workshop", "event")
4. It's part of the event TITLE rather than a separate entity
5. The context document reveals it's NOT a real entity (e.g., it's described as a product, album, theme, etc.)

KEEP an entity if:
- It's the PRIMARY organizer, performer, host, or creator featured on the poster
- It's a VENUE or location where the event takes place
- It's a GUEST, collaborator, or featured participant
- It's a legitimate organization, group, or person involved in the event

Return ONLY a JSON array of indices to KEEP: [0, 2] means keep indices 0 and 2.
Return ONLY the JSON array, no explanation."""

            response = client.generate_text(
                prompt,
                max_tokens=100,
                temperature=0.1
            )
            
            # Parse response
            try:
                # Clean response
                cleaned = response.strip()
                if '```' in cleaned:
                    cleaned = cleaned.split('```')[1].split('```')[0].strip()
                    if cleaned.startswith('json'):
                        cleaned = cleaned[4:].strip()
                
                kept_indices = json.loads(cleaned)
                
                if isinstance(kept_indices, list) and all(isinstance(i, int) for i in kept_indices):
                    # Filter entities
                    original_count = len(entities)
                    filtered = [entities[i] for i in kept_indices if 0 <= i < len(entities)]
                    removed_count = original_count - len(filtered)
                    
                    if removed_count > 0:
                        # Log which entities were removed
                        for i, entity in enumerate(entities):
                            if i not in kept_indices:
                                logger.info(f"   🚫 Removed entity: {entity.get('name')} (type: {entity.get('entity_type')}) - LLM screening")
                    
                    return filtered
                    
            except (json.JSONDecodeError, ValueError) as e:
                logger.warning(f"   ⚠️  Entity screening parse error: {e}, keeping all entities")
                return entities
                
        except Exception as e:
            logger.warning(f"   ⚠️  Entity screening failed: {e}, keeping all entities")
            return entities
        
        return entities
    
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
                import difflib
                
                spotify = SpotifyExtractor()
                artists = spotify.search_artists(entity_name, limit=5)
                if artists:
                    # Find best matching artist instead of just taking the first result
                    # This prevents mismatches like "Corensjon" -> "Cornunc" (0.62 similarity)
                    entity_name_lower = entity_name.lower().strip()
                    
                    best_artist = None
                    best_score = 0.0
                    match_type = None
                    
                    for artist in artists:
                        artist_name = artist.get('name', '').lower().strip()
                        
                        # Exact match (case-insensitive) - highest confidence
                        if artist_name == entity_name_lower:
                            best_artist = artist
                            best_score = 1.0
                            match_type = "exact"
                            logger.info(f"   🎯 Exact match found: {artist.get('name')}")
                            break
                        
                        # Exact substring check - if entity name is exact substring of artist name (or vice versa)
                        # This handles cases like "HENGE" matching "HENGE" but not "Don Henley"
                        if entity_name_lower in artist_name or artist_name in entity_name_lower:
                            # Boost score significantly for exact substring matches
                            similarity = 0.9  # High confidence for substring match
                            match_type = "substring"
                        else:
                            # Calculate fuzzy similarity ratio
                            similarity = difflib.SequenceMatcher(None, entity_name_lower, artist_name).ratio()
                            match_type = "fuzzy"
                        
                        if similarity > best_score:
                            best_score = similarity
                            best_artist = artist
                    
                    # Raise threshold to 0.75 to prevent false matches like "Corensjon" -> "Cornunc" (0.62)
                    # Only use result if similarity is high enough
                    if best_artist and best_score >= 0.75:
                        artist = best_artist
                        logger.info(f"   ✅ Spotify match: {artist.get('name')} (score: {best_score:.2f}, type: {match_type}, confidence: {'HIGH' if best_score >= 0.9 else 'MEDIUM'})")
                    elif best_artist and best_score >= 0.6:
                        # Log warning for matches below threshold but above old threshold
                        logger.warning(f"   ⚠️  Spotify match below threshold: {best_artist.get('name')} (score: {best_score:.2f}, type: {match_type}) - REJECTED (threshold: 0.75)")
                        artist = None  # Reject match
                    elif artists:
                        # Fallback to first result if no good match, but log warning
                        artist = artists[0]
                        logger.warning(f"   ⚠️  No good Spotify match (best: {best_score:.2f}), using first result: {artist.get('name')}")
                    else:
                        artist = None
                    
                    # Only add Spotify data if we have a valid match
                    if artist:
                        # Construct Spotify web URL from artist ID
                        # Search API doesn't return external_urls, so we build it from the ID
                        artist_id = artist.get('id', '')
                        spotify_url = f"https://open.spotify.com/artist/{artist_id}" if artist_id else ''
                        
                        # Get enhanced artist details (images, top tracks, external URLs)
                        try:
                            artist_details = spotify.get_artist_details(
                                artist_id=artist_id,
                                include_top_tracks=True,
                                max_tracks=3,
                                poster_id=None,
                                run_id=None,
                                stage=None
                            )
                            
                            # Extract top tracks (first 3)
                            top_tracks = []
                            if artist_details.get('top_tracks') and artist_details['top_tracks'].get('tracks'):
                                for track in artist_details['top_tracks']['tracks'][:3]:
                                    top_tracks.append({
                                        'name': track.get('name', ''),
                                        'preview_url': track.get('preview_url'),
                                        'url': track.get('external_urls', {}).get('spotify', ''),
                                        'popularity': track.get('popularity', 0)
                                    })
                            
                            # Extract external URLs
                            external_urls = artist_details.get('external_urls', {})
                            
                            # Extract images
                            images = artist_details.get('images', [])
                            
                            artist_data = {
                                'url': spotify_url,
                                'uri': artist.get('uri', ''),
                                'genres': artist.get('genres', []),
                                'followers': artist.get('followers', {}).get('total', 0),
                                'popularity': artist.get('popularity', 0),
                                'name': artist.get('name', entity_name),
                                'images': images,
                                'top_tracks': top_tracks,
                                'external_urls': external_urls
                            }
                        except Exception as e:
                            logger.warning(f"   ⚠️  Failed to get enhanced Spotify details for {artist_id}: {e}")
                            # Fallback to basic data
                            artist_data = {
                                'url': spotify_url,
                                'uri': artist.get('uri', ''),
                                'genres': artist.get('genres', []),
                                'followers': artist.get('followers', {}).get('total', 0),
                                'popularity': artist.get('popularity', 0),
                                'name': artist.get('name', entity_name)
                            }
                        
                        results['spotify'] = artist_data
                        top_tracks_count = len(artist_data.get('top_tracks', [])) if 'top_tracks' in artist_data else 0
                        logger.info(f"   🎵 Spotify: Found {artist_data['name']} (match: {best_score:.2f}, {artist_data['followers']} followers, {top_tracks_count} top tracks, {spotify_url})")
                    else:
                        logger.info(f"   ⚠️  No Spotify match found for '{entity_name}' (best score: {best_score:.2f} < 0.75 threshold)")
                else:
                    logger.warning(f"   ⚠️  No Spotify results found for: {entity_name}")
            except Exception as e:
                logger.error(f"❌ Spotify search failed: {e}", exc_info=True)
                raise
        
        # Web search - Use vision-generated or fallback query
        if search_query:
            try:
                from apps.enrichment.extractors import get_web_search_extractor
                extractor = get_web_search_extractor()
                
                # USE VISION-GENERATED SEARCH QUERY (Stage 1 is smarter!)
                # Vision sees full poster context and generates optimal queries per entity
                # Examples: "Kapitaal Utrecht", "Zuza Loch", "Vogelfrei Utrecht"
                vision_query = entity.get('search_query', '').strip()
                
                # Fallback: Use simple name if vision didn't provide query
                search_query = vision_query if vision_query else entity_name.title()
                
                logger.info(f"   🔍 Search query: {search_query} {'(vision)' if vision_query else '(fallback)'}")
                
                search_results = extractor.search_with_ai_synthesis(
                    query=search_query,
                    entity_name=entity_name,
                    entity_type=entity_type,
                    num_results=10,
                )
                
                # Convert EntityEnrichmentResult to dict for backward compatibility
                results['google_cse'] = {
                    'entity': search_results.entity,
                    'search_metadata': search_results.search_metadata,
                    'ai_generated_summary': search_results.ai_generated_summary,
                    'raw_search_results': search_results.raw_search_results,
                    'cost_breakdown': search_results.cost_breakdown,
                }
            except Exception as e:
                logger.warning(f"Web search failed: {e}")
        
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
    
    async def _extract_venue_from_location(
        self,
        event_location: str,
        vision_context: Dict[str, Any],
        poster_text: str,
        context_document: str = ""
    ) -> Optional[Dict[str, Any]]:
        """
        Extract venue entity from event.location string.
        
        Extracts venue name from location string (e.g., "Tivoli Vredenburg" from
        "Tivoli Vredenburg, Utrecht") and enriches it with Google Places.
        
        @param event_location: Event location string
        @type event_location: str
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @param poster_text: Poster text for context
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL
        @type context_document: str
        @return: Venue entity dict or None if extraction fails
        @rtype: Optional[Dict[str, Any]]
        """
        if not event_location or len(event_location.strip()) < 3:
            return None
        
        try:
            # Extract venue name from location string
            # Common patterns: "Venue Name", "Venue Name, City", "Venue Name, Street, City"
            location_parts = [p.strip() for p in event_location.split(',')]
            venue_name = location_parts[0].strip()  # First part is usually the venue name
            
            if not venue_name or len(venue_name) < 3:
                logger.warning(f"Could not extract venue name from location: {event_location}")
                return None
            
            logger.info(f"   Extracted venue name: '{venue_name}' from location: '{event_location}'")
            
            # Create venue entity dict
            venue_entity = {
                'name': venue_name,
                'entity_type': 'venue',
                'confidence': 0.8,  # Medium confidence since extracted from location
                'insights': f'Venue extracted from event location: {event_location}',
                'search_query': f"{venue_name} Netherlands"
            }
            
            # Run enrichment providers for venue
            raw_results = await self._run_enrichment_providers(
                venue_entity,
                venue_entity['search_query'],
                vision_context
            )
            
            # Consolidate enrichment results
            consolidated = self.consolidator.consolidate_enrichment(
                venue_entity['name'],
                venue_entity['entity_type'],
                venue_entity['confidence'],
                venue_entity['insights'],
                vision_context,
                raw_results,
                poster_text=poster_text,
                context_document=context_document
            )
            
            # Build enriched venue entity
            enriched_venue = {
                'name': venue_name,
                'entity_type': 'venue',
                'confidence': venue_entity['confidence'],
                'is_relevant': consolidated.get('is_relevant', True),  # Assume relevant if extracted from event
                'rejection_reason': consolidated.get('rejection_reason'),
                'consolidation_confidence': consolidated.get('confidence', 0.8),
                'description': consolidated.get('consolidated_description', ''),
                'search_query': raw_results.get('search_query_used', venue_entity['search_query']),
                'social_media': consolidated.get('filtered_data', {}).get('social_media', {}),
                'spotify': {},  # Venues don't have Spotify
                'google_places': consolidated.get('filtered_data', {}).get('google_places', {}),
                'raw_enrichment': consolidated
            }
            
            logger.info(f"   ✅ Venue entity enriched: {venue_name} (Google Places: {'yes' if enriched_venue.get('google_places') else 'no'})")
            
            return enriched_venue
            
        except Exception as e:
            logger.error(f"❌ Failed to extract venue from location '{event_location}': {e}", exc_info=True)
            return None
    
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
                            ON CONFLICT (poster_id, name, entity_type) DO UPDATE SET
                                confidence = EXCLUDED.confidence,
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
                        
                        # Get event_page_url from enrichment_data (same for all events from same poster)
                        event_page_url = enrichment_data.get('event_page_url')
                        
                        await conn.execute("""
                            INSERT INTO events (
                                poster_id, title, description, schedule,
                                event_datetime, event_datetimes,
                                location, performers, pricing, event_page_url
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                        """,
                            poster_id,
                            event.get('title', 'Untitled Event'),
                            event.get('description', ''),
                            event.get('schedule', []),
                            event_datetime,
                            parsed_datetimes if parsed_datetimes else None,
                            event.get('location', ''),
                            event.get('performers', []),
                            json.dumps(normalize_pricing(event.get('pricing', {}))),
                            event_page_url
                        )
                    
                    # Update poster status and website URL
                    await conn.execute("""
                        UPDATE posters
                        SET status = 'enriched',
                            enriched_at = NOW(),
                            poster_text = $2,
                            overall_theme = $3,
                            website_url = $4,
                            website_source = $5
                        WHERE poster_id = $1
                    """,
                        poster_id,
                        enrichment_data.get('poster_text', ''),
                        enrichment_data.get('vision_context', {}).get('overall_theme', ''),
                        enrichment_data.get('website_url'),
                        enrichment_data.get('website_source')
                    )
                    
                    # Update Context Document in vision_analysis
                    # This is THE source of truth that combines all information
                    context_document = enrichment_data.get('context_document', '')
                    if context_document:
                        await conn.execute("""
                            UPDATE vision_analysis
                            SET context_document = $2,
                                updated_at = NOW()
                            WHERE poster_id = $1
                        """,
                            poster_id,
                            context_document
                        )
                        logger.info(f"   ✅ Updated Context Document: {len(context_document)} chars")
            
            logger.info(f"💾 Stored enrichment results for poster_id={poster_id}")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to store enrichment results: {e}", exc_info=True)
            return False

