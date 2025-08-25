"""
Integration tests for Tavily artist searches.
Tests each artist from the mock event to verify search quality and results.
"""
import pytest
import asyncio
from pathlib import Path
import json
import sys
import os

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.clients.search.tavily_client import TavilyClient


@pytest.mark.asyncio
class TestTavilyArtistSearches:
    """Test Tavily search quality for individual artists."""

    @pytest.fixture
    def tavily_client(self):
        """Create Tavily client instance."""
        api_key = os.getenv("TAVILY_API_KEY")
        if not api_key:
            pytest.skip("TAVILY_API_KEY not set")
        return TavilyClient(api_key)

    @pytest.fixture
    def test_artists(self):
        """Artists from the mock event for testing."""
        return [
            "THE BUG CLUB",
            "BOWL", 
            "CROWS",
            "DAUFØDT",
            "FEMME FUGAZI"
        ]

    async def test_the_bug_club_search(self, tavily_client):
        """Test Tavily search for THE BUG CLUB with various query strategies."""
        artist = "THE BUG CLUB"
        
        # Test basic artist search
        basic_results = await tavily_client.search_async(f"{artist}")
        assert len(basic_results) > 0, f"No results for basic {artist} search"
        
        # Test artist + spotify search
        spotify_results = await tavily_client.search_async(f"{artist} spotify")
        assert len(spotify_results) > 0, f"No results for {artist} spotify search"
        
        # Test artist + biography search
        bio_results = await tavily_client.search_async(f"{artist} biography")
        assert len(bio_results) > 0, f"No results for {artist} biography search"
        
        # Test artist + genre search
        genre_results = await tavily_client.search_async(f"{artist} genre music")
        assert len(genre_results) > 0, f"No results for {artist} genre search"
        
        # Store results for analysis using standardized output
        results = {
            "artist": artist,
            "basic_search": basic_results,
            "spotify_search": spotify_results,
            "biography_search": bio_results,
            "genre_search": genre_results
        }
        
        # Import output manager
        sys.path.append(str(Path(__file__).parent.parent.parent))
        from utils import save_test_output
        
        output_file = save_test_output(
            data=results,
            category="search",
            filename="the_bug_club_searches.json",
            test_name="test_the_bug_club_search",
            subcategory="artist_searches"
        )
            
        print(f"THE BUG CLUB search results saved to {output_file}")

    async def test_bowl_search(self, tavily_client):
        """Test Tavily search for BOWL with various query strategies."""
        artist = "BOWL"
        
        # Test basic artist search
        basic_results = await tavily_client.search_async(f"{artist} band music")
        assert len(basic_results) > 0, f"No results for basic {artist} search"
        
        # Test artist + spotify search  
        spotify_results = await tavily_client.search_async(f"{artist} band spotify")
        assert len(spotify_results) > 0, f"No results for {artist} spotify search"
        
        # Store results for analysis using standardized output
        results = {
            "artist": artist,
            "basic_search": basic_results,
            "spotify_search": spotify_results
        }
        
        from utils import save_test_output
        output_file = save_test_output(
            data=results,
            category="search", 
            filename="bowl_searches.json",
            test_name="test_bowl_search",
            subcategory="artist_searches"
        )
            
        print(f"BOWL search results saved to {output_file}")

    async def test_crows_search(self, tavily_client):
        """Test Tavily search for CROWS with various query strategies."""
        artist = "CROWS"
        
        # Test basic artist search
        basic_results = await tavily_client.search_async(f"{artist} band music")
        assert len(basic_results) > 0, f"No results for basic {artist} search"
        
        # Test artist + spotify search
        spotify_results = await tavily_client.search_async(f"{artist} band spotify")
        assert len(spotify_results) > 0, f"No results for {artist} spotify search"
        
        # Store results for analysis using standardized output
        results = {
            "artist": artist,
            "basic_search": basic_results,
            "spotify_search": spotify_results
        }
        
        from utils import save_test_output
        output_file = save_test_output(
            data=results,
            category="search",
            filename="crows_searches.json", 
            test_name="test_crows_search",
            subcategory="artist_searches"
        )
            
        print(f"CROWS search results saved to {output_file}")

    async def test_daufodt_search(self, tavily_client):
        """Test Tavily search for DAUFØDT with various query strategies."""
        artist = "DAUFØDT"
        
        # Test basic artist search
        basic_results = await tavily_client.search_async(f"{artist}")
        assert len(basic_results) > 0, f"No results for basic {artist} search"
        
        # Test artist + spotify search
        spotify_results = await tavily_client.search_async(f"{artist} spotify")
        assert len(spotify_results) > 0, f"No results for {artist} spotify search"
        
        # Test artist + bandcamp search (common for indie artists)
        bandcamp_results = await tavily_client.search_async(f"{artist} bandcamp")
        assert len(bandcamp_results) > 0, f"No results for {artist} bandcamp search"
        
        # Store results for analysis using standardized output
        results = {
            "artist": artist,
            "basic_search": basic_results,
            "spotify_search": spotify_results,
            "bandcamp_search": bandcamp_results
        }
        
        from utils import save_test_output
        output_file = save_test_output(
            data=results,
            category="search",
            filename="daufodt_searches.json",
            test_name="test_daufodt_search", 
            subcategory="artist_searches"
        )
            
        print(f"DAUFØDT search results saved to {output_file}")

    async def test_femme_fugazi_search(self, tavily_client):
        """Test Tavily search for FEMME FUGAZI with various query strategies."""
        artist = "FEMME FUGAZI"
        
        # Test basic artist search
        basic_results = await tavily_client.search_async(f"{artist}")
        assert len(basic_results) > 0, f"No results for basic {artist} search"
        
        # Test artist + spotify search
        spotify_results = await tavily_client.search_async(f"{artist} spotify")
        assert len(spotify_results) > 0, f"No results for {artist} spotify search"
        
        # Test artist + genre search
        genre_results = await tavily_client.search_async(f"{artist} genre music")
        assert len(genre_results) > 0, f"No results for {artist} genre search"
        
        # Store results for analysis using standardized output
        results = {
            "artist": artist,
            "basic_search": basic_results,
            "spotify_search": spotify_results,
            "genre_search": genre_results
        }
        
        from utils import save_test_output
        output_file = save_test_output(
            data=results,
            category="search",
            filename="femme_fugazi_searches.json",
            test_name="test_femme_fugazi_search",
            subcategory="artist_searches"
        )
            
        print(f"FEMME FUGAZI search results saved to {output_file}")

    async def test_all_artists_search_comparison(self, tavily_client, test_artists):
        """Compare search results across all artists to identify patterns."""
        all_results = {}
        
        for artist in test_artists:
            # Test multiple query strategies for each artist
            basic_results = await tavily_client.search_async(f"{artist}")
            spotify_results = await tavily_client.search_async(f"{artist} spotify")
            genre_results = await tavily_client.search_async(f"{artist} genre")
            
            all_results[artist] = {
                "basic_count": len(basic_results),
                "spotify_count": len(spotify_results), 
                "genre_count": len(genre_results),
                "basic_results": basic_results[:3],  # Store first 3 for analysis
                "spotify_results": spotify_results[:3],
                "genre_results": genre_results[:3]
            }
        
        # Store comparison results using standardized output
        from utils import save_test_output
        output_file = save_test_output(
            data=all_results,
            category="search",
            filename="all_artists_comparison.json",
            test_name="test_all_artists_search_comparison",
            subcategory="artist_searches"
        )
            
        print(f"All artists comparison saved to {output_file}")
        
        # Verify all artists returned results
        for artist, results in all_results.items():
            assert results["basic_count"] > 0, f"No basic search results for {artist}"
            assert results["spotify_count"] > 0, f"No spotify search results for {artist}"


if __name__ == "__main__":
    # Run tests directly
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        print("TAVILY_API_KEY not set, skipping tests")
        exit(0)
        
    client = TavilyClient(api_key)
    artists = ["THE BUG CLUB", "BOWL", "CROWS", "DAUFØDT", "FEMME FUGAZI"]
    
    async def run_all_tests():
        test_instance = TestTavilyArtistSearches()
        
        print("Testing THE BUG CLUB...")
        await test_instance.test_the_bug_club_search(client)
        
        print("Testing BOWL...")
        await test_instance.test_bowl_search(client)
        
        print("Testing CROWS...")
        await test_instance.test_crows_search(client)
        
        print("Testing DAUFØDT...")
        await test_instance.test_daufodt_search(client)
        
        print("Testing FEMME FUGAZI...")
        await test_instance.test_femme_fugazi_search(client)
        
        print("Testing all artists comparison...")
        await test_instance.test_all_artists_search_comparison(client, artists)
        
        print("All Tavily search tests completed!")
    
    asyncio.run(run_all_tests())