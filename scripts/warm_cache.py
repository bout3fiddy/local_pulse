#!/usr/bin/env python3
"""
Manual cache warming script for De Onderbuik v3.

This script provides manual cache warming capabilities for administrators
to pre-populate caches with common data and optimize performance.

Usage:
    poetry run python scripts/warm_cache.py --help
    poetry run python scripts/warm_cache.py --startup
    poetry run python scripts/warm_cache.py --popular-items
    poetry run python scripts/warm_cache.py --weekend-events

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
import argparse
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from de_onderbuik_v3.storage.cache import (
    CacheWarmer,
    CacheTierManager,
    EmbeddingCache,
    SearchResultCache,
    EntityCache
)
from de_onderbuik_v3.core.config.settings import get_settings

import structlog

logger = structlog.get_logger(__name__)


async def warm_startup_cache():
    """Warm cache with startup data."""
    print("🔥 Starting cache warming for startup...")
    
    try:
        warmer = CacheWarmer()
        success = await warmer.warm_on_startup()
        
        if success:
            print("✅ Startup cache warming completed successfully")
        else:
            print("⚠️  Startup cache warming skipped (another instance may be warming)")
        
        await warmer.close()
        
    except Exception as e:
        print(f"❌ Startup cache warming failed: {e}")
        logger.error("Startup cache warming failed", error=str(e))


async def warm_popular_items():
    """Warm cache with popular items."""
    print("🔥 Starting popular items cache warming...")
    
    try:
        warmer = CacheWarmer()
        success = await warmer.warm_popular_items()
        
        if success:
            print("✅ Popular items cache warming completed successfully")
        else:
            print("⚠️  Popular items cache warming skipped (another instance may be warming)")
        
        await warmer.close()
        
    except Exception as e:
        print(f"❌ Popular items cache warming failed: {e}")
        logger.error("Popular items cache warming failed", error=str(e))


async def warm_weekend_events():
    """Warm cache with weekend events."""
    print("🔥 Starting weekend events cache warming...")
    
    try:
        warmer = CacheWarmer()
        success = await warmer.warm_weekend_events()
        
        if success:
            print("✅ Weekend events cache warming completed successfully")
        else:
            print("⚠️  Weekend events cache warming skipped (another instance may be warming)")
        
        await warmer.close()
        
    except Exception as e:
        print(f"❌ Weekend events cache warming failed: {e}")
        logger.error("Weekend events cache warming failed", error=str(e))


async def warm_embeddings():
    """Warm embedding cache with common queries."""
    print("🔥 Starting embedding cache warming...")
    
    try:
        cache_manager = CacheTierManager()
        embedding_cache = EmbeddingCache(cache_manager)
        
        common_queries = [
            "events tonight",
            "concerts this weekend", 
            "live music",
            "jazz events",
            "electronic music",
            "rock concerts",
            "classical music",
            "theater shows",
            "comedy events",
            "food festivals",
            "art exhibitions",
            "dance performances",
            "music festivals",
            "outdoor events",
            "free events"
        ]
        
        print(f"📝 Warming {len(common_queries)} common embedding queries...")
        await embedding_cache.warm_common_texts(common_queries)
        
        print("✅ Embedding cache warming completed successfully")
        
        await cache_manager.close()
        
    except Exception as e:
        print(f"❌ Embedding cache warming failed: {e}")
        logger.error("Embedding cache warming failed", error=str(e))


async def warm_search_cache():
    """Warm search cache with popular queries."""
    print("🔥 Starting search cache warming...")
    
    try:
        cache_manager = CacheTierManager()
        search_cache = SearchResultCache(cache_manager)
        
        popular_queries = [
            "events tonight",
            "concerts this week",
            "weekend events",
            "live music venues",
            "jazz clubs",
            "electronic music events",
            "rock concerts",
            "classical concerts",
            "theater performances",
            "comedy shows",
            "food festivals",
            "art galleries",
            "museum exhibitions",
            "dance clubs",
            "music festivals",
            "outdoor concerts",
            "free events",
            "family events",
            "late night events",
            "matinee shows"
        ]
        
        print(f"📝 Warming {len(popular_queries)} popular search queries...")
        await search_cache.warm_popular_queries(popular_queries)
        
        print("✅ Search cache warming completed successfully")
        
        await cache_manager.close()
        
    except Exception as e:
        print(f"❌ Search cache warming failed: {e}")
        logger.error("Search cache warming failed", error=str(e))


async def warm_entity_cache():
    """Warm entity cache with popular venues and artists."""
    print("🔥 Starting entity cache warming...")
    
    try:
        cache_manager = CacheTierManager()
        entity_cache = EntityCache(cache_manager)
        
        # Popular venues (these would typically come from a database)
        popular_entities = [
            {"name": "Concertgebouw", "type": "venue"},
            {"name": "Paradiso", "type": "venue"},
            {"name": "Melkweg", "type": "venue"},
            {"name": "Ziggo Dome", "type": "venue"},
            {"name": "AFAS Live", "type": "venue"},
            {"name": "TivoliVredenburg", "type": "venue"},
            {"name": "Carré", "type": "venue"},
            {"name": "Muziekgebouw aan 't IJ", "type": "venue"},
            {"name": "De Doelen", "type": "venue"},
            {"name": "Poppodium 013", "type": "venue"},
            # Popular artists (examples)
            {"name": "Caro Emerald", "type": "entity"},
            {"name": "Kensington", "type": "entity"},
            {"name": "Davina Michelle", "type": "entity"},
            {"name": "Duncan Laurence", "type": "entity"},
            {"name": "Anouk", "type": "entity"}
        ]
        
        print(f"📝 Warming {len(popular_entities)} popular entities...")
        await entity_cache.warm_popular_entities(popular_entities)
        
        print("✅ Entity cache warming completed successfully")
        
        await cache_manager.close()
        
    except Exception as e:
        print(f"❌ Entity cache warming failed: {e}")
        logger.error("Entity cache warming failed", error=str(e))


async def warm_all_caches():
    """Warm all cache types."""
    print("🔥 Starting comprehensive cache warming...")
    
    warming_tasks = [
        ("Startup", warm_startup_cache()),
        ("Embeddings", warm_embeddings()),
        ("Search", warm_search_cache()),
        ("Entities", warm_entity_cache())
    ]
    
    for task_name, task in warming_tasks:
        print(f"\n--- {task_name} Cache Warming ---")
        try:
            await task
        except Exception as e:
            print(f"❌ {task_name} cache warming failed: {e}")
            logger.error(f"{task_name} cache warming failed", error=str(e))
    
    print("\n🎉 Comprehensive cache warming completed!")


async def show_cache_stats():
    """Show current cache statistics."""
    print("📊 Cache Statistics\n")
    
    try:
        warmer = CacheWarmer()
        stats = await warmer.get_warming_stats()
        
        print("🔒 Active Warming Tasks:")
        if stats.get("active_locks"):
            for lock in stats["active_locks"]:
                print(f"  - {lock['task_name']} (TTL: {lock['ttl_seconds']}s)")
        else:
            print("  - No active warming tasks")
        
        print("\n📈 Cache Statistics:")
        cache_stats = stats.get("cache_stats", {})
        
        for cache_type, data in cache_stats.items():
            if isinstance(data, dict) and "error" not in data:
                print(f"  {cache_type.title()} Cache:")
                if cache_type == "embeddings":
                    print(f"    - Keys: {data.get('embedding_keys', 0)}")
                elif cache_type == "search":
                    print(f"    - Keys: {data.get('search_keys', 0)}")
                    print(f"    - TTL: {data.get('ttl_minutes', 0)} minutes")
                elif cache_type == "entities":
                    print(f"    - Total: {data.get('total_entities', 0)}")
                    entity_types = data.get('entity_types', {})
                    for entity_type, count in entity_types.items():
                        print(f"      - {entity_type}: {count}")
                
                if "memory_usage" in data:
                    memory_mb = data["memory_usage"] / (1024 * 1024)
                    print(f"    - Memory: {memory_mb:.2f} MB")
        
        await warmer.close()
        
    except Exception as e:
        print(f"❌ Failed to get cache statistics: {e}")
        logger.error("Failed to get cache statistics", error=str(e))


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Manual cache warming script for De Onderbuik v3",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "--startup",
        action="store_true",
        help="Warm cache with startup data"
    )
    
    parser.add_argument(
        "--popular-items", 
        action="store_true",
        help="Warm cache with popular items"
    )
    
    parser.add_argument(
        "--weekend-events",
        action="store_true", 
        help="Warm cache with weekend events"
    )
    
    parser.add_argument(
        "--embeddings",
        action="store_true",
        help="Warm embedding cache with common queries"
    )
    
    parser.add_argument(
        "--search",
        action="store_true",
        help="Warm search cache with popular queries"
    )
    
    parser.add_argument(
        "--entities",
        action="store_true",
        help="Warm entity cache with popular venues and artists"
    )
    
    parser.add_argument(
        "--all",
        action="store_true",
        help="Warm all cache types"
    )
    
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Show current cache statistics"
    )
    
    args = parser.parse_args()
    
    # Configure logging
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Validate settings
    try:
        settings = get_settings()
        print(f"📋 Configuration loaded (Environment: {settings.environment})")
    except Exception as e:
        print(f"❌ Configuration error: {e}")
        sys.exit(1)
    
    # Execute requested operation
    if args.stats:
        asyncio.run(show_cache_stats())
    elif args.startup:
        asyncio.run(warm_startup_cache())
    elif args.popular_items:
        asyncio.run(warm_popular_items())
    elif args.weekend_events:
        asyncio.run(warm_weekend_events())
    elif args.embeddings:
        asyncio.run(warm_embeddings())
    elif args.search:
        asyncio.run(warm_search_cache())
    elif args.entities:
        asyncio.run(warm_entity_cache())
    elif args.all:
        asyncio.run(warm_all_caches())
    else:
        parser.print_help()
        print("\n💡 Examples:")
        print("  poetry run python scripts/warm_cache.py --startup")
        print("  poetry run python scripts/warm_cache.py --all")
        print("  poetry run python scripts/warm_cache.py --stats")


if __name__ == "__main__":
    main()
