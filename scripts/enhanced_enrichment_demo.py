#!/usr/bin/env python3
"""
Enhanced Database-First Enrichment Demo with Full Business Logic

Purpose:
    Demonstrates the enhanced database-first enrichment that preserves ALL
    existing business logic while adding database-first caching:
    
    ✅ Smart search queries: entity_name + entity_type + location
    ✅ Musical entity filtering for Spotify (is_musical=true) 
    ✅ Location-aware enhancement (Utrecht/Amsterdam/Rotterdam/Netherlands)
    ✅ Context-aware enrichment with vision and poster text
    ✅ Comprehensive summarization and formatting
    ✅ Database-first caching for performance

Usage:
    poetry run python scripts/enhanced_enrichment_demo.py [--entities ENTITY1,ENTITY2] [--location CITY] [--musical ENTITY1,ENTITY2]

Examples:
    # Test with musical entities and location context
    poetry run python scripts/enhanced_enrichment_demo.py --entities "Radiohead,Ziggo Dome" --location "Amsterdam" --musical "Radiohead"
    
    # Test location-aware search enhancement
    poetry run python scripts/enhanced_enrichment_demo.py --entities "Paradiso,De School" --location "Utrecht" 
    
    # Test from database with full context
    poetry run python scripts/enhanced_enrichment_demo.py --from-database --limit 5
"""

import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from de_onderbuik.enrichment.enhanced_database_first_enricher import (
    EnhancedEntityEnricher,
    ContextAwareEnrichmentResult,
    EnhancedEnrichmentStats,
    enrich_entities_with_full_business_logic
)
from de_onderbuik.enrichment.contracts import EntityData, EnrichmentConfig
from de_onderbuik.core.database import close_database_pool

# Setup logging
import os
log_level = getattr(logging, os.getenv('LOGLEVEL', 'INFO').upper())
logging.basicConfig(
    level=log_level,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

def create_available_providers():
    """Create list of available enrichment providers (same as before)."""
    providers = []
    
    # Spotify provider
    try:
        from de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
        from de_onderbuik.enrichment.providers import SpotifyEnrichmentProvider
        
        spotify_extractor = SpotifyExtractor()
        spotify_provider = SpotifyEnrichmentProvider(spotify_extractor)
        if spotify_provider.is_available():
            providers.append(spotify_provider)
            logger.info("✅ Spotify provider available")
        else:
            logger.warning("⚠️ Spotify provider not configured")
    except Exception as e:
        logger.warning(f"❌ Spotify provider initialization failed: {e}")
    
    # Google Places provider
    try:
        from de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor
        from de_onderbuik.enrichment.providers import GooglePlacesEnrichmentProvider
        from de_onderbuik.core.openrouter import OpenRouterClient
        
        places_extractor = GooglePlacesExtractor()
        openrouter_client = OpenRouterClient()
        places_provider = GooglePlacesEnrichmentProvider(places_extractor, openrouter_client)
        
        if places_provider.is_available():
            providers.append(places_provider)
            logger.info("✅ Google Places provider available")
        else:
            logger.warning("⚠️ Google Places provider not configured")
    except Exception as e:
        logger.warning(f"❌ Google Places provider initialization failed: {e}")
    
    # Remove Google Knowledge Graph provider (expensive, not needed for cost-optimized pipeline)
    
    # Social Media provider (Google CSE)
    try:
        from de_onderbuik.extractors.google_custom_search_extractor import GoogleCustomSearchExtractor
        from de_onderbuik.enrichment.providers import GoogleCSESocialMediaEnrichmentProvider
        
        cse_extractor = GoogleCustomSearchExtractor()
        cse_provider = GoogleCSESocialMediaEnrichmentProvider(cse_extractor)
        if cse_provider.is_available():
            providers.append(cse_provider)
            logger.info("✅ Social Media (Google CSE) provider available")
        else:
            logger.warning("⚠️ Social Media provider not configured")
    except Exception as e:
        logger.warning(f"❌ Social Media provider initialization failed: {e}")
    
    logger.info(f"Initialized {len(providers)} enrichment providers")
    return providers

def create_mock_context(location: str = "Netherlands", entities_list: list = None, musical_entities: list = None):
    """Create mock event context and seed entities for testing business logic."""
    
    # Create event context with location
    event_context = {
        "location": location,
        "events": [{
            "title": "Test Event",
            "location": f"Test Venue, {location}",
            "performers": entities_list or []
        }]
    }
    
    # Create seed entities with is_musical flags
    seed_entities = []
    if entities_list:
        for entity_name in entities_list:
            is_musical = entity_name in (musical_entities or [])
            seed_entities.append({
                "name": entity_name,
                "entity_type": "artist" if is_musical else "venue",
                "confidence": 0.9,
                "insights": f"Test insights for {entity_name}",
                "is_musical": is_musical
            })
    
    return event_context, seed_entities

def print_business_logic_results(
    formatted_summary: str, 
    results: list[ContextAwareEnrichmentResult], 
    stats: EnhancedEnrichmentStats
):
    """Print enhanced results showing business logic application."""
    
    print("\n" + "="*80)
    print("🎯 ENHANCED ENRICHMENT RESULTS WITH BUSINESS LOGIC")
    print("="*80)
    
    if not results:
        print("❌ No enrichment results to display")
        return
    
    # Group results by entity
    entity_results = {}
    for result in results:
        if result.entity_name not in entity_results:
            entity_results[result.entity_name] = []
        entity_results[result.entity_name].append(result)
    
    for entity_name, entity_results_list in entity_results.items():
        first_result = entity_results_list[0]
        print(f"\n🎭 ENTITY: {entity_name}")
        print("-" * 60)
        print(f"   🏷️  Type: {first_result.entity_type}")
        print(f"   🎵 Musical: {'Yes' if first_result.is_musical else 'No'}")
        print(f"   📍 Location Context: {first_result.location_context}")
        print(f"   🔍 Smart Query: {first_result.search_query}")
        print(f"   🎯 Confidence: {first_result.confidence:.2f}")
        
        print(f"   📊 Providers ({len(entity_results_list)}):")
        for result in entity_results_list:
            cache_status = "💾 CACHED" if result.was_cached else "🔄 API CALL"
            print(f"      {cache_status} | {result.provider_name}")
            print(f"        ⏱️  Processing: {result.processing_time:.2f}s")
            print(f"        🔢 API calls: {result.api_calls_made}")
            print(f"        💰 Cost: ${result.cost_estimate:.4f}")
            
            # Show sample of enrichment data
            if result.enrichment_data:
                data_keys = list(result.enrichment_data.keys())[:3]
                print(f"        📊 Data keys: {', '.join(data_keys)}")
    
    # Print business logic statistics
    print("\n" + "="*80)
    print("📊 BUSINESS LOGIC STATISTICS")
    print("="*80)
    print(f"🎯 Total entities processed: {stats.total_entities}")
    print(f"🎵 Musical entities: {stats.musical_entities}")
    print(f"🏢 Venue entities: {stats.venue_entities}")
    print(f"💾 Cache hits: {stats.cache_hits}")
    print(f"🔄 API calls made: {stats.api_calls}")
    print(f"💰 Total cost: ${stats.total_cost:.4f}")
    print(f"⏱️  Total processing time: {stats.processing_time:.2f}s")
    print(f"❌ Errors: {stats.errors}")
    
    if stats.total_entities > 0:
        cache_hit_rate = (stats.cache_hits / (stats.cache_hits + stats.api_calls)) * 100 if (stats.cache_hits + stats.api_calls) > 0 else 0
        musical_rate = (stats.musical_entities / stats.total_entities) * 100
        venue_rate = (stats.venue_entities / stats.total_entities) * 100
        location_enhanced_rate = (stats.location_enhanced_queries / len(stats.search_queries)) * 100 if stats.search_queries else 0
        
        print(f"🎯 Cache hit rate: {cache_hit_rate:.1f}%")
        print(f"🎵 Musical entity rate: {musical_rate:.1f}%")
        print(f"🏢 Venue entity rate: {venue_rate:.1f}%")
        print(f"📍 Location-enhanced queries: {location_enhanced_rate:.1f}%")
    
    print("\n" + "="*80)
    print("🔍 SMART SEARCH QUERIES GENERATED")
    print("="*80)
    for i, query in enumerate(stats.search_queries, 1):
        location_marker = "📍" if any(loc in query for loc in ["Utrecht", "Amsterdam", "Rotterdam"]) else "🌍"
        print(f"  {i:2d}. {location_marker} {query}")
    
    print("\n" + "="*80)
    print("📝 COMPREHENSIVE SUMMARY")
    print("="*80)
    print(formatted_summary)
    print("="*80)

async def main():
    """Main script execution with business logic demonstration."""
    parser = argparse.ArgumentParser(
        description="Enhanced Database-First Enrichment with Full Business Logic",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Business Logic Features Demonstrated:
  🔍 Smart search queries: entity_name + entity_type + location
  🎵 Musical entity filtering for Spotify (is_musical=true)
  📍 Location-aware enhancement (Utrecht/Amsterdam/Rotterdam/Netherlands)
  🎯 Context-aware enrichment with vision and poster text
  📊 Comprehensive summarization and formatting
  💾 Database-first caching for performance

Examples:
  # Test with musical entities and location
  poetry run python scripts/enhanced_enrichment_demo.py --entities "Radiohead,Ziggo Dome" --location "Amsterdam" --musical "Radiohead"
  
  # Test location-aware search
  poetry run python scripts/enhanced_enrichment_demo.py --entities "Paradiso,De School" --location "Utrecht"
  
  # Test comprehensive business logic
  poetry run python scripts/enhanced_enrichment_demo.py --entities "Radiohead,Ziggo Dome,Concertgebouw" --location "Amsterdam" --musical "Radiohead"
        """
    )
    
    parser.add_argument(
        '--entities',
        type=str,
        help='Comma-separated list of entity names (e.g., "Radiohead,Ziggo Dome")'
    )
    
    parser.add_argument(
        '--location',
        type=str,
        default='Netherlands',
        help='Location context for enhanced search queries (default: Netherlands)'
    )
    
    parser.add_argument(
        '--musical',
        type=str,
        help='Comma-separated list of musical entities for Spotify enrichment'
    )
    
    parser.add_argument(
        '--max-workers',
        type=int,
        default=4,
        help='Maximum number of parallel workers (default: 4)'
    )
    
    parser.add_argument(
        '--from-database',
        action='store_true',
        help='Get entities from database instead of command line'
    )
    
    parser.add_argument(
        '--limit',
        type=int,
        default=5,
        help='Maximum number of entities to get from database (default: 5)'
    )
    
    args = parser.parse_args()
    
    print("🚀 Enhanced Database-First Enrichment with Full Business Logic")
    print("=" * 70)
    print(f"📅 Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"🔧 Max workers: {args.max_workers}")
    print(f"📍 Location context: {args.location}")
    
    # Check environment variables
    required_env_vars = ['DATABASE_URL']
    missing_vars = [var for var in required_env_vars if not os.getenv(var)]
    if missing_vars:
        print(f"❌ Missing required environment variables: {', '.join(missing_vars)}")
        return 1
    
    try:
        # Initialize providers
        print("\n🔧 Initializing providers...")
        providers = create_available_providers()
        
        if not providers:
            print("❌ No providers available. Please configure at least one provider.")
            return 1
        
        available_provider_names = [p.get_provider_name() for p in providers]
        print(f"✅ Available providers: {', '.join(available_provider_names)}")
        
        # Get entities to enrich
        entities = []
        if args.from_database:
            # TODO: Implement database entity retrieval
            print("⚠️ Database entity retrieval not implemented yet. Using sample entities.")
            entity_names = ["Radiohead", "Ziggo Dome"]
            musical_entities = ["Radiohead"]
        elif args.entities:
            entity_names = [name.strip() for name in args.entities.split(',')]
            musical_entities = [name.strip() for name in (args.musical or "").split(',')] if args.musical else []
            print(f"🎭 Using entities: {', '.join(entity_names)}")
            if musical_entities:
                print(f"🎵 Musical entities: {', '.join(musical_entities)}")
        else:
            print("❌ No entities specified. Use --entities or --from-database")
            return 1
        
        # Create EntityData objects
        entities = [
            EntityData(
                name=name, 
                entity_type="artist" if name in musical_entities else "venue", 
                context="", 
                confidence=0.9
            )
            for name in entity_names
        ]
        
        # Create business logic context
        event_context, seed_entities = create_mock_context(args.location, entity_names, musical_entities)
        
        print(f"\n🎯 Processing {len(entities)} entities with business logic:")
        for entity in entities:
            is_musical = entity.name in musical_entities
            print(f"  • {entity.name} ({entity.entity_type}) - Musical: {'Yes' if is_musical else 'No'}")
        
        # Create mock poster and vision context for demonstration
        poster_text = f"Live music event in {args.location} featuring {', '.join(entity_names)}"
        vision_context = f"Event poster showing musical performance in {args.location}"
        
        print(f"\n📝 Context created:")
        print(f"  📍 Location: {args.location}")
        print(f"  📄 Poster text: {len(poster_text)} chars")
        print(f"  👁️  Vision context: {len(vision_context)} chars")
        
        # Run enhanced enrichment with full business logic
        print(f"\n🚀 Starting enhanced enrichment with business logic...")
        
        formatted_summary, results, stats = await enrich_entities_with_full_business_logic(
            entities=entities,
            providers=providers,
            poster_text=poster_text,
            vision_context=vision_context,
            event_context=event_context,
            seed_entities=seed_entities,
            max_workers=args.max_workers
        )
        
        # Display comprehensive results
        print_business_logic_results(formatted_summary, results, stats)
        
        print(f"\n✅ Enhanced enrichment completed successfully!")
        print("🎯 All existing business logic preserved and enhanced with database-first caching!")
        return 0
        
    except KeyboardInterrupt:
        print("\n⚠️ Interrupted by user")
        return 1
    except Exception as e:
        logger.exception(f"❌ Script failed: {e}")
        return 1
    finally:
        # Clean up database connections
        await close_database_pool()

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
