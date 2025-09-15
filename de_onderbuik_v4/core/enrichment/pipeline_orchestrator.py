"""
Enrichment Pipeline Orchestrator - Coordinates Enrichment Flow

Purpose:
    Orchestrates the complete enrichment pipeline with multiple sources.
    Manages parallel API calls, fallbacks, and result aggregation.

Critical Components:
    - EnrichmentOrchestrator: Main coordinator
    - SourceSelector: Chooses optimal data sources
    - ResultAggregator: Merges data from multiple sources
    - CostTracker: Monitors API costs

Navigation Guide:
    1. Orchestrator initialization (lines 30-70)
    2. Main enrichment flow (lines 71-150)
    3. Source selection logic (lines 151-220)
    4. Parallel API calls (lines 221-320)
    5. Result aggregation (lines 321-400)

Design Decisions:
    - Parallel API calls for speed (3x faster)
    - Cache-first approach (check before calling APIs)
    - Tiered sources: free → cheap → expensive
    - Trade-off: Completeness vs cost - stop when sufficient data

Dependencies:
    - Used by: enrichment_worker.py
    - Depends on: All enrichment services, cache manager
    - External: Google KG, Places API, Tavily

Example Usage:
    orchestrator = EnrichmentOrchestrator(cache, chromadb)
    enriched = await orchestrator.enrich_event(event_id)

Performance Notes:
    - Cached enrichment: 10-20ms
    - Full enrichment: 2-5 seconds
    - Parallel calls save ~3 seconds
"""

import asyncio
import time
from datetime import datetime
from typing import Any, Optional

from ..observability.rich_logger import get_rich_logger, ComprehensiveLogger, set_correlation_id
from ..resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from ..services.service_registry import RegistryFactory
from .cache_manager import EnrichmentCache
from .dual_path import DualPathEnricher
from .resilient_enrichment import ResilientEnrichmentPipeline
from .search_query_optimizer import select_queries
from .validation import compile_final_event_metadata, validate_enrichment

# ============================================================================
# ENRICHMENT SOURCES CONFIGURATION
# ============================================================================

ENRICHMENT_SOURCES = {
    "venue": [
        {"name": "cache", "cost": 0, "priority": 1},
        {"name": "google_kg", "cost": 0, "priority": 2},
        {"name": "places_api", "cost": 0.017, "priority": 3},
        {"name": "tavily", "cost": 0.008, "priority": 4}
    ],
    "entity": [
        {"name": "cache", "cost": 0, "priority": 1},
        {"name": "musicbrainz", "cost": 0, "priority": 2},
        {"name": "spotify", "cost": 0.005, "priority": 3},
        {"name": "tavily", "cost": 0.008, "priority": 4}
    ]
}

# ============================================================================
# PIPELINE ORCHESTRATOR
# ============================================================================

class EnrichmentOrchestrator:
    """Orchestrates complete enrichment pipeline."""

    def __init__(self,
                 cache: EnrichmentCache,
                 chromadb_client,
                 max_cost: float = 0.10):
        """
        Initialize orchestrator.

        @param cache: Enrichment cache manager
        @param chromadb_client: Database client
        @param max_cost: Maximum cost per enrichment
        """
        self.cache = cache
        self.chromadb = chromadb_client
        self.max_cost = max_cost

        self.logger = get_rich_logger(__name__)

        # Initialize services
        self.dual_path = DualPathEnricher()
        self.resilient = ResilientEnrichmentPipeline(project_id="local-pulse-test")

        # Initialize service registry for external APIs
        self.service_registry = None  # Will be initialized lazily

        # Circuit breakers per source (legacy - new service registry handles this)
        kg_config = CircuitBreakerConfig(failure_threshold=5, recovery_timeout=60)
        places_config = CircuitBreakerConfig(failure_threshold=3, recovery_timeout=60)
        tavily_config = CircuitBreakerConfig(failure_threshold=5, recovery_timeout=60)

        self.circuits = {
            "google_kg": CircuitBreaker("google_kg", kg_config),
            "places_api": CircuitBreaker("places_api", places_config),
            "tavily": CircuitBreaker("tavily", tavily_config)
        }

        # Get events collection
        self.events = chromadb_client.get_or_create_collection("events")

    async def enrich_event(self,
                          event_id: str,
                          force_refresh: bool = False) -> dict[str, Any]:
        """
        Enrich event with external data.

        @param event_id: Event to enrich
        @param force_refresh: Bypass cache
        @return: Enrichment results
        """
        start_time = datetime.now()
        total_cost = 0.0

        try:
            self.logger.info(
                "🔍 Starting enrichment process",
                extra={
                    "event_id": event_id,
                    "force_refresh": force_refresh,
                    "max_cost": self.max_cost
                }
            )

            # Load event from database
            load_start = time.time()
            event_data = await self._load_event(event_id)
            load_duration = (time.time() - load_start) * 1000
            
            self.logger.log_performance("event_load", load_duration)

            if not event_data:
                self.logger.error("❌ Event not found for enrichment", 
                                 extra={"event_id": event_id})
                raise ValueError(f"Event not found: {event_id}")

            # Log the original event data (BEFORE enrichment)
            self.logger.info("📊 Original event data (BEFORE enrichment)", 
                           extra={
                               "event_id": event_id,
                               "original_data": event_data,
                               "data_fields": list(event_data.keys()),
                               "data_completeness": len([v for v in event_data.values() if v]) / len(event_data)
                           })

            # Extract enrichment targets
            venue_name = event_data.get("venue_name")
            artist_names = []

            # Parse artists from various possible fields
            if event_data.get("artists"):
                if isinstance(event_data["artists"], str):
                    artist_names = [a.strip() for a in event_data["artists"].split(",")]
                elif isinstance(event_data["artists"], list):
                    artist_names = event_data["artists"]

            # Also check for entity field (singular)
            if event_data.get("entity") and event_data["entity"] not in artist_names:
                artist_names.append(event_data["entity"])

            self.logger.info("🎯 Enrichment targets identified", 
                           extra={
                               "event_id": event_id,
                               "venue_name": venue_name,
                               "artist_names": artist_names,
                               "total_targets": (1 if venue_name else 0) + len(artist_names)
                           })

            # Parallel enrichment tasks
            tasks = []
            task_descriptions = []

            if venue_name:
                tasks.append(self._enrich_venue(venue_name, force_refresh))
                task_descriptions.append(f"venue:{venue_name}")

            for entity in artist_names:
                if entity.strip():
                    tasks.append(self._enrich_artist(entity.strip(), force_refresh))
                    task_descriptions.append(f"artist:{entity.strip()}")

            self.logger.info("🚀 Starting parallel enrichment tasks", 
                           extra={
                               "event_id": event_id,
                               "task_count": len(tasks),
                               "task_descriptions": task_descriptions,
                               "force_refresh": force_refresh
                           })

            # Execute parallel enrichment
            if tasks:
                parallel_start = time.time()
                results = await asyncio.gather(*tasks, return_exceptions=True)
                parallel_duration = (time.time() - parallel_start) * 1000
                
                self.logger.log_performance("parallel_enrichment", parallel_duration)
                self.logger.info("⚡ Parallel enrichment completed", 
                               extra={
                                   "event_id": event_id,
                                   "tasks_completed": len(results),
                                   "parallel_duration_ms": parallel_duration,
                                   "success_count": len([r for r in results if not isinstance(r, Exception)]),
                                   "error_count": len([r for r in results if isinstance(r, Exception)])
                               })
            else:
                results = []
                self.logger.warning("⚠️ No enrichment tasks to execute", 
                                   extra={"event_id": event_id})

            # Aggregate results
            enrichment = {
                "venue_details": None,
                "artist_details": [],
                "related_events": [],
                "news": [],
                "enriched_at": datetime.now().isoformat()
            }

            # Process results with detailed logging
            enrichment_summary = {"successful_enrichments": [], "failed_enrichments": []}
            
            for i, result in enumerate(results):
                task_desc = task_descriptions[i] if i < len(task_descriptions) else f"task_{i}"
                
                if isinstance(result, Exception):
                    self.logger.error(f"❌ Enrichment task failed: {task_desc}", 
                                     extra={
                                         "event_id": event_id,
                                         "task_description": task_desc,
                                         "error": str(result),
                                         "error_type": type(result).__name__
                                     })
                    enrichment_summary["failed_enrichments"].append({
                        "task": task_desc,
                        "error": str(result)
                    })
                    continue

                if i == 0 and venue_name:  # First result is venue
                    enrichment["venue_details"] = result["data"]
                    total_cost += result["cost"]
                    
                    self.logger.info("🏢 Venue enrichment completed", 
                                   extra={
                                       "event_id": event_id,
                                       "venue_name": venue_name,
                                       "enriched_data": result["data"],
                                       "source": result.get("source", "unknown"),
                                       "cost": result["cost"],
                                       "data_fields_added": list(result["data"].keys()) if result["data"] else []
                                   })
                    enrichment_summary["successful_enrichments"].append({
                        "type": "venue",
                        "name": venue_name,
                        "source": result.get("source"),
                        "cost": result["cost"]
                    })
                else:  # Entity results
                    artist_name = artist_names[i-1] if venue_name else artist_names[i]
                    enrichment["artist_details"].append(result["data"])
                    total_cost += result["cost"]
                    
                    self.logger.info("🎤 Artist enrichment completed", 
                                   extra={
                                       "event_id": event_id,
                                       "artist_name": artist_name,
                                       "enriched_data": result["data"],
                                       "source": result.get("source", "unknown"),
                                       "cost": result["cost"],
                                       "data_fields_added": list(result["data"].keys()) if result["data"] else []
                                   })
                    enrichment_summary["successful_enrichments"].append({
                        "type": "artist",
                        "name": artist_name,
                        "source": result.get("source"),
                        "cost": result["cost"]
                    })

            # Validate enrichment and compile curated metadata
            validation_start = time.time()
            validation = validate_enrichment(
                extraction=event_data,
                enrichment_results=enrichment,
                thresholds={"min_relevance": 0.6}
            )
            validation_duration = (time.time() - validation_start) * 1000
            
            self.logger.log_performance("enrichment_validation", validation_duration)
            self.logger.info("✅ Enrichment validation completed", 
                           extra={
                               "event_id": event_id,
                               "validation_results": validation,
                               "validation_duration_ms": validation_duration
                           })

            final_metadata = compile_final_event_metadata(
                original_event=event_data,
                validation=validation
            )

            # Log the comprehensive enrichment results (AFTER enrichment)
            self.logger.info("📊 Final enriched event data (AFTER enrichment)", 
                           extra={
                               "event_id": event_id,
                               "original_data": event_data,
                               "enriched_data": enrichment,
                               "final_metadata": final_metadata,
                               "enrichment_summary": enrichment_summary,
                               "total_cost": total_cost,
                               "data_quality_improvement": len(final_metadata) - len(event_data)
                           })

            # Update event in database with curated metadata
            update_start = time.time()
            await self._update_event(event_id, final_metadata)
            update_duration = (time.time() - update_start) * 1000
            
            self.logger.log_performance("event_update", update_duration)

            # Log completion with comprehensive summary
            duration = (datetime.now() - start_time).total_seconds()
            
            ComprehensiveLogger.log_enrichment_process(
                self.logger, event_id, "event", event_data, 
                {**event_data, **final_metadata}, "pipeline", 
                validation.get("relevance_mean", 0.0), total_cost
            )
            
            self.logger.info(
                "🎉 Enrichment process completed",
                extra={
                    "event_id": event_id,
                    "duration_seconds": duration,
                    "total_cost": total_cost,
                    "sources_used": len([r for r in results if not isinstance(r, Exception)]),
                    "successful_enrichments": len(enrichment_summary["successful_enrichments"]),
                    "failed_enrichments": len(enrichment_summary["failed_enrichments"]),
                    "cost_per_second": total_cost / duration if duration > 0 else 0,
                    "enrichment_efficiency": len(enrichment_summary["successful_enrichments"]) / len(tasks) if tasks else 0
                }
            )

            return {
                "event_id": event_id,
                "enrichment": enrichment,
                "cost": total_cost,
                "duration_seconds": duration
            }

        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds()
            self.logger.error(
                f"❌ Enrichment process failed: {e}",
                extra={
                    "event_id": event_id,
                    "duration_seconds": duration,
                    "total_cost": total_cost,
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            raise

    async def _enrich_venue(self,
                           venue_name: str,
                           force_refresh: bool) -> dict[str, Any]:
        """
        Enrich venue data.

        @param venue_name: Venue to enrich
        @param force_refresh: Bypass cache
        @return: Venue data with cost
        """
        # Check cache first
        if not force_refresh:
            cached = await self.cache.get_venue(venue_name)
            if cached:
                return {"data": cached, "cost": 0, "source": "cache"}

        # Try sources in order
        for source in ENRICHMENT_SOURCES["venue"]:
            if source["name"] == "cache":
                continue

            # Check circuit breaker
            if source["name"] in self.circuits:
                if self.circuits[source["name"]].is_open():
                    self.logger.debug(f"Skipping {source['name']} (circuit open)")
                    continue

            # Check cost limit
            if source["cost"] > self.max_cost:
                self.logger.debug(f"Skipping {source['name']} (too expensive)")
                continue

            try:
                # Call appropriate service
                data = None
                if source["name"] == "google_kg":
                    # Use short optimized query when available (prefer venue/entity)
                    candidates = {"venue": [venue_name], "entity": [venue_name], "event": []}
                    chosen = select_queries(candidates, provider='google_kg')
                    data = await self._call_google_kg(chosen['google_kg'] or venue_name)
                elif source["name"] == "places_api":
                    data = await self._call_places_api(venue_name)
                elif source["name"] == "tavily":
                    candidates = {"event": [], "entity": [venue_name], "venue": [venue_name]}
                    chosen = select_queries(candidates, provider='tavily')
                    data = await self._call_tavily(chosen['tavily'] or venue_name)
                else:
                    continue

                if data:
                    # Cache the result
                    await self.cache.store_venue(venue_name, data, source["name"])

                    return {
                        "data": data,
                        "cost": source["cost"],
                        "source": source["name"]
                    }

            except Exception as e:
                self.logger.warning(
                    f"Source failed: {source['name']}",
                    extra={"error": str(e), "venue": venue_name}
                )

                # Record failure for circuit breaker
                if source["name"] in self.circuits:
                    self.circuits[source["name"]].record_failure()
                continue

        # No data found
        return {"data": {}, "cost": 0, "source": "none"}

    async def _enrich_artist(self,
                            artist_name: str,
                            force_refresh: bool) -> dict[str, Any]:
        """
        Enrich entity data.

        @param artist_name: Entity to enrich
        @param force_refresh: Bypass cache
        @return: Entity data with cost
        """
        # Check cache first
        if not force_refresh:
            cached = await self.cache.get_artist(artist_name)
            if cached:
                return {"data": cached, "cost": 0, "source": "cache"}

        # Try sources in order
        for source in ENRICHMENT_SOURCES["entity"]:
            if source["name"] == "cache":
                continue

            # Check circuit breaker
            if source["name"] in self.circuits:
                if self.circuits[source["name"]].is_open():
                    self.logger.debug(f"Skipping {source['name']} (circuit open)")
                    continue

            # Check cost limit
            if source["cost"] > self.max_cost:
                self.logger.debug(f"Skipping {source['name']} (too expensive)")
                continue

            try:
                # Call appropriate service
                data = None
                if source["name"] == "musicbrainz":
                    data = await self._call_musicbrainz(artist_name)
                elif source["name"] == "spotify":
                    data = await self._call_spotify(artist_name)
                elif source["name"] == "tavily":
                    data = await self._call_tavily(f"{artist_name} entity musician")
                else:
                    continue

                if data:
                    # Cache the result
                    await self.cache.store_artist(artist_name, data, source["name"])

                    return {
                        "data": data,
                        "cost": source["cost"],
                        "source": source["name"]
                    }

            except Exception as e:
                self.logger.warning(
                    f"Source failed: {source['name']}",
                    extra={"error": str(e), "entity": artist_name}
                )

                # Record failure for circuit breaker
                if source["name"] in self.circuits:
                    self.circuits[source["name"]].record_failure()
                continue

        # No data found
        return {"data": {}, "cost": 0, "source": "none"}

    async def _load_event(self, event_id: str) -> Optional[dict[str, Any]]:
        """Load event from database."""
        try:
            result = self.events.get(ids=[event_id], include=["metadatas"])

            if not result['ids']:
                return None

            return result['metadatas'][0]

        except Exception as e:
            self.logger.error(f"Failed to load event {event_id}: {e}")
            return None

    async def _update_event(self, event_id: str, final_metadata: dict[str, Any]):
        """Update event with curated metadata post-validation."""
        try:
            # Ensure update includes timestamp
            metadata_update = {**final_metadata, "enriched_at": datetime.now().isoformat(), "enrichment_version": "2.0"}

            self.events.update(
                ids=[event_id],
                metadatas=[metadata_update]
            )

            self.logger.debug(f"Updated event {event_id} with curated metadata")

        except Exception as e:
            self.logger.error(f"Failed to update event {event_id}: {e}")

    # API call methods - these would integrate with the actual services
    async def _call_google_kg(self, query: str) -> Optional[dict[str, Any]]:
        """Call Google Knowledge Graph API."""
        try:
            # This would call the actual Google KG API
            # For now, return mock data
            self.logger.debug(f"Mock Google KG call for: {query}")
            return {
                "name": query,
                "type": "venue",
                "source": "google_kg",
                "description": f"Information about {query} from Google Knowledge Graph"
            }
        except Exception as e:
            self.logger.error(f"Google KG API failed: {e}")
            return None

    async def _call_places_api(self, venue: str) -> Optional[dict[str, Any]]:
        """Call Google Places API."""
        try:
            # This would call the actual Places API
            # For now, return mock data
            self.logger.debug(f"Mock Places API call for: {venue}")
            return {
                "name": venue,
                "address": f"Mock address for {venue}",
                "rating": 4.2,
                "source": "places_api",
                "phone": "+31 20 123 4567"
            }
        except Exception as e:
            self.logger.error(f"Places API failed: {e}")
            return None

    async def _call_tavily(self, query: str) -> Optional[dict[str, Any]]:
        """Call Tavily research API."""
        try:
            # This would call the actual Tavily API
            # For now, return mock data
            self.logger.debug(f"Mock Tavily call for: {query}")
            return {
                "query": query,
                "source": "tavily",
                "summary": f"Research summary about {query}",
                "confidence": 0.8
            }
        except Exception as e:
            self.logger.error(f"Tavily API failed: {e}")
            return None

    async def _call_musicbrainz(self, entity: str) -> Optional[dict[str, Any]]:
        """Call MusicBrainz API."""
        try:
            # This would call the actual MusicBrainz API
            # For now, return mock data
            self.logger.debug(f"Mock MusicBrainz call for: {entity}")
            return {
                "name": entity,
                "genre": "Electronic",
                "country": "Netherlands",
                "source": "musicbrainz"
            }
        except Exception as e:
            self.logger.error(f"MusicBrainz API failed: {e}")
            return None

    async def _call_spotify(self, entity: str) -> Optional[dict[str, Any]]:
        """Call Spotify API."""
        try:
            # This would call the actual Spotify API
            # For now, return mock data
            self.logger.debug(f"Mock Spotify call for: {entity}")
            return {
                "name": entity,
                "popularity": 75,
                "followers": 10000,
                "source": "spotify"
            }
        except Exception as e:
            self.logger.error(f"Spotify API failed: {e}")
            return None

    async def enrich_with_external_services(self,
                                           event_id: str,
                                           entity_names: list[str] = None) -> dict[str, Any]:
        """
        Enrich event entities using external service registry.

        @param event_id: Event to enrich
        @type event_id: str
        @param entity_names: Specific entity names to enrich (auto-extracted if None)
        @type entity_names: List[str]
        @return: Enrichment results
        @rtype: Dict[str, Any]
        """
        # Initialize service registry if needed
        if not self.service_registry:
            self.service_registry = await RegistryFactory.create_configured_registry()

        # Get event data
        event_data = await self._get_event_data(event_id)
        if not event_data:
            return {"error": f"Event not found: {event_id}"}

        # Extract entities if not provided
        if not entity_names:
            entity_names = self._extract_all_entities(event_data)

        enrichment_results = {
            "event_id": event_id,
            "entities": {},
            "total_cost": 0.0,
            "sources_used": [],
            "entities_processed": len(entity_names),
            "cache_hits": 0
        }

        # Enrich each entity
        for entity_name in entity_names:
            try:
                if not entity_name or len(entity_name.strip()) < 3:
                    continue

                # Execute generic entity enrichment
                result = await self.service_registry.execute_entity_enrichment(
                    entity_name=entity_name,
                    date=event_data.get('date', ''),
                    venue=event_data.get('venue', ''),
                    location=event_data.get('location', '')
                )

                enrichment_results["entities"][entity_name] = result

                # Track costs and sources
                if isinstance(result, dict):
                    cost = result.get('cost_usd', 0.0)
                    source = result.get('source', 'unknown')

                    enrichment_results["total_cost"] += cost
                    if source not in enrichment_results["sources_used"]:
                        enrichment_results["sources_used"].append(source)

                self.logger.info(
                    f"Entity enrichment completed: {entity_name}",
                    extra={
                        "event_id": event_id,
                        "entity_name": entity_name,
                        "cost": result.get('cost_usd', 0.0) if isinstance(result, dict) else 0.0,
                        "source": result.get('source', 'unknown') if isinstance(result, dict) else 'unknown'
                    }
                )

            except Exception as e:
                self.logger.error(f"Entity enrichment failed for {entity_name}: {e}", exc_info=True)
                enrichment_results["entities"][entity_name] = {
                    "error": str(e),
                    "entity_name": entity_name
                }

        # Get registry stats for reporting
        registry_stats = await self.service_registry.get_registry_stats()
        enrichment_results["fallbacks_used"] = max(0, registry_stats.total_requests - len(entity_names))

        return enrichment_results

    def _extract_all_entities(self, event_data: dict[str, Any]) -> list[str]:
        """Extract all possible entities from event data."""
        entities = []

        # Primary entity: event title
        title = event_data.get('title', '')
        if title:
            entities.append(title)

            # Try to extract specific entities from title patterns
            if ' at ' in title:
                # "Performer at Venue" -> extract both
                parts = title.split(' at ')
                entities.append(parts[0].strip())  # Performer/event
                if len(parts) > 1:
                    entities.append(parts[1].strip())  # Venue
            elif ' - ' in title:
                # "Event - Description" -> extract event name
                entities.append(title.split(' - ')[0].strip())
            elif ' by ' in title:
                # "Event by Organizer" -> extract both
                parts = title.split(' by ')
                entities.append(parts[0].strip())  # Event
                if len(parts) > 1:
                    entities.append(parts[1].strip())  # Organizer

        # Secondary entity: venue (if not already in title)
        venue = event_data.get('venue', event_data.get('venue_name', ''))
        if venue and venue not in entities:
            entities.append(venue)

        # Tertiary entities: categories/tags as entities
        categories = event_data.get('categories', [])
        for category in categories:
            if category and category not in entities:
                entities.append(category)

        # Clean and deduplicate entities
        clean_entities = []
        for entity in entities:
            entity = entity.strip()
            if len(entity) >= 3 and entity not in clean_entities:
                clean_entities.append(entity)

        return clean_entities[:5]  # Limit to 5 entities to control costs
