"""
Test the enhanced Tavily client with LLM-powered query construction.

This test demonstrates the improved search quality and enrichment capabilities.
"""
import pytest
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
from de_onderbuik.clients.llm.openrouter_client import OpenRouterClient


@pytest.mark.asyncio
class TestEnhancedTavilyClient:
    """Test enhanced Tavily client with intelligent query construction."""

    @pytest.fixture
    def enhanced_client(self):
        """Create enhanced Tavily client instance."""
        tavily_api_key = os.getenv("TAVILY_API_KEY")
        openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
        
        if not tavily_api_key:
            pytest.skip("TAVILY_API_KEY not set")
        if not openrouter_api_key:
            pytest.skip("OPENROUTER_API_KEY not set")
        
        # Create LLM client for query construction
        llm_client = OpenRouterClient(openrouter_api_key)
        
        return EnhancedTavilyClient(tavily_api_key, llm_client)

    @pytest.fixture
    def test_artists(self):
        """Artists from the mock event for testing."""
        return [
            {"name": "THE BUG CLUB", "context": {"location": "Utrecht", "event": "ELEKTRON LONGING RESILIENCE"}},
            {"name": "DAUFØDT", "context": {"location": "Utrecht", "genre_hint": "punk"}},
            {"name": "FEMME FUGAZI", "context": {"location": "Utrecht"}}
        ]

    async def test_intelligent_query_builder(self):
        """Test the intelligent query builder component."""
        openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
        if not openrouter_api_key:
            pytest.skip("OPENROUTER_API_KEY not set")
            
        llm_client = OpenRouterClient(openrouter_api_key)
        query_builder = IntelligentQueryBuilder(llm_client)
        
        # Test artist query construction
        queries = await query_builder.build_enrichment_queries(
            entity_name="THE BUG CLUB",
            entity_type="artist",
            context={"location": "Utrecht"},
            enrichment_goals=["biography", "genres", "spotify"]
        )
        
        assert len(queries) > 0, "Should generate at least one query"
        
        # Save queries for analysis using standardized output
        sys.path.append(str(Path(__file__).parent.parent.parent))
        from utils import save_test_output
        
        query_data = {
            "artist": "THE BUG CLUB",
            "generated_queries": queries,
            "query_count": len(queries)
        }
        
        output_file = save_test_output(
            data=query_data,
            category="search",
            filename="intelligent_queries.json",
            test_name="test_intelligent_query_builder",
            subcategory="enhanced_tavily"
        )
        
        print(f"Generated {len(queries)} intelligent queries for THE BUG CLUB")
        for query in queries:
            print(f"  {query['goal']}: {query['query']}")

    async def test_enhanced_artist_enrichment(self, enhanced_client):
        """Test comprehensive artist enrichment with enhanced client."""
        artist_name = "THE BUG CLUB"
        context = {
            "location": "Utrecht",
            "event_name": "ELEKTRON LONGING RESILIENCE",
            "date": "31 okt + 01 nov"
        }
        
        # Perform enhanced enrichment
        enrichment_data = await enhanced_client.enrich_artist_comprehensive(
            artist_name=artist_name,
            context=context
        )
        
        # Verify enrichment data structure
        assert enrichment_data['name'] == artist_name
        assert 'enrichment_timestamp' in enrichment_data
        assert 'search_summary' in enrichment_data
        assert 'confidence_score' in enrichment_data
        
        # Save enrichment results using standardized output
        from utils import save_test_output
        output_file = save_test_output(
            data=enrichment_data,
            category="search",
            filename="the_bug_club_enhanced.json",
            test_name="test_enhanced_artist_enrichment",
            subcategory="enhanced_tavily"
        )
        
        print(f"Enhanced enrichment for {artist_name}:")
        print(f"  Biography: {enrichment_data.get('biography', 'N/A')[:100]}...")
        print(f"  Genres: {enrichment_data.get('genres', [])}")
        print(f"  Spotify ID: {enrichment_data.get('spotify_id', 'N/A')}")
        print(f"  Confidence: {enrichment_data.get('confidence_score', 0.0):.2f}")
        print(f"  Total searches: {enrichment_data['search_summary']['total_searches']}")

    async def test_daufodt_enrichment(self, enhanced_client):
        """Test enrichment for DAUFØDT (Nordic artist)."""
        artist_name = "DAUFØDT"
        context = {"location": "Utrecht", "genre_hint": "punk"}
        
        enrichment_data = await enhanced_client.enrich_artist_comprehensive(
            artist_name=artist_name,
            context=context
        )
        
        # Save results using standardized output
        from utils import save_test_output
        output_file = save_test_output(
            data=enrichment_data,
            category="search",
            filename="daufodt_enhanced.json",
            test_name="test_daufodt_enrichment",
            subcategory="enhanced_tavily"
        )
        
        print(f"Enhanced enrichment for {artist_name}:")
        print(f"  Biography: {enrichment_data.get('biography', 'N/A')[:100]}...")
        print(f"  Genres: {enrichment_data.get('genres', [])}")
        print(f"  Confidence: {enrichment_data.get('confidence_score', 0.0):.2f}")

    async def test_venue_enrichment(self, enhanced_client):
        """Test comprehensive venue enrichment."""
        venue_name = "VOGELFREI UTRECHT"
        location = "Utrecht"
        
        enrichment_data = await enhanced_client.enrich_venue_comprehensive(
            venue_name=venue_name,
            location=location
        )
        
        # Save results using standardized output
        from utils import save_test_output
        output_file = save_test_output(
            data=enrichment_data,
            category="search",
            filename="vogelfrei_venue_enhanced.json",
            test_name="test_venue_enrichment",
            subcategory="enhanced_tavily"
        )
        
        print(f"Enhanced venue enrichment for {venue_name}:")
        print(f"  Address: {enrichment_data.get('address', 'N/A')}")
        print(f"  Venue Type: {enrichment_data.get('venue_type', 'unknown')}")
        print(f"  Confidence: {enrichment_data.get('confidence_score', 0.0):.2f}")

    async def test_comparison_with_basic_search(self, enhanced_client):
        """Compare enhanced enrichment with basic search results."""
        artist_name = "FEMME FUGAZI"
        
        # Basic search (using original Tavily client method)
        basic_results = await enhanced_client.tavily_client.search_async(f'"{artist_name}" spotify')
        
        # Enhanced search
        enhanced_results = await enhanced_client.enrich_artist_comprehensive(
            artist_name=artist_name,
            context={"location": "Utrecht"}
        )
        
        # Compare and save results
        comparison = {
            "artist": artist_name,
            "basic_search": {
                "query": f'"{artist_name}" spotify',
                "result_count": len(basic_results),
                "results": basic_results[:3]  # First 3 for comparison
            },
            "enhanced_search": {
                "total_searches": enhanced_results['search_summary']['total_searches'],
                "search_goals": enhanced_results['search_summary']['search_goals'],
                "biography": enhanced_results.get('biography', ''),
                "genres": enhanced_results.get('genres', []),
                "spotify_id": enhanced_results.get('spotify_id'),
                "confidence": enhanced_results.get('confidence_score', 0.0),
                "source_count": len(enhanced_results.get('source_urls', []))
            }
        }
        
        from utils import save_test_output
        output_file = save_test_output(
            data=comparison,
            category="search",
            filename="basic_vs_enhanced_comparison.json",
            test_name="test_comparison_with_basic_search",
            subcategory="enhanced_tavily"
        )
        
        print(f"Comparison for {artist_name}:")
        print(f"  Basic search: {len(basic_results)} results")
        print(f"  Enhanced search: {enhanced_results['search_summary']['total_searches']} searches")
        print(f"  Enhanced confidence: {enhanced_results.get('confidence_score', 0.0):.2f}")
        print(f"  Enhanced sources: {len(enhanced_results.get('source_urls', []))}")

    async def test_multi_source_queries(self):
        """Test multi-source query generation."""
        openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
        if not openrouter_api_key:
            pytest.skip("OPENROUTER_API_KEY not set")
            
        llm_client = OpenRouterClient(openrouter_api_key)
        query_builder = IntelligentQueryBuilder(llm_client)
        
        # Test multiple music sources
        sources = ['spotify', 'bandcamp', 'wikipedia', 'instagram', 'last.fm']
        queries = await query_builder.build_multi_source_queries(
            entity_name="THE BUG CLUB",
            entity_type="artist",
            sources=sources
        )
        
        assert len(queries) == len(sources), f"Should generate query for each source"
        
        # Save multi-source queries using standardized output
        from utils import save_test_output
        output_file = save_test_output(
            data=queries,
            category="search",
            filename="multi_source_queries.json",
            test_name="test_multi_source_queries",
            subcategory="enhanced_tavily"
        )
        
        print(f"Generated {len(queries)} multi-source queries:")
        for query in queries:
            print(f"  {query['source']}: {query['query']}")


if __name__ == "__main__":
    # Run tests directly
    tavily_api_key = os.getenv("TAVILY_API_KEY")
    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
    
    if not tavily_api_key:
        print("TAVILY_API_KEY not set, skipping tests")
        exit(0)
    if not openrouter_api_key:
        print("OPENROUTER_API_KEY not set, skipping tests")
        exit(0)
        
    llm_client = OpenRouterClient(openrouter_api_key)
    enhanced_client = EnhancedTavilyClient(tavily_api_key, llm_client)
    
    async def run_all_tests():
        test_instance = TestEnhancedTavilyClient()
        
        print("=== Testing Intelligent Query Builder ===")
        await test_instance.test_intelligent_query_builder()
        
        print("\n=== Testing Enhanced Artist Enrichment ===")
        await test_instance.test_enhanced_artist_enrichment(enhanced_client)
        
        print("\n=== Testing DAUFØDT Enrichment ===")
        await test_instance.test_daufodt_enrichment(enhanced_client)
        
        print("\n=== Testing Venue Enrichment ===")
        await test_instance.test_venue_enrichment(enhanced_client)
        
        print("\n=== Testing Basic vs Enhanced Comparison ===")
        await test_instance.test_comparison_with_basic_search(enhanced_client)
        
        print("\n=== Testing Multi-Source Queries ===")
        await test_instance.test_multi_source_queries()
        
        print("\n🎉 All enhanced Tavily tests completed!")
        
        # Close the client
        await enhanced_client.__aexit__(None, None, None)
    
    asyncio.run(run_all_tests())