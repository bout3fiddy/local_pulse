"""
Basic test of enhanced Tavily client without LLM dependency.

Tests the fallback query generation and multi-source search functionality.
"""
import asyncio
from pathlib import Path
import json
import sys
import os
from datetime import datetime

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.clients.search.enhanced_tavily_client import EnhancedTavilyClient
from de_onderbuik.clients.search.intelligent_query_builder import IntelligentQueryBuilder


async def test_fallback_query_generation():
    """Test fallback query generation without LLM."""
    print("=== Testing Fallback Query Generation ===")
    
    # Create query builder without LLM client
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    # Test artist query construction (should use fallbacks)
    queries = await query_builder.build_enrichment_queries(
        entity_name="THE BUG CLUB",
        entity_type="artist",
        context={"location": "Utrecht"},
        enrichment_goals=["biography", "genres", "spotify", "popularity"]
    )
    
    print(f"Generated {len(queries)} fallback queries for THE BUG CLUB:")
    for query in queries:
        print(f"  {query['goal']}: {query['query']} (priority: {query['priority']})")
    
    # Save results using standardized output
    sys.path.append(str(Path(__file__).parent.parent.parent))
    from utils import save_test_output
    
    query_data = {
        "artist": "THE BUG CLUB",
        "method": "fallback",
        "queries": queries
    }
    
    output_file = save_test_output(
        data=query_data,
        category="search",
        filename="fallback_queries.json",
        test_name="test_fallback_query_generation",
        subcategory="enhanced_tavily"
    )
    
    return queries


async def test_multi_source_queries():
    """Test multi-source query generation."""
    print("\n=== Testing Multi-Source Queries ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    # Test multiple music sources
    sources = ['spotify', 'bandcamp', 'wikipedia', 'instagram', 'last.fm']
    queries = await query_builder.build_multi_source_queries(
        entity_name="THE BUG CLUB",
        entity_type="artist",
        sources=sources
    )
    
    print(f"Generated {len(queries)} multi-source queries:")
    for query in queries:
        print(f"  {query.get('source', query.get('goal', 'unknown'))}: {query['query']}")
    
    # Save results using standardized output
    from utils import save_test_output
    
    query_data = {
        "artist": "THE BUG CLUB",
        "sources": sources,
        "queries": queries
    }
    
    output_file = save_test_output(
        data=query_data,
        category="search",
        filename="multi_source_queries.json",
        test_name="test_multi_source_queries",
        subcategory="enhanced_tavily"
    )
    
    return queries


async def test_basic_enhanced_search():
    """Test basic enhanced search without LLM synthesis."""
    print("\n=== Testing Basic Enhanced Search ===")
    
    tavily_api_key = os.getenv("TAVILY_API_KEY")
    if not tavily_api_key:
        print("TAVILY_API_KEY not set, skipping enhanced search test")
        return
    
    # Create enhanced client without LLM client (uses fallbacks)
    enhanced_client = EnhancedTavilyClient(tavily_api_key, llm_client=None)
    
    async with enhanced_client:
        # Test artist enrichment using fallback queries
        enrichment_data = await enhanced_client.enrich_artist_comprehensive(
            artist_name="THE BUG CLUB",
            context={"location": "Utrecht", "event": "ELEKTRON LONGING RESILIENCE"}
        )
        
        print(f"Enhanced enrichment completed:")
        print(f"  Total searches: {enrichment_data['search_summary']['total_searches']}")
        print(f"  Search goals: {enrichment_data['search_summary']['search_goals']}")
        print(f"  Biography: {enrichment_data.get('biography', 'N/A')[:100]}...")
        print(f"  Genres: {enrichment_data.get('genres', [])}")
        print(f"  Spotify ID: {enrichment_data.get('spotify_id', 'N/A')}")
        print(f"  Source URLs: {len(enrichment_data.get('source_urls', []))}")
        print(f"  Confidence: {enrichment_data.get('confidence_score', 0.0):.2f}")
        
        # Save results using standardized output
        from utils import save_test_output
        output_file = save_test_output(
            data=enrichment_data,
            category="search",
            filename="basic_enhanced_enrichment.json",
            test_name="test_basic_enhanced_search",
            subcategory="enhanced_tavily"
        )
        
        return enrichment_data


async def main():
    """Run all basic tests."""
    print("🚀 Starting Enhanced Tavily Basic Tests")
    
    # Test fallback query generation
    fallback_queries = await test_fallback_query_generation()
    
    # Test multi-source queries
    multi_source_queries = await test_multi_source_queries()
    
    # Test basic enhanced search if API key available
    enrichment_data = await test_basic_enhanced_search()
    
    print("\n✅ All basic enhanced Tavily tests completed!")
    print(f"   - Fallback queries: {len(fallback_queries) if fallback_queries else 0}")
    print(f"   - Multi-source queries: {len(multi_source_queries) if multi_source_queries else 0}")
    print(f"   - Enhanced search: {'✅' if enrichment_data else '❌ (API key missing)'}")
    
    print(f"\nResults saved to: ./de_onderbuik/tests/outputs/enhanced_tavily/")


if __name__ == "__main__":
    asyncio.run(main())