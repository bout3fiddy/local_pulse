#!/usr/bin/env python3
"""
Database-First Enrichment Pipeline Demo Script

Purpose:
    Demonstrates the new database-first enrichment approach by enriching
    entities from the database using available providers. Shows cache hits,
    API calls, and cost tracking.

Usage:
    poetry run python scripts/database_first_enrichment_demo.py [--entities ENTITY1,ENTITY2] [--providers PROVIDER1,PROVIDER2] [--max-workers N]

Example:
    poetry run python scripts/database_first_enrichment_demo.py --entities "Radiohead,Ziggo Dome" --providers spotify,google_places
    poetry run python scripts/database_first_enrichment_demo.py --max-workers 2

Features:
    - Database-first approach with cache checking
    - Parallel processing with configurable workers
    - Real-time stats and progress reporting
    - Cost tracking and API usage monitoring
    - Works with existing entities from database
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

from de_onderbuik.enrichment.database_first_enricher import (
    EntityEnricher, 
    EnrichmentResult, 
    EnrichmentStats,
    get_entities_from_database,
    enrich_entities_from_database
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
    """Create list of available enrichment providers."""
    providers = []
    
    # Try to initialize Spotify provider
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
    
    # Try to initialize Google Places provider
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
    
    # Try to initialize Google Knowledge Graph provider
    try:
        from de_onderbuik.extractors.google_kg_extractor import GoogleKGExtractor
        from de_onderbuik.enrichment.providers import GoogleKGEnrichmentProvider
        
        kg_extractor = GoogleKGExtractor()
        kg_provider = GoogleKGEnrichmentProvider(kg_extractor)
        if kg_provider.is_available():
            providers.append(kg_provider)
            logger.info("✅ Google Knowledge Graph provider available")
        else:
            logger.warning("⚠️ Google Knowledge Graph provider not configured")
    except Exception as e:
        logger.warning(f"❌ Google Knowledge Graph provider initialization failed: {e}")
    
    # Try to initialize Social Media provider (Google CSE)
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

def print_enrichment_results(results: list[EnrichmentResult], stats: EnrichmentStats):
    """Print enrichment results in a readable format."""
    print("\n" + "="*80)
    print("🎯 ENRICHMENT RESULTS")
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
        print(f"\n🎭 ENTITY: {entity_name}")
        print("-" * 50)
        
        for result in entity_results_list:
            cache_status = "💾 CACHED" if result.was_cached else "🔄 API CALL"
            print(f"  {cache_status} | {result.provider_name}")
            print(f"    ⏱️  Processing: {result.processing_time:.2f}s")
            print(f"    🔢 API calls: {result.api_calls_made}")
            print(f"    💰 Cost: ${result.cost_estimate:.4f}")
            
            # Show sample of enrichment data
            if result.enrichment_data:
                data_keys = list(result.enrichment_data.keys())[:3]  # Show first 3 keys
                print(f"    📊 Data keys: {', '.join(data_keys)}")
            print()
    
    # Print overall stats
    print("\n" + "="*80)
    print("📊 OVERALL STATISTICS")
    print("="*80)
    print(f"🎯 Total entities processed: {stats.total_entities}")
    print(f"💾 Cache hits: {stats.cache_hits}")
    print(f"🔄 API calls made: {stats.api_calls}")
    print(f"💰 Total cost: ${stats.total_cost:.4f}")
    print(f"⏱️  Total processing time: {stats.processing_time:.2f}s")
    print(f"❌ Errors: {stats.errors}")
    
    if stats.total_entities > 0:
        cache_hit_rate = (stats.cache_hits / (stats.cache_hits + stats.api_calls)) * 100 if (stats.cache_hits + stats.api_calls) > 0 else 0
        print(f"🎯 Cache hit rate: {cache_hit_rate:.1f}%")
    
    print("="*80)

async def main():
    """Main script execution."""
    parser = argparse.ArgumentParser(
        description="Database-First Enrichment Pipeline Demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Enrich specific entities
  poetry run python scripts/database_first_enrichment_demo.py --entities "Radiohead,Ziggo Dome"
  
  # Use specific providers
  poetry run python scripts/database_first_enrichment_demo.py --providers spotify,google_places
  
  # Control parallelism
  poetry run python scripts/database_first_enrichment_demo.py --max-workers 2
  
  # Get entities from database
  poetry run python scripts/database_first_enrichment_demo.py --from-database --limit 10
        """
    )
    
    parser.add_argument(
        '--entities',
        type=str,
        help='Comma-separated list of entity names to enrich (e.g., "Radiohead,Ziggo Dome")'
    )
    
    parser.add_argument(
        '--providers',
        type=str,
        help='Comma-separated list of providers to use (e.g., "spotify,google_places")'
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
        default=10,
        help='Maximum number of entities to get from database (default: 10)'
    )
    
    args = parser.parse_args()
    
    print("🚀 Database-First Enrichment Pipeline Demo")
    print("=" * 50)
    print(f"📅 Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"🔧 Max workers: {args.max_workers}")
    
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
        
        # Determine which providers to use
        target_providers = None
        if args.providers:
            target_providers = [p.strip() for p in args.providers.split(',')]
            invalid_providers = [p for p in target_providers if p not in available_provider_names]
            if invalid_providers:
                print(f"❌ Invalid providers: {', '.join(invalid_providers)}")
                print(f"✅ Available: {', '.join(available_provider_names)}")
                return 1
            print(f"🎯 Using providers: {', '.join(target_providers)}")
        
        # Get entities to enrich
        entities = []
        if args.from_database:
            print(f"\n📊 Getting entities from database (limit: {args.limit})...")
            entities = await get_entities_from_database(args.limit)
        elif args.entities:
            entity_names = [name.strip() for name in args.entities.split(',')]
            entities = [
                EntityData(name=name, entity_type="entity", context="", confidence=1.0)
                for name in entity_names
            ]
            print(f"🎭 Using entities: {', '.join(entity_names)}")
        else:
            print("❌ No entities specified. Use --entities or --from-database")
            return 1
        
        if not entities:
            print("❌ No entities found to enrich")
            return 1
        
        print(f"🎯 Found {len(entities)} entities to enrich")
        
        # Initialize enricher and run enrichment
        print(f"\n🚀 Starting enrichment with {args.max_workers} workers...")
        enricher = EntityEnricher(providers, max_workers=args.max_workers)
        
        results, stats = await enricher.enrich_entities(
            entities=entities,
            provider_names=target_providers,
            config=EnrichmentConfig(enable_progress=True)
        )
        
        # Display results
        print_enrichment_results(results, stats)
        
        print(f"\n✅ Enrichment completed successfully!")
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
