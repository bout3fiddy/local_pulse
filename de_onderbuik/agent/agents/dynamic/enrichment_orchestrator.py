"""
EnrichmentOrchestratorAgent using strategy-based enrichment architecture.

This orchestrator coordinates enrichment using entity recognition and
multiple enrichment strategies (web search, LLM synthesis) for comprehensive
event enrichment.
"""

import asyncio
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

try:
    from google.cloud import firestore
except ImportError:
    firestore = None

from de_onderbuik.agent.core.base_agent import BaseOrchestratorAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.agent.agents.static.entity_recognition import EntityRecognitionAgent
from de_onderbuik.agent.enrichment import WebEnrichmentStrategy, TavilySearchProvider, SerpApiSearchProvider
from de_onderbuik.agent.enrichment.llm_synthesis_strategy import LLMSynthesisStrategy
from de_onderbuik.config_manager import get_config, get_search_provider_config

logger = get_logger(__name__)


class EnrichmentOrchestratorAgent(BaseOrchestratorAgent):
    """
    Strategy-based orchestrator for comprehensive entity enrichment.
    
    This orchestrator uses entity recognition and multiple enrichment strategies
    to enrich events with venue information, artist data, and contextual details.
    """
    
    def __init__(self, project_id: Optional[str] = None):
        """Initialize the enrichment orchestrator."""
        super().__init__()
        
        # Get configuration
        self.config = get_config()
        
        # Initialize Firestore client
        self.db = firestore.Client(project=project_id) if firestore and project_id else None
        
        # Initialize entity recognition agent
        self.entity_agent = EntityRecognitionAgent()
        
        # Initialize enrichment strategies with configuration
        search_provider = self._create_search_provider()
        self.search_strategy = WebEnrichmentStrategy(
            search_provider=search_provider
        )
        
        self.synthesis_strategy = LLMSynthesisStrategy(
            api_key=self.config.openrouter_api_key,
            model=self.config.llm.synthesis_model
        )
        
        # Orchestrator statistics
        self._orchestrator_stats = {
            'total_enrichments': 0,
            'successful_enrichments': 0,
            'failed_enrichments': 0,
            'entities_processed': 0,
            'venues_enriched': 0,
            'artists_enriched': 0,
            'search_operations': 0,
            'synthesis_operations': 0
        }
    
    def _create_search_provider(self):
        """Create search provider based on configuration with fallback logic."""
        provider_name = self.config.search.provider
        provider_config = get_search_provider_config()
        
        # Try to create the primary provider
        if provider_name == "tavily":
            if provider_config['api_key']:
                return TavilySearchProvider(
                    api_key=provider_config['api_key'],
                    max_results=provider_config['max_results']
                )
            else:
                logger.warning("Tavily API key not available, falling back to SerpApi")
                return self._create_fallback_provider()
                
        elif provider_name == "serpapi":
            if provider_config['api_key']:
                return SerpApiSearchProvider(
                    api_key=provider_config['api_key'],
                    gl=provider_config['gl'],
                    hl=provider_config['hl'],
                    country=provider_config['country']
                )
            else:
                logger.warning("SerpApi API key not available, falling back to Tavily")
                return self._create_fallback_provider()
        else:
            raise ValueError(f"Unknown search provider: {provider_name}. Supported: tavily, serpapi")
    
    def _create_fallback_provider(self):
        """Create a fallback search provider when the primary one is unavailable."""
        # Try Tavily as fallback
        if self.config.tavily_api_key:
            logger.info("Using Tavily as fallback provider")
            return TavilySearchProvider(
                api_key=self.config.tavily_api_key,
                max_results=self.config.search.tavily_max_results
            )
        
        # Try SerpApi as fallback
        if self.config.serpapi_api_key:
            logger.info("Using SerpApi as fallback provider")
            return SerpApiSearchProvider(
                api_key=self.config.serpapi_api_key,
                gl=self.config.search.serpapi_gl,
                hl=self.config.search.serpapi_hl,
                country=self.config.search.serpapi_country
            )
        
        # If no providers are available, create a mock provider that returns empty results
        logger.error("No search providers with valid API keys available, using mock provider")
        return self._create_mock_provider()
    
    def _create_mock_provider(self):
        """Create a mock provider that returns empty results when no real providers are available."""
        from de_onderbuik.agent.enrichment.providers.base_provider import BaseSearchProvider
        from datetime import datetime
        
        class MockSearchProvider(BaseSearchProvider):
            def get_provider_name(self) -> str:
                return "mock"
            
            async def search(self, query: str, context: Dict[str, Any]) -> Dict[str, Any]:
                logger.warning(f"Mock search provider used for query: {query}")
                return {
                    'knowledge_graph': None,
                    'profiles': None,
                    'organic_results': [],
                    'albums': None,
                    'listen': None,
                    'inline_images': None,
                    'search_metadata': {'mock_search': True},
                    'retrieved_at': datetime.now().isoformat(),
                    'provider': 'mock'
                }
        
        return MockSearchProvider()
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return 'enrichment_orchestrator'
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this orchestrator supports."""
        return [
            'enrich_entities',  # Primary capability expected by orchestrator
            'coordinate_dynamic_enrichment'
        ]
    
    @property
    def workflow_capabilities(self) -> List[str]:
        """Return the list of workflow capabilities this orchestrator supports."""
        return ['identify_entities', 'enrich_entities', 'merge_results']
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this orchestrator can handle."""
        return 8000  # Higher limit for orchestrator
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute comprehensive enrichment orchestration using strategies.
        
        Args:
            task: The enrichment task containing raw event data
            
        Returns:
            AgentResult with enrichment completion status
        """
        try:
            execution_context = self._initialize_execution(task)
            enriched_event = await self._perform_enrichment(task, execution_context)
            storage_result = await self._store_enriched_event(
                task.payload.get('raw_event_id'), enriched_event
            )
            
            if not storage_result['success']:
                return self._handle_storage_failure(task, storage_result)
            
            await self._finalize_enrichment(task, storage_result, execution_context)
            return self._create_success_result(task, storage_result, execution_context)
            
        except Exception as e:
            return self._handle_enrichment_failure(task, e)
    
    def _initialize_execution(self, task: AgentTask) -> Dict[str, Any]:
        """Initialize execution context and update stats."""
        start_time = datetime.now()
        self._start_time = start_time
        self._orchestrator_stats['total_enrichments'] += 1
        return {
            'start_time': start_time,
            'entities_processed': 0
        }
    
    async def _perform_enrichment(self, task: AgentTask, context: Dict[str, Any]) -> Dict[str, Any]:
        """Perform the core enrichment workflow."""
        raw_event_data = await self._load_raw_event(task)
        if not raw_event_data:
            raise ValueError("Failed to load raw event data")
        
        self._current_raw_data = raw_event_data
        entity_result = await self._identify_entities(raw_event_data)
        
        # Safety check for entity_result
        if not entity_result or not isinstance(entity_result, dict):
            logger.warning("Entity recognition returned invalid result")
            return await self._create_basic_enriched_event(raw_event_data)
        
        context['entities_processed'] = len(entity_result.get('entities', []))
        
        if not entity_result.get('entities', []):
            logger.warning("No entities identified for enrichment")
            return await self._create_basic_enriched_event(raw_event_data)
        
        enriched_entities = await self._enrich_entities(entity_result['entities'])
        return await self._create_enriched_event(raw_event_data, enriched_entities)
    
    def _handle_storage_failure(self, task: AgentTask, storage_result: Dict[str, Any]) -> AgentResult:
        """Handle storage failure scenario."""
        return self._create_result(
            task, TaskStatus.FAILURE,
            error=f"Failed to store enriched event: {storage_result['error']}"
        )
    
    async def _finalize_enrichment(self, task: AgentTask, storage_result: Dict[str, Any], 
                                  context: Dict[str, Any]) -> None:
        """Finalize enrichment by updating status and stats."""
        await self._update_raw_status(
            task.payload.get('raw_event_id'), 'completed', storage_result['enriched_id']
        )
        self._orchestrator_stats['successful_enrichments'] += 1
    
    def _create_success_result(self, task: AgentTask, storage_result: Dict[str, Any], 
                              context: Dict[str, Any]) -> AgentResult:
        """Create successful enrichment result."""
        execution_time = (datetime.now() - context['start_time']).total_seconds() * 1000
        
        return self._create_result(
            task, TaskStatus.SUCCESS,
            result={
                'enriched_event_id': storage_result['enriched_id'],
                'enrichment_time_ms': execution_time,
                'entities_processed': context['entities_processed'],
                'orchestrator_stats': self._orchestrator_stats.copy(),
                # Include the actual enriched event data for response formatting
                'enriched_event': storage_result.get('enriched_event', {}),
                # Also store metadata for backward compatibility
                'metadata': {
                    'enriched_event_id': storage_result['enriched_id'],
                    'enrichment_time_ms': execution_time,
                    'entities_processed': context['entities_processed']
                }
            }
        )
    
    def _handle_enrichment_failure(self, task: AgentTask, error: Exception) -> AgentResult:
        """Handle enrichment failure scenario."""
        logger.error(f"Enrichment orchestration failed: {error}")
        self._orchestrator_stats['failed_enrichments'] += 1
        return self._create_result(
            task, TaskStatus.FAILURE,
            error=str(error), error_type=type(error).__name__
        )
    
    async def _identify_entities(self, raw_event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Identify enrichable entities using the EntityRecognitionAgent.
        
        Args:
            raw_event_data: Raw event data
            
        Returns:
            Dictionary containing identified entities
        """
        try:
            # Clean raw event data to remove non-serializable Firestore timestamps
            cleaned_raw_data = self._make_json_serializable(raw_event_data)
            
            # Create task for entity recognition
            entity_task = AgentTask(
                task_id=f"entity_recognition_{uuid.uuid4().hex[:8]}",
                capability="identify_enrichable_entities",
                payload={'raw_event_data': cleaned_raw_data}
            )
            
            # Execute entity recognition
            entity_result = await self.entity_agent.execute(entity_task)
            
            if entity_result.status.value == "success":
                self._orchestrator_stats['entities_processed'] += len(
                    entity_result.result.get('entities', [])
                )
                return entity_result.result
            else:
                logger.warning(f"Entity recognition failed: {entity_result.error}")
                return {'entities': []}
                
        except Exception as e:
            logger.error(f"Error in entity identification: {e}")
            return {'entities': []}
    
    async def _enrich_entities(self, entities: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Enrich entities using web search and LLM synthesis strategies.
        
        Args:
            entities: List of identified entities
            
        Returns:
            Dictionary of enriched entity data
        """
        enriched_data = {
            'venues': [],
            'artists': [],
            'speakers': [],
            'organizations': []
        }
        
        # Process entities in parallel by type for efficiency
        venue_entities = [e for e in entities if e.get('entity_type') == 'venue']
        artist_entities = [e for e in entities if e.get('entity_type') == 'artist']
        
        # Enrich venues
        if venue_entities:
            venue_tasks = [self._enrich_venue_entity(entity) for entity in venue_entities]
            venue_results = await asyncio.gather(*venue_tasks, return_exceptions=True)
            
            for result in venue_results:
                if isinstance(result, dict) and not isinstance(result, Exception):
                    enriched_data['venues'].append(result)
                    self._orchestrator_stats['venues_enriched'] += 1
        
        # Enrich artists
        if artist_entities:
            artist_tasks = [self._enrich_artist_entity(entity) for entity in artist_entities]
            artist_results = await asyncio.gather(*artist_tasks, return_exceptions=True)
            
            for result in artist_results:
                if isinstance(result, dict) and not isinstance(result, Exception):
                    enriched_data['artists'].append(result)
                    self._orchestrator_stats['artists_enriched'] += 1
        
        return enriched_data
    
    async def _enrich_venue_entity(self, entity: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich a venue entity using web search and synthesis.
        
        Args:
            entity: Venue entity data
            
        Returns:
            Enriched venue data
        """
        try:
            entity_name = entity.get('entity_name', '')
            location = entity.get('location_hint', '')
            
            # Step 1: Web search for venue information
            search_context = {
                'entity_type': 'venue',
                'location_hint': location
            }
            
            search_result = await self.search_strategy.execute(entity_name, search_context)
            self._orchestrator_stats['search_operations'] += 1

            # Step 2: LLM synthesis of search results
            synthesis_context = {
                'search_results': search_result.get('search_results', []),
                'entity_type': 'venue'
            }
            
            synthesis_result = await self.synthesis_strategy.execute(
                entity_name, synthesis_context
            )
            self._orchestrator_stats['synthesis_operations'] += 1
            
            # Step 3: Structure venue data
            return {
                'name': entity_name,
                'original_data': entity,
                'search_data': search_result,
                'enriched_data': synthesis_result.get('synthesized_data', {}),
                'confidence': synthesis_result.get('confidence', 0.5),
                'enrichment_timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error enriching venue {entity.get('entity_name', 'unknown')}: {e}")
            return {
                'name': entity.get('entity_name', ''),
                'original_data': entity,
                'error': str(e)
            }
    
    async def _enrich_artist_entity(self, entity: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich an artist entity using web search and synthesis.
        
        Args:
            entity: Artist entity data
            
        Returns:
            Enriched artist data
        """
        try:
            entity_name = entity.get('entity_name', '')
            
            # Step 1: Web search for artist information
            search_context = {
                'entity_type': 'artist'
            }
            
            search_result = await self.search_strategy.execute(entity_name, search_context)
            self._orchestrator_stats['search_operations'] += 1
            
            # Step 2: LLM synthesis of search results
            synthesis_context = {
                'search_results': search_result.get('search_results', []),
                'entity_type': 'artist'
            }
            
            synthesis_result = await self.synthesis_strategy.execute(
                entity_name, synthesis_context
            )
            self._orchestrator_stats['synthesis_operations'] += 1
            
            # Step 3: Structure artist data
            return {
                'name': entity_name,
                'original_data': entity,
                'search_data': search_result,
                'enriched_data': synthesis_result.get('synthesized_data', {}),
                'confidence': synthesis_result.get('confidence', 0.5),
                'enrichment_timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error enriching artist {entity.get('entity_name', 'unknown')}: {e}")
            return {
                'name': entity.get('entity_name', ''),
                'original_data': entity,
                'error': str(e)
            }
    
    async def _create_enriched_event(self, raw_event_data: Dict[str, Any], 
                                   enriched_entities: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a structured enriched event with nested organization.
        
        Args:
            raw_event_data: Original raw event data
            enriched_entities: Enriched entity data
            
        Returns:
            Well-structured enriched event with nested data organization
        """
        extracted_data = raw_event_data.get('extractedData', [])
        original_event = extracted_data[0] if extracted_data else {}
        
        # Create properly structured enriched event
        enriched_event = {
            'id': str(uuid.uuid4()),
            'rawEventId': raw_event_data.get('id'),
            'segment_phashes': raw_event_data.get('segment_phashes', []),
            
            # Core event information
            'event': {
                'name': original_event.get('event_name', 'Unknown Event'),
                'description': original_event.get('description', ''),
                'category': 'music',  # Infer from context
                'tags': ['event', 'live_music'],
                'confidence': original_event.get('confidence', 0.0)
            },
            
            # Date and time information
            'schedule': {
                'startDate': original_event.get('date_time', ''),
                'endDate': None,  # Not typically specified in posters
                'timezone': 'Europe/Amsterdam'  # Default for Dutch events
            },
            
            # Venue information (structured)
            'venue': self._create_structured_venue(enriched_entities.get('venues', []), original_event),
            
            # Artist information (array of structured objects)
            'artists': self._create_structured_artists(enriched_entities.get('artists', []), original_event),
            
            # Pricing information
            'pricing': {
                'type': self._infer_price_type(original_event.get('price', '')),
                'amount': self._extract_price_amount(original_event.get('price', '')),
                'currency': 'EUR',
                'description': original_event.get('price', '')
            },
            
            # Enrichment metadata
            'enrichmentMetadata': {
                'timestamp': datetime.now().isoformat(),
                'agent': self.agent_id,
                'entitiesProcessed': len(enriched_entities.get('venues', [])) + len(enriched_entities.get('artists', [])),
                'successfulEnrichments': self._count_successful_enrichments(enriched_entities),
                'sources': self._collect_enrichment_sources(enriched_entities),
                'processingTime': getattr(self, '_enrichment_start_time', time.time()),
                'cacheHits': 0  # Track cache utilization
            }
        }
        
        return enriched_event
    
    def _create_structured_venue(self, enriched_venues: List[Dict[str, Any]], original_event: Dict[str, Any]) -> Dict[str, Any]:
        """Create structured venue information."""
        venue_data = enriched_venues[0] if enriched_venues else {}
        enriched_data = venue_data.get('enriched_data', {})
        
        # Extract social media data for venue
        social_media = enriched_data.get('social_media', {})
        
        return {
            'name': original_event.get('venue_name', ''),
            'address': enriched_data.get('address', ''),
            'location': {
                'city': original_event.get('location', ''),
                'country': 'Netherlands',  # Default for Utrecht events
                'coordinates': {
                    'lat': enriched_data.get('latitude'),
                    'lng': enriched_data.get('longitude')
                } if enriched_data.get('latitude') and enriched_data.get('longitude') else None
            },
            'type': enriched_data.get('venue_type', 'unknown'),
            'capacity': enriched_data.get('capacity'),
            'website': enriched_data.get('website'),
            'socialMedia': {
                'instagram': social_media.get('instagram'),
                'facebook': social_media.get('facebook')
            },
            'enrichmentMetadata': {
                'confidence': venue_data.get('confidence', 0.0),
                'sources': enriched_data.get('sources', [])
            } if venue_data else {}
        }
    
    def _create_structured_artists(self, enriched_artists: List[Dict[str, Any]], original_event: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Create structured artist information array."""
        artists = []
        original_artists = original_event.get('artists', [])
        
        # Create mapping from original artists to enriched data
        enriched_by_name = {artist.get('name', ''): artist for artist in enriched_artists}
        
        for artist_name in original_artists:
            enriched_artist = enriched_by_name.get(artist_name, {})
            enriched_data = enriched_artist.get('enriched_data', {})
            
            # Extract social media data
            social_media = enriched_data.get('social_media', {})
            
            # Create social media object with non-null values (include all platforms we expect)
            social_media_data = {}
            for platform in ['instagram', 'twitter', 'facebook', 'youtube', 'soundcloud']:
                if social_media.get(platform):
                    social_media_data[platform] = social_media.get(platform)
                else:
                    social_media_data[platform] = None
            
            # Also check for other platforms that might be found
            for platform in social_media:
                if platform not in social_media_data and social_media.get(platform):
                    # Map some common platform variations
                    if platform == 'spotify':
                        # Don't add Spotify to socialMedia, it goes in externalIds
                        continue
                    else:
                        social_media_data[platform] = social_media.get(platform)
            
            artist_info = {
                'name': artist_name,
                'genres': self._clean_list_field(enriched_data.get('genres')),
                'country': enriched_data.get('country'),
                'popularity': enriched_data.get('popularity', 0),
                'biography': enriched_data.get('biography', ''),
                'website': enriched_data.get('website'),
                'socialMedia': social_media_data,
                'externalIds': {
                    'spotify': enriched_data.get('spotify_id') or self._extract_spotify_id_from_url(social_media.get('spotify')),
                    'musicbrainz': enriched_data.get('musicbrainz_id'),
                    'spotifyUrl': social_media.get('spotify')
                },
                'enrichmentMetadata': {
                    'confidence': enriched_artist.get('confidence', 0.0),
                    'sources': enriched_data.get('sources', [])
                } if enriched_artist else {}
            }
            
            # Only include fields that have actual data, but always include socialMedia structure
            filtered_artist = {}
            for k, v in artist_info.items():
                if k == 'socialMedia':
                    # Always include socialMedia structure even if all values are None
                    filtered_artist[k] = v
                elif v is not None and v != '' and v != []:
                    filtered_artist[k] = v
            
            artists.append(filtered_artist)
        
        return artists
    
    def _infer_price_type(self, price_str: str) -> str:
        """Infer price type from price string."""
        if not price_str:
            return 'unknown'
        price_lower = price_str.lower()
        if 'free' in price_lower or 'gratis' in price_lower:
            return 'free'
        elif 'fundraiser' in price_lower or 'donation' in price_lower:
            return 'donation'
        elif any(char.isdigit() for char in price_str):
            return 'paid'
        else:
            return 'unknown'
    
    def _extract_price_amount(self, price_str: str) -> Optional[float]:
        """Extract numerical price amount from price string."""
        if not price_str:
            return None
        
        # Look for patterns like €10, 10 euro, $15, etc.
        import re
        price_pattern = r'[€$£]?\s*(\d+(?:\.\d{2})?)'
        match = re.search(price_pattern, price_str)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return None
    
    def _count_successful_enrichments(self, enriched_entities: Dict[str, Any]) -> int:
        """Count successful enrichments."""
        count = 0
        for entity_type in enriched_entities:
            for entity in enriched_entities[entity_type]:
                if entity.get('enriched_data') and not entity.get('error'):
                    count += 1
        return count
    
    def _collect_enrichment_sources(self, enriched_entities: Dict[str, Any]) -> List[str]:
        """Collect all enrichment sources."""
        sources = set()
        for entity_type in enriched_entities:
            for entity in enriched_entities[entity_type]:
                enriched_data = entity.get('enriched_data', {})
                entity_sources = enriched_data.get('sources', [])
                if isinstance(entity_sources, list):
                    sources.update(entity_sources)
                elif isinstance(entity_sources, str):
                    sources.add(entity_sources)
        return list(sources)
    
    def _clean_list_field(self, field_value) -> Optional[List[str]]:
        """Clean list fields to remove null/empty values."""
        if not field_value:
            return None
        if isinstance(field_value, str):
            return [field_value] if field_value.strip() else None
        if isinstance(field_value, list):
            cleaned = [item for item in field_value if item and str(item).strip()]
            return cleaned if cleaned else None
        return None
    
    def _extract_spotify_id_from_url(self, spotify_url: Optional[str]) -> Optional[str]:
        """Extract Spotify artist ID from a Spotify URL."""
        if not spotify_url or not isinstance(spotify_url, str):
            return None
        
        # Handle various Spotify URL formats
        # https://open.spotify.com/artist/7eiTMbuHYUPjrAMjIhAVDB
        # https://open.spotify.com/intl-es/artist/7mhCgHESQzEKKyWshkMTwW
        import re
        
        patterns = [
            r'open\.spotify\.com/(?:intl-[^/]+/)?artist/([a-zA-Z0-9]+)',
            r'spotify:artist:([a-zA-Z0-9]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, spotify_url)
            if match:
                return match.group(1)
        
        return None
    
    async def _load_raw_event(self, task: AgentTask) -> Optional[Dict[str, Any]]:
        """
        Load raw event data from Firestore or task payload.
        
        Args:
            task: The enrichment task
            
        Returns:
            Raw event data or None if not found
        """
        try:
            raw_event_id = task.payload.get('raw_event_id')
            if not raw_event_id:
                logger.error("No raw_event_id provided in task payload")
                return None
            
            # Try to load from Firestore if available
            if self.db:
                try:
                    doc_ref = self.db.collection('raw_events').document(raw_event_id)
                    doc = doc_ref.get()
                    if doc.exists:
                        return doc.to_dict()
                except Exception as e:
                    logger.warning(f"Failed to load from Firestore: {e}")
            
            # Fallback to task payload data
            return {
                'id': raw_event_id,
                'extractedData': task.payload.get('extracted_data', []),
                'processingStatus': 'pending',
                'createdAt': datetime.now().isoformat(),
                'imageMetadata': task.payload.get('image_metadata', {})
            }
            
        except Exception as e:
            logger.error(f"Failed to load raw event {task.payload.get('raw_event_id')}: {e}")
            return None
    
    async def _create_basic_enriched_event(self, raw_event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a basic enriched event when no advanced enrichment is available.
        
        Args:
            raw_event_data: Original raw event data
            
        Returns:
            Basic enriched event structure
        """
        extracted_data = raw_event_data.get('extractedData', [])
        original_event = extracted_data[0] if extracted_data else {}
        
        return {
            'id': str(uuid.uuid4()),
            'rawEventId': raw_event_data.get('id'),
            'eventName': original_event.get('eventName', 'Unknown Event'),
            'startDate': original_event.get('startDate', ''),
            'endDate': original_event.get('endDate'),
            'price': original_event.get('price', ''),
            'description': (original_event.get('description', '') or '')[:100],
            'venue': {
                'name': original_event.get('venue', ''),
                'address': '',
                'coordinates': {},
                'venueType': 'unknown',
                'capacity': None
            },
            'artists': [
                {'name': artist, 'genres': [], 'spotifyId': None, 'musicbrainzId': None, 
                 'socialMedia': {}, 'popularity': 0}
                for artist in original_event.get('artists', [])
            ],
            'speakers': [],
            'organizations': [],
            'teams': [],
            'tags': ['event'],
            'category': 'entertainment',
            'enrichmentMetadata': {
                'enrichedAt': datetime.now().isoformat(),
                'sources': [],
                'enrichmentAgent': self.agent_id,
                'cacheHits': 0,
                'enrichmentTime_ms': 0,
                'entitiesProcessed': 0,
                'successfulEnrichments': 0
            }
        }
    
    async def _store_enriched_event(self, raw_event_id: str, 
                                  enriched_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Store enriched event data in Firestore or local storage for testing.
        
        Args:
            raw_event_id: ID of the original raw event
            enriched_data: Enriched event data to store
            
        Returns:
            Storage result with success status and enriched event ID
        """
        try:
            if not enriched_data:
                return {'success': False, 'error': 'No enriched data to store'}
            
            enriched_id = enriched_data.get('id', str(uuid.uuid4()))
            
            # Store in Firestore if available, otherwise use local storage for testing
            if self.db:
                # Production: Store in Firestore
                doc_ref = self.db.collection('enriched_events').document(enriched_id)
                doc_ref.set(enriched_data)  # Firestore set() is synchronous, not async
                logger.info(f"Stored enriched event {enriched_id} in Firestore")
            else:
                # Testing: Store in local JSON files
                await self._store_enriched_event_locally(enriched_id, enriched_data, raw_event_id)
            
            return {
                'success': True,
                'enriched_id': enriched_id,
                'enriched_event': enriched_data,  # Include the actual enriched event data
                'error': None
            }
            
        except Exception as e:
            logger.error(f"Failed to store enriched event: {e}")
            return {
                'success': False,
                'enriched_id': None,
                'error': str(e)
            }
    
    async def _store_enriched_event_locally(self, enriched_id: str, enriched_data: Dict[str, Any], 
                                          raw_event_id: str) -> None:
        """
        Store enriched event data with raw data comparison in structured test outputs.
        
        Args:
            enriched_id: Unique ID for the enriched event
            enriched_data: Complete enriched event data
            raw_event_id: Original raw event ID for reference
        """
        # Create structured test output directory with run ID using standardized output
        import time
        import sys
        sys.path.append(str(Path(__file__).parent.parent.parent))
        from de_onderbuik.tests.utils.output_manager import create_test_run_dir
        
        storage_dir = create_test_run_dir("enrichment", enriched_id)
        run_id = storage_dir.name
        
        # Prepare data for JSON serialization
        serializable_enriched_data = self._make_json_serializable(enriched_data)
        
        # Get raw event data for comparison
        raw_event_data = await self._load_raw_event_for_comparison(raw_event_id)
        serializable_raw_data = self._make_json_serializable(raw_event_data) if raw_event_data else None
        
        # Add storage metadata with raw data comparison
        storage_metadata = {
            'enriched_event_id': enriched_id,
            'raw_event_id': raw_event_id,
            'stored_at': datetime.now().isoformat(),
            'storage_type': 'local_testing',
            'raw_event_data': serializable_raw_data,  # Include raw data for comparison
            'enriched_event': serializable_enriched_data,
            'comparison_summary': self._create_comparison_summary(raw_event_data, enriched_data)
        }
        
        # Write multiple files for comprehensive debugging
        files_written = []
        
        # 1. Raw event data
        raw_file = storage_dir / "raw_event.json"
        with open(raw_file, 'w', encoding='utf-8') as f:
            json.dump(serializable_raw_data, f, indent=2, ensure_ascii=False)
        files_written.append(raw_file)
        
        # 2. Enriched event data
        enriched_file = storage_dir / "enriched_event.json" 
        with open(enriched_file, 'w', encoding='utf-8') as f:
            json.dump(serializable_enriched_data, f, indent=2, ensure_ascii=False)
        files_written.append(enriched_file)
        
        # 3. Complete storage metadata (for backward compatibility)
        metadata_file = storage_dir / "complete_metadata.json"
        with open(metadata_file, 'w', encoding='utf-8') as f:
            json.dump(storage_metadata, f, indent=2, ensure_ascii=False)
        files_written.append(metadata_file)
        
        # 4. Processing logs and run information
        run_info = {
            'run_id': run_id,
            'enriched_event_id': enriched_id,
            'raw_event_id': raw_event_id,
            'timestamp': datetime.now().isoformat(),
            'storage_location': str(storage_dir),
            'files_created': [str(f.name) for f in files_written],
            'orchestrator_stats': getattr(self, '_orchestrator_stats', {}),
            'comparison_summary': storage_metadata['comparison_summary']
        }
        
        run_info_file = storage_dir / "run_info.json"
        with open(run_info_file, 'w', encoding='utf-8') as f:
            json.dump(run_info, f, indent=2, ensure_ascii=False)
        files_written.append(run_info_file)
        
        logger.info(f"Stored enriched event data in structured outputs at {storage_dir}")
        logger.info(f"Files created: {[f.name for f in files_written]}")
    
    async def _load_raw_event_for_comparison(self, raw_event_id: str) -> Optional[Dict[str, Any]]:
        """
        Load raw event data for comparison purposes.
        
        Args:
            raw_event_id: ID of the raw event to load
            
        Returns:
            Raw event data or None if not found
        """
        try:
            # For local testing, we'll use the current enrichment context
            # In production this would query Firestore
            return getattr(self, '_current_raw_data', None)
        except Exception as e:
            logger.warning(f"Could not load raw data for comparison: {e}")
            return None
    
    def _create_comparison_summary(self, raw_data: Optional[Dict], enriched_data: Dict) -> Dict[str, Any]:
        """
        Create a summary comparing raw and enriched data.
        
        Args:
            raw_data: Original raw event data
            enriched_data: Enriched event data
            
        Returns:
            Comparison summary
        """
        if not raw_data:
            return {'comparison_available': False, 'error': 'Raw data not available'}
        
        extracted_data = raw_data.get('extractedData', [])
        original_event = extracted_data[0] if extracted_data else {}
        
        return {
            'comparison_available': True,
            'original_artists_count': len(original_event.get('artists', [])),
            'enriched_artists_count': len(enriched_data.get('artists', [])),
            'original_venue_name': original_event.get('venue_name', ''),
            'enriched_venue_name': enriched_data.get('venue', {}).get('name', ''),
            'enrichment_sources_count': len(enriched_data.get('enrichmentMetadata', {}).get('sources', [])),
            'entities_processed': enriched_data.get('enrichmentMetadata', {}).get('entitiesProcessed', 0),
            'data_preserved': {
                'event_name': original_event.get('event_name') == enriched_data.get('eventName'),
                'date_time': original_event.get('date_time') == enriched_data.get('startDate'),
                'description': original_event.get('description') == enriched_data.get('description')
            }
        }
    
    def _make_json_serializable(self, data: Any) -> Any:
        """
        Convert data to JSON-serializable format.
        
        Args:
            data: Data to convert
            
        Returns:
            JSON-serializable version of the data
        """
        if isinstance(data, datetime):
            return data.isoformat()
        elif isinstance(data, dict):
            return {k: self._make_json_serializable(v) for k, v in data.items()}
        elif isinstance(data, (list, tuple)):
            return [self._make_json_serializable(item) for item in data]
        else:
            return data
    
    async def _update_raw_status(self, raw_event_id: str, status: str, 
                               enriched_id: Optional[str] = None) -> bool:
        """
        Update the processing status of the raw event.
        
        Args:
            raw_event_id: ID of the raw event to update
            status: New processing status
            enriched_id: Optional ID of the enriched event
            
        Returns:
            True if update was successful, False otherwise
        """
        try:
            # Simulate updating Firestore (would use actual Firestore client)
            logger.info(f"Updating raw event {raw_event_id} status to {status}")
            if enriched_id:
                logger.info(f"Linking to enriched event {enriched_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to update raw event status: {e}")
            return False
    
    def get_orchestrator_stats(self) -> Dict[str, Any]:
        """
        Get orchestrator statistics.
        
        Returns:
            Dictionary containing orchestrator performance metrics
        """
        total_enrichments = self._orchestrator_stats['total_enrichments']
        
        return {
            'orchestrator_stats': self._orchestrator_stats.copy(),
            'success_rate': (
                self._orchestrator_stats['successful_enrichments'] / max(1, total_enrichments)
            ),
            'average_entities_per_enrichment': (
                self._orchestrator_stats['entities_processed'] / max(1, total_enrichments)
            )
        }
    
    def _structure_venue_data(self, venue_enrichments: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Structure venue data from enrichments."""
        if not venue_enrichments:
            return {
                'name': '',
                'address': '',
                'coordinates': {},
                'venueType': 'unknown',
                'capacity': None
            }
        
        # Use the first (highest confidence) venue
        venue = venue_enrichments[0]
        enriched_data = venue.get('enriched_data', {}).get('synthesized_data', {})
        
        return {
            'name': venue.get('name', ''),
            'address': enriched_data.get('address', ''),
            'coordinates': enriched_data.get('coordinates', {}),
            'venueType': enriched_data.get('venue_type', 'unknown'),
            'capacity': enriched_data.get('capacity'),
            'website': enriched_data.get('website', ''),
            'phone': enriched_data.get('phone', ''),
            'enrichment_confidence': venue.get('confidence', 0.0)
        }
    
    def _structure_artist_data(self, artist_enrichments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Structure artist data from enrichments with Phase 0 compliant format."""
        structured_artists = []
        
        for artist in artist_enrichments:
            enriched_data = artist.get('enriched_data', {}).get('synthesized_data', {})
            
            # Create meaningful enriched artist data per Phase 0 spec
            structured_artist = {
                'name': artist.get('name', ''),
                'genres': enriched_data.get('genres', []) if enriched_data.get('genres') else [],
                'spotifyId': enriched_data.get('spotify_id') or enriched_data.get('spotify'),
                'musicbrainzId': enriched_data.get('musicbrainz_id') or enriched_data.get('musicbrainz'),
                'socialMedia': enriched_data.get('social_media', {}),
                'popularity': enriched_data.get('popularity', 0),
                'biography': enriched_data.get('biography', ''),
                'country': enriched_data.get('country'),
                'active_years': enriched_data.get('active_years'),
                'record_labels': enriched_data.get('record_labels', []) if enriched_data.get('record_labels') else [],
                'notable_works': enriched_data.get('notable_works', []) if enriched_data.get('notable_works') else [],
                'website': enriched_data.get('website'),
                'enrichment_confidence': artist.get('confidence', 0.0),
                'enrichment_timestamp': artist.get('enrichment_timestamp'),
                'enrichment_sources': artist.get('search_data', {}).get('sources', [])
            }
            
            structured_artists.append(structured_artist)
        
        return structured_artists
    
    def _create_music_fields(self, artists_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Create flattened music-specific fields per Phase 0 spec."""
        music_fields = {
            'artist_count': len(artists_data),
            'all_artist_names': ','.join([artist.get('name', '') for artist in artists_data]),
        }
        
        # Collect all unique genres
        all_genres = set()
        for artist in artists_data:
            genres = artist.get('genres', []) or []
            all_genres.update(genres)
        music_fields['all_genres'] = ','.join(sorted(all_genres))
        
        # Flatten individual artists (up to 10 per Phase 0 spec)
        for i, artist in enumerate(artists_data[:10], 1):
            music_fields[f'artist_{i}_name'] = artist.get('name', '')
            genres = artist.get('genres', []) or []
            music_fields[f'artist_{i}_genres'] = ','.join(genres) if genres else None
            music_fields[f'artist_{i}_spotify_id'] = artist.get('spotifyId')
            music_fields[f'artist_{i}_musicbrainz_id'] = artist.get('musicbrainzId')
            music_fields[f'artist_{i}_popularity'] = artist.get('popularity', 0)
            music_fields[f'artist_{i}_country'] = artist.get('country')
            music_fields[f'artist_{i}_biography'] = (artist.get('biography', '') or '')[:200]  # Truncate
            
        return music_fields
    
    def _create_sports_fields(self, enriched_entities: Dict[str, Any]) -> Dict[str, Any]:
        """Create flattened sports-specific fields per Phase 0 spec."""
        return {
            'sport': 'Unknown Sport',
            'league': None,
            'home_team_name': 'Team A',
            'away_team_name': 'Team B',
            'participant_count': 2,
            'all_participant_names': 'Team A, Team B'
        }
    
    def _create_conference_fields(self, enriched_entities: Dict[str, Any]) -> Dict[str, Any]:
        """Create flattened conference-specific fields per Phase 0 spec."""
        speakers = enriched_entities.get('speakers', [])
        return {
            'conference_topic': 'Unknown Topic',
            'speaker_count': len(speakers),
            'all_speaker_names': ','.join([s.get('name', '') for s in speakers]),
            'speaker_1_name': speakers[0].get('name', '') if speakers else None,
            'speaker_1_affiliation': speakers[0].get('affiliation', '') if speakers else None,
            'speaker_1_talk_title': speakers[0].get('talk_title', '') if speakers else None
        }
    
    def _extract_price_amount(self, price_string: str) -> Optional[float]:
        """Extract numeric price amount from price string."""
        if not price_string or price_string.lower() in ['free', 'gratis', 'entry fee applies']:
            return None
        
        import re
        # Look for euro amounts like €15, €12.50, 15€, etc.
        euro_match = re.search(r'€?(\d+(?:[.,]\d{2})?)', price_string)
        if euro_match:
            return float(euro_match.group(1).replace(',', '.'))
        return None
    
    def _determine_price_type(self, price_string: str) -> str:
        """Determine price type from price string."""
        if not price_string:
            return 'unknown'
        
        price_lower = price_string.lower()
        if any(word in price_lower for word in ['free', 'gratis']):
            return 'free'
        elif 'from' in price_lower or 'vanaf' in price_lower:
            return 'from'
        elif any(char.isdigit() for char in price_string):
            return 'fixed'
        else:
            return 'unknown'
    
    def _extract_tags(self, original_event: Dict[str, Any], 
                     enriched_entities: Dict[str, Any]) -> List[str]:
        """Extract tags from original event and enriched entities."""
        tags = ['event']
        
        # Add genre tags from artists
        for artist in enriched_entities.get('artists', []):
            genres = artist.get('enriched_data', {}).get('synthesized_data', {}).get('genres', [])
            tags.extend(genres)
        
        # Add venue type tag
        venues = enriched_entities.get('venues', [])
        if venues:
            venue_type = venues[0].get('enriched_data', {}).get('synthesized_data', {}).get('venue_type')
            if venue_type:
                tags.append(venue_type)
        
        # Remove duplicates and return
        return list(set(tags))
    
    def _determine_category(self, original_event: Dict[str, Any], 
                          enriched_entities: Dict[str, Any]) -> str:
        """Determine event category from enriched data."""
        # If event has artists, it's music per Phase 0 spec
        if original_event.get('artists') or enriched_entities.get('artists'):
            return 'music'
            
        # Check description for other categories  
        description = (original_event.get('description', '') or '').lower()
        event_name = (original_event.get('event_name', '') or '').lower()
        
        if any(word in description + ' ' + event_name for word in ['conference', 'talk', 'workshop', 'seminar']):
            return 'conference'
        elif any(word in description + ' ' + event_name for word in ['sport', 'game', 'match', 'tournament']):
            return 'sports'
        else:
            return 'music'  # Default to music for events with artists
    
    def _extract_sources(self, enriched_entities: Dict[str, Any]) -> List[str]:
        """Extract information sources from enriched entities."""
        sources = []
        
        for entity_type in ['venues', 'artists']:
            for entity in enriched_entities.get(entity_type, []):
                search_results = entity.get('search_data', {}).get('results', [])
                for result in search_results:
                    url = result.get('url', '')
                    if url and url not in sources:
                        sources.append(url)
        
        return sources
    
    def reset_orchestrator_stats(self) -> None:
        """Reset orchestrator statistics."""
        self._orchestrator_stats = {
            'total_enrichments': 0,
            'successful_enrichments': 0,
            'failed_enrichments': 0,
            'entities_processed': 0,
            'venues_enriched': 0,
            'artists_enriched': 0,
            'search_operations': 0,
            'synthesis_operations': 0
        }
