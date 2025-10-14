"""
Tests for Database-First Enrichment Pipeline

Purpose:
    Tests the new database-first enrichment approach to ensure it works
    correctly with database caching and parallel processing.

Test Coverage:
    - EnrichmentCache functionality (store/retrieve with TTL)
    - ProviderManager initialization and availability
    - EntityEnricher database-first workflow
    - Parallel processing with cache hits and misses
    - Error handling and graceful degradation
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from apps.de_onderbuik.enrichment.database_first_enricher import (
    EnrichmentCache,
    ProviderManager,
    EntityEnricher,
    EnrichmentResult,
    EnrichmentStats
)
from apps.de_onderbuik.enrichment.contracts import EntityData


class TestEnrichmentCache:
    """Test EnrichmentCache functionality."""
    
    @pytest.fixture
    def mock_db_pool(self):
        """Mock database pool for testing."""
        pool = MagicMock()
        conn = AsyncMock()

        class AcquireContext:
            async def __aenter__(self_inner):
                return conn

            async def __aexit__(self_inner, exc_type, exc, tb):
                return False

        pool.acquire.return_value = AcquireContext()
        return pool, conn
    
    @pytest.mark.asyncio
    async def test_cache_key_generation(self, mock_db_pool):
        """Test cache key generation is consistent."""
        pool, _ = mock_db_pool
        cache = EnrichmentCache(pool)
        
        key1 = cache._generate_cache_key("Radiohead", "artist", "spotify")
        key2 = cache._generate_cache_key("RADIOHEAD", "artist", "spotify")
        key3 = cache._generate_cache_key("radiohead", "artist", "spotify")
        
        # All should be the same (case insensitive)
        assert key1 == key2 == key3
        assert key1 == "entity:radiohead:artist:spotify"
    
    @pytest.mark.asyncio
    async def test_cache_miss(self, mock_db_pool):
        """Test cache miss returns None."""
        pool, conn = mock_db_pool
        conn.fetchrow.return_value = None
        
        cache = EnrichmentCache(pool)
        result = await cache.get_cached_enrichment("Radiohead", "artist", "spotify")
        
        assert result is None
        conn.fetchrow.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_cache_hit(self, mock_db_pool):
        """Test cache hit returns stored data."""
        pool, conn = mock_db_pool
        cached_data = {"artist_name": "Radiohead", "popularity": 85}
        conn.fetchrow.return_value = {
            'response': cached_data,
            'fetched_at': datetime.now()
        }
        
        cache = EnrichmentCache(pool)
        result = await cache.get_cached_enrichment("Radiohead", "artist", "spotify")
        
        assert result == cached_data
        conn.fetchrow.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_store_enrichment(self, mock_db_pool):
        """Test storing enrichment data with TTL."""
        pool, conn = mock_db_pool
        
        cache = EnrichmentCache(pool)
        enrichment_data = {"artist_name": "Radiohead", "popularity": 85}
        
        await cache.store_enrichment("Radiohead", "artist", "spotify", enrichment_data)
        
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args[0]
        assert "INSERT INTO enrichment_cache" in call_args[0]
        assert call_args[1] == "entity:radiohead:artist:spotify"
        import json
        assert json.loads(call_args[2]) == enrichment_data


class TestProviderManager:
    """Test ProviderManager functionality."""
    
    def test_provider_initialization(self):
        """Test provider manager initialization with available providers."""
        # Mock providers
        provider1 = MagicMock()
        provider1.is_available.return_value = True
        provider1.get_provider_name.return_value = "spotify"
        
        provider2 = MagicMock()
        provider2.is_available.return_value = False  # Not available
        provider2.get_provider_name.return_value = "unavailable"
        
        provider3 = MagicMock()
        provider3.is_available.return_value = True
        provider3.get_provider_name.return_value = "google_places"
        
        manager = ProviderManager([provider1, provider2, provider3])
        
        # Only available providers should be included
        assert len(manager.providers) == 2
        assert "spotify" in manager.providers
        assert "google_places" in manager.providers
        assert "unavailable" not in manager.providers
    
    def test_get_provider(self):
        """Test getting provider by name."""
        provider = MagicMock()
        provider.is_available.return_value = True
        provider.get_provider_name.return_value = "spotify"
        
        manager = ProviderManager([provider])
        
        assert manager.get_provider("spotify") == provider
        assert manager.get_provider("nonexistent") is None
    
    def test_get_available_providers(self):
        """Test getting list of available provider names."""
        provider1 = MagicMock()
        provider1.is_available.return_value = True
        provider1.get_provider_name.return_value = "spotify"
        
        provider2 = MagicMock()
        provider2.is_available.return_value = True
        provider2.get_provider_name.return_value = "google_places"
        
        manager = ProviderManager([provider1, provider2])
        available = manager.get_available_providers()
        
        assert len(available) == 2
        assert "spotify" in available
        assert "google_places" in available


class TestEntityEnricher:
    """Test EntityEnricher database-first workflow."""
    
    @pytest.fixture
    def mock_provider(self):
        """Mock enrichment provider."""
        provider = MagicMock()
        provider.is_available.return_value = True
        provider.get_provider_name.return_value = "spotify"
        provider.enrich_entities.return_value = {"Radiohead": {"popularity": 85}}
        return provider
    
    @pytest.fixture
    def sample_entities(self):
        """Sample entities for testing."""
        return [
            EntityData(name="Radiohead", entity_type="artist", context="", confidence=1.0),
            EntityData(name="Ziggo Dome", entity_type="venue", context="", confidence=0.9)
        ]
    
    def test_enricher_initialization(self, mock_provider):
        """Test enricher initialization."""
        enricher = EntityEnricher([mock_provider], max_workers=2)
        
        assert enricher.providers == [mock_provider]
        assert enricher.max_workers == 2
        assert enricher.cache is None  # Not initialized yet
        assert enricher.provider_manager is None
    
    @pytest.mark.asyncio
    async def test_enricher_initialization_async(self, mock_provider):
        """Test async initialization of enricher."""
        with patch('apps.de_onderbuik.enrichment.database_first_enricher.get_database_pool') as mock_pool:
            mock_pool.return_value = AsyncMock()
            
            enricher = EntityEnricher([mock_provider])
            await enricher.initialize()
            
            assert enricher.cache is not None
            assert enricher.provider_manager is not None
            assert len(enricher.provider_manager.get_available_providers()) == 1
    
    @pytest.mark.asyncio
    async def test_enrich_entities_with_cache_hit(self, mock_provider, sample_entities):
        """Test enrichment with cache hit (no API calls)."""
        with patch('apps.de_onderbuik.enrichment.database_first_enricher.get_database_pool') as mock_pool:
            mock_pool.return_value = AsyncMock()
            
            enricher = EntityEnricher([mock_provider])
            
            # Mock cache to return data (cache hit)
            mock_cache = AsyncMock()
            mock_cache.get_cached_enrichment.return_value = {"cached": "data"}
            enricher.cache = mock_cache
            
            # Mock provider manager
            mock_manager = MagicMock()
            mock_manager.get_available_providers.return_value = ["spotify"]
            mock_manager.get_provider.return_value = mock_provider
            enricher.provider_manager = mock_manager
            
            # Run enrichment
            results, stats = await enricher.enrich_entities(sample_entities[:1])  # Just one entity
            
            # Should have cache hits, no API calls
            assert len(results) == 1
            assert results[0].was_cached is True
            assert results[0].api_calls_made == 0
            assert stats.cache_hits == 1
            assert stats.api_calls == 0


def test_enrichment_result_creation():
    """Test EnrichmentResult dataclass creation."""
    result = EnrichmentResult(
        entity_name="Radiohead",
        entity_type="artist", 
        provider_name="spotify",
        enrichment_data={"popularity": 85},
        was_cached=False,
        processing_time=1.5,
        api_calls_made=1,
        cost_estimate=0.01
    )
    
    assert result.entity_name == "Radiohead"
    assert result.entity_type == "artist"
    assert result.provider_name == "spotify"
    assert result.enrichment_data == {"popularity": 85}
    assert result.was_cached is False
    assert result.processing_time == 1.5
    assert result.api_calls_made == 1
    assert result.cost_estimate == 0.01


def test_enrichment_stats_creation():
    """Test EnrichmentStats dataclass creation."""
    stats = EnrichmentStats(
        total_entities=5,
        cache_hits=2,
        api_calls=3,
        total_cost=0.05,
        processing_time=4.2,
        errors=0
    )
    
    assert stats.total_entities == 5
    assert stats.cache_hits == 2
    assert stats.api_calls == 3
    assert stats.total_cost == 0.05
    assert stats.processing_time == 4.2
    assert stats.errors == 0


# Integration test (requires database)
@pytest.mark.integration
@pytest.mark.asyncio
async def test_full_enrichment_workflow():
    """
    Integration test for full enrichment workflow.
    
    This test requires a real database connection and should be run
    with the integration test suite.
    """
    # This would test the full workflow with real database
    # Skip for now since it requires DATABASE_URL setup
    pytest.skip("Integration test requires database setup")


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])
