"""
Comprehensive Test Suite for Stage 3 Deep Enrichment

Purpose:
    Tests the DeepEnrichmentProcessor class that enriches Top 5 entities
    with caching, Spotify, Google CSE, and filler filtering.

Test Coverage:
    - Top entity selection (importance_score sorting)
    - Entity cache operations (check, store, hit tracking)
    - LLM-based country code extraction (no hardcoded lists)
    - LLM-as-judge filler text detection
    - Full pipeline integration
    - DIP: Provider registry injection
    - OCP: Extensible provider registration
"""

import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.enrichment.config import WorkerConfig
from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
from apps.enrichment.protocols import (
    EnrichmentData,
    EnrichmentProviderProtocol,
    EnrichmentProviderRegistry,
)


@pytest.fixture
def mock_db_pool():
    """Mock database connection pool with proper async context manager."""
    pool = MagicMock()

    # Create async context manager for transaction()
    class TransactionContextManager:
        async def __aenter__(self):
            return None

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    # Use MagicMock for conn so transaction() doesn't return a coroutine
    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.fetch = AsyncMock()
    conn.fetchval = AsyncMock()
    conn.execute = AsyncMock()
    conn.executemany = AsyncMock()
    conn.transaction.return_value = TransactionContextManager()

    # Create a proper async context manager for acquire()
    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    ctx_manager = AcquireContextManager()
    pool.acquire.return_value = ctx_manager

    # Store conn reference for tests that need to modify mock behavior
    pool._mock_conn = conn
    pool._mock_ctx = ctx_manager

    return pool


@pytest.fixture
def mock_config():
    """Mock worker configuration."""
    config = MagicMock(spec=WorkerConfig)
    config.openrouter_api_key = "test_api_key"
    config.multimodal_model = "google/gemini-2.0-flash-lite"
    config.spotify_client_id = None
    config.spotify_client_secret = None
    config.google_cse_api_key = "test_cse_key"
    config.google_cse_id = "test_cse_id"
    config.batch_size = 10
    config.entity_cache_ttl_days = 30
    return config


@pytest.fixture
def sample_vision_data():
    """Sample vision analysis data."""
    return {
        "entities": [
            {
                "name": "Headliner Band",
                "entity_type": "musical_performer",
                "confidence": 0.95,
                "importance_score": 1.0,
                "search_query": "Headliner Band",
            },
            {
                "name": "Opening Act",
                "entity_type": "musical_performer",
                "confidence": 0.90,
                "importance_score": 0.7,
                "search_query": "Opening Act",
            },
            {
                "name": "Tivoli Vredenburg",
                "entity_type": "venue",
                "confidence": 0.95,
                "importance_score": 0.0,
                "search_query": "Tivoli Vredenburg Utrecht",
            },
            {
                "name": "DJ Support",
                "entity_type": "musical_performer",
                "confidence": 0.85,
                "importance_score": 0.5,
                "search_query": "DJ Support",
            },
            {
                "name": "Sponsor Corp",
                "entity_type": "organization",
                "confidence": 0.80,
                "importance_score": 0.1,
                "search_query": "Sponsor Corp",
            },
        ],
        "events": [{"title": "Test Event"}],
        "vision_context": {"event_type": "music"},
        "poster_text": "Test poster text",
        "website_content": "",
    }


@pytest.fixture
def sample_poster_metadata():
    """Sample poster metadata."""
    return {"location_hint": "Utrecht, Netherlands", "region": "NL"}


class TestTopEntitySelection:
    """Test top entity selection logic."""

    def test_get_top_entities_sorts_by_importance(self, mock_db_pool, mock_config):
        """Test that entities are sorted by importance_score."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        entities = [
            {"name": "Low", "entity_type": "musical_performer", "importance_score": 0.3},
            {"name": "High", "entity_type": "musical_performer", "importance_score": 0.9},
            {"name": "Medium", "entity_type": "musical_performer", "importance_score": 0.6},
        ]

        # Use _entity_ranker instead of removed _get_top_entities method
        top, event_entities = processor._entity_ranker.get_top_entities(entities, max_count=2)

        assert len(top) == 2
        assert top[0]["name"] == "High"
        assert top[1]["name"] == "Medium"
        assert len(event_entities) == 0  # No event-type entities

    def test_get_top_entities_excludes_venues(self, mock_db_pool, mock_config):
        """Test that venues are excluded from top entities."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        entities = [
            {"name": "Venue", "entity_type": "venue", "importance_score": 1.0},
            {"name": "Performer", "entity_type": "musical_performer", "importance_score": 0.8},
        ]

        # Use _entity_ranker instead of removed _get_top_entities method
        top, event_entities = processor._entity_ranker.get_top_entities(entities, max_count=5)

        assert len(top) == 1
        assert top[0]["name"] == "Performer"
        assert top[0]["entity_type"] == "musical_performer"

    def test_get_top_entities_respects_max_count(self, mock_db_pool, mock_config):
        """Test that max_count limit is respected."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        entities = [
            {
                "name": f"Entity{i}",
                "entity_type": "musical_performer",
                "importance_score": 0.9 - i * 0.1,
            }
            for i in range(10)
        ]

        # Use _entity_ranker instead of removed _get_top_entities method
        top, event_entities = processor._entity_ranker.get_top_entities(entities, max_count=5)

        assert len(top) == 5


class TestEntityCache:
    """Test entity cache operations via processor's service."""

    @pytest.mark.asyncio
    async def test_cache_hit_returns_cached_data(self, mock_db_pool, mock_config):
        """Test that cache hit returns cached data via entity_cache service."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        cached_data = {
            "id": "cache-id-123",
            "data": {
                "description": "Cached description",
                "spotify": {"url": "https://spotify.com/artist/123"},
            },
            "last_enriched_at": datetime.now() - timedelta(days=1),
            "hit_count": 5,
        }

        async def mock_fetchrow(query, *args):
            mock_row = MagicMock()
            mock_row.__getitem__ = lambda self, key: cached_data.get(key)
            return mock_row

        mock_db_pool._mock_conn.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_db_pool._mock_conn.execute = AsyncMock()

        cached = await processor.entity_cache.get("test entity", "musical_performer", "NL")

        assert cached is not None
        assert cached.data["description"] == "Cached description"

    @pytest.mark.asyncio
    async def test_cache_miss_enriches_and_stores(self, mock_db_pool, mock_config):
        """Test that cache miss triggers enrichment and storage."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        async def mock_fetchrow(query, *args):
            return None

        mock_db_pool._mock_conn.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_db_pool._mock_conn.execute = AsyncMock()

        with patch.object(
            processor, "_run_enrichment_providers", new_callable=AsyncMock
        ) as mock_enrich:
            mock_enrich.return_value = {
                "description": "Enriched description",
                "spotify": {},
                "social_media": {},
            }

            entity = {"name": "Test Entity", "entity_type": "musical_performer"}
            enriched = await processor._enrich_with_cache(entity, "NL")

            assert enriched["from_cache"] is False
            assert enriched["description"] == "Enriched description"
            assert mock_db_pool._mock_conn.execute.called

    def test_is_fresh_checks_age(self, mock_db_pool, mock_config):
        """Test cache freshness check via entity_cache service."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        fresh_time = datetime.now() - timedelta(days=1)
        assert processor.entity_cache.is_fresh(fresh_time) is True

        stale_time = datetime.now() - timedelta(days=31)
        assert processor.entity_cache.is_fresh(stale_time) is False


class TestRegionExtraction:
    """Test region extraction for cache partitioning."""

    def test_extract_region_simple(self, mock_db_pool, mock_config):
        """Test region extraction returns normalized location_hint."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        # Region is now the normalized location_hint (lowercase)
        assert processor._extract_region("Utrecht, Netherlands") == "utrecht, netherlands"
        assert processor._extract_region("Berlin") == "berlin"
        assert processor._extract_region(None) == "global"
        assert processor._extract_region("") == "global"


class TestFillerTextFilter:
    """Test filler text filtering via entity_validator service."""

    def test_is_useful_content_with_spotify(self, mock_db_pool, mock_config):
        """Test that entities with Spotify are always useful."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        enriched_data = {"spotify": {"url": "https://spotify.com/artist/123"}, "description": ""}

        assert processor.entity_validator.has_useful_content(enriched_data) is True

    def test_is_useful_content_without_spotify_is_rejected(self, mock_db_pool, mock_config):
        """Entities without Spotify URL are rejected (social_media alone is not enough)."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        enriched_data = {"social_media": {"website": "https://example.com"}, "description": ""}

        assert processor.entity_validator.has_useful_content(enriched_data) is False

    def test_is_useful_content_rejects_empty(self, mock_db_pool, mock_config):
        """Entities with no Spotify data are rejected."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        enriched_data = {"description": "", "spotify": {}, "social_media": {}}

        assert processor.entity_validator.has_useful_content(enriched_data) is False

    def test_is_useful_content_rejects_spotify_without_url(self, mock_db_pool, mock_config):
        """Entities with Spotify dict but no URL are rejected."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        enriched_data = {"spotify": {"name": "Artist"}, "description": "Some description"}

        assert processor.entity_validator.has_useful_content(enriched_data) is False


class TestDeepEnrichmentIntegration:
    """Test full deep enrichment pipeline."""

    @pytest.mark.asyncio
    async def test_process_full_pipeline(
        self, mock_db_pool, mock_config, sample_vision_data, sample_poster_metadata
    ):
        """Test full deep enrichment pipeline."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        class MockRow(dict):
            pass

        async def mock_fetchrow(query, *args):
            if "vision_analysis" in query:
                return MockRow({
                    "extracted_entities": json.dumps(sample_vision_data["entities"]),
                    "extracted_events": json.dumps(sample_vision_data["events"]),
                    "vision_context": json.dumps(sample_vision_data["vision_context"]),
                    "poster_text": sample_vision_data["poster_text"],
                    "context_document": sample_vision_data.get("context_document", ""),
                })
            elif "posters" in query:
                return MockRow({
                    "location_hint": sample_poster_metadata.get("location_hint"),
                    "region": sample_poster_metadata.get("region"),
                    "user_provided_urls": sample_poster_metadata.get("user_provided_urls"),
                })
            elif "entity_cache" in query:
                return None
            return None

        mock_db_pool._mock_conn.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_db_pool._mock_conn.execute = AsyncMock()

        with patch.object(
            processor, "_run_enrichment_providers", new_callable=AsyncMock
        ) as mock_enrich:
            mock_enrich.return_value = {
                "description": "Test description",
                "spotify": {"url": "https://spotify.com/artist/123"},
                "social_media": {},
                "google_places": {},
            }

            result = await processor.process("test-poster-id")

            assert result.success is True
            assert result.entities_enriched >= 0
            assert result.cache_misses >= 0

    @pytest.mark.asyncio
    async def test_process_no_vision_data(self, mock_db_pool, mock_config):
        """Test processing when vision data is missing."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        mock_db_pool._mock_conn.fetchrow = AsyncMock(return_value=None)

        result = await processor.process("nonexistent-id")

        assert result.success is False
        assert result.error is not None and "No vision data" in result.error

    @pytest.mark.asyncio
    async def test_process_no_entities(self, mock_db_pool, mock_config):
        """Test processing when no entities to enrich."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        # Create mock row class that supports both __getitem__ and dict() conversion
        class MockRow(dict):
            pass

        async def mock_fetchrow(query, *args):
            if "vision_analysis" in query:
                return MockRow({
                    "extracted_entities": json.dumps([]),
                    "extracted_events": json.dumps([]),
                    "vision_context": json.dumps({}),
                    "poster_text": "",
                    "context_document": "",
                })
            elif "posters" in query:
                return MockRow({
                    "location_hint": None,
                    "region": "NL",
                    "user_provided_urls": None,
                })
            return None

        mock_db_pool._mock_conn.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_db_pool._mock_conn.execute = AsyncMock()

        result = await processor.process("test-poster-id")

        assert result.success is True
        assert result.entities_enriched == 0


class TestKnownUrlsPassthrough:
    """Test known_urls.spotify passthrough - skip API calls when user provides URL."""

    @pytest.mark.asyncio
    async def test_skips_spotify_api_when_known_url_provided(self, mock_db_pool, mock_config):
        """When entity has known_urls.spotify, Spotify API should not be called."""
        mock_config.spotify_client_id = "test_id"
        mock_config.spotify_client_secret = "test_secret"

        with patch(
            "apps.enrichment.deep_enrichment.SpotifyExtractor"
        ) as MockSpotifyExtractor:
            mock_spotify = MagicMock()
            MockSpotifyExtractor.return_value = mock_spotify

            processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

            entity = {
                "name": "STRANDED",
                "entity_type": "musical_performer",
                "known_urls": {
                    "spotify": "https://open.spotify.com/artist/0u70yEmZECVD04feDc6WHc"
                },
            }

            result = await processor._run_enrichment_providers(
                entity, region="utrecht", poster_id="test-poster"
            )

            mock_spotify.search_artists.assert_not_called()
            mock_spotify.get_artist_details.assert_not_called()
            assert result["spotify"]["url"] == "https://open.spotify.com/artist/0u70yEmZECVD04feDc6WHc"
            assert result["spotify"]["source"] == "user_provided"

    @pytest.mark.asyncio
    async def test_calls_spotify_api_when_no_known_url(self, mock_db_pool, mock_config):
        """When entity has no known_urls.spotify, Spotify API should be called."""
        mock_config.spotify_client_id = "test_id"
        mock_config.spotify_client_secret = "test_secret"

        with patch(
            "apps.enrichment.deep_enrichment.SpotifyExtractor"
        ) as MockSpotifyExtractor:
            mock_spotify = MagicMock()
            mock_spotify.search_artists.return_value = [
                {"id": "abc123", "name": "STRANDED", "uri": "spotify:artist:abc123", "genres": []}
            ]
            mock_spotify.get_artist_details.return_value = {
                "followers": {"total": 1000},
                "popularity": 50,
                "top_tracks": {"tracks": []},
                "albums": {"items": []},
            }
            mock_spotify.is_spotify_profile_valid.return_value = True
            MockSpotifyExtractor.return_value = mock_spotify

            processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

            entity = {
                "name": "STRANDED",
                "entity_type": "musical_performer",
            }

            result = await processor._run_enrichment_providers(
                entity, region="utrecht", poster_id="test-poster"
            )

            mock_spotify.search_artists.assert_called_once()
            mock_spotify.get_artist_details.assert_called_once()
            assert "url" in result["spotify"]
            assert result["spotify"].get("source") != "user_provided"

    @pytest.mark.asyncio
    async def test_calls_api_when_known_urls_spotify_is_empty_string(self, mock_db_pool, mock_config):
        """When known_urls.spotify is empty string, Spotify API should be called."""
        mock_config.spotify_client_id = "test_id"
        mock_config.spotify_client_secret = "test_secret"

        with patch(
            "apps.enrichment.deep_enrichment.SpotifyExtractor"
        ) as MockSpotifyExtractor:
            mock_spotify = MagicMock()
            mock_spotify.search_artists.return_value = [
                {"id": "abc123", "name": "Artist", "uri": "spotify:artist:abc123", "genres": []}
            ]
            mock_spotify.get_artist_details.return_value = {
                "followers": {"total": 1000},
                "popularity": 50,
                "top_tracks": {"tracks": []},
                "albums": {"items": []},
            }
            mock_spotify.is_spotify_profile_valid.return_value = True
            MockSpotifyExtractor.return_value = mock_spotify

            processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

            entity = {
                "name": "Artist",
                "entity_type": "musical_performer",
                "known_urls": {"spotify": "", "bandcamp": "https://artist.bandcamp.com"},
            }

            await processor._run_enrichment_providers(
                entity, region="global", poster_id="test-poster"
            )

            mock_spotify.search_artists.assert_called_once()

    @pytest.mark.asyncio
    async def test_calls_api_when_known_urls_spotify_is_none(self, mock_db_pool, mock_config):
        """When known_urls.spotify is None, Spotify API should be called."""
        mock_config.spotify_client_id = "test_id"
        mock_config.spotify_client_secret = "test_secret"

        with patch(
            "apps.enrichment.deep_enrichment.SpotifyExtractor"
        ) as MockSpotifyExtractor:
            mock_spotify = MagicMock()
            mock_spotify.search_artists.return_value = [
                {"id": "abc123", "name": "Artist", "uri": "spotify:artist:abc123", "genres": []}
            ]
            mock_spotify.get_artist_details.return_value = {
                "followers": {"total": 1000},
                "popularity": 50,
                "top_tracks": {"tracks": []},
                "albums": {"items": []},
            }
            mock_spotify.is_spotify_profile_valid.return_value = True
            MockSpotifyExtractor.return_value = mock_spotify

            processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

            entity = {
                "name": "Artist",
                "entity_type": "musical_performer",
                "known_urls": {"spotify": None},
            }

            await processor._run_enrichment_providers(
                entity, region="global", poster_id="test-poster"
            )

            mock_spotify.search_artists.assert_called_once()

    @pytest.mark.asyncio
    async def test_calls_api_when_known_url_is_invalid_slug(self, mock_db_pool, mock_config):
        """When known_urls.spotify is an invalid URL (slug instead of ID), Spotify API should be called."""
        mock_config.spotify_client_id = "test_id"
        mock_config.spotify_client_secret = "test_secret"

        with patch(
            "apps.enrichment.deep_enrichment.SpotifyExtractor"
        ) as MockSpotifyExtractor:
            mock_spotify = MagicMock()
            mock_spotify.search_artists.return_value = [
                {
                    "id": "4Z8W4fKeB5YxbusRsdQVPb",
                    "name": "STRANDED",
                    "uri": "spotify:artist:4Z8W4fKeB5YxbusRsdQVPb",
                    "genres": [],
                }
            ]
            mock_spotify.get_artist_details.return_value = {
                "followers": {"total": 1000},
                "popularity": 50,
                "top_tracks": {"tracks": []},
                "albums": {"items": []},
            }
            mock_spotify.is_spotify_profile_valid.return_value = True
            MockSpotifyExtractor.return_value = mock_spotify

            processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

            # This simulates an LLM-hallucinated URL with slug instead of valid Spotify ID
            entity = {
                "name": "STRANDED",
                "entity_type": "musical_performer",
                "known_urls": {
                    "spotify": "https://open.spotify.com/artist/stranded"
                },  # Invalid: slug, not ID
            }

            result = await processor._run_enrichment_providers(
                entity, region="global", poster_id="test-poster"
            )

            # Should fall through to API search because URL is invalid
            mock_spotify.search_artists.assert_called_once()
            mock_spotify.get_artist_details.assert_called_once()
            # Result should have valid Spotify URL from API, not the invalid user-provided one
            assert (
                result["spotify"]["url"]
                == "https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb"
            )
            assert result["spotify"].get("source") != "user_provided"


class TestEnrichmentProviderRegistry:
    """Test EnrichmentProviderRegistry for OCP compliance."""

    def test_empty_registry_returns_no_providers(self):
        """Empty registry returns empty list for any entity type."""
        registry = EnrichmentProviderRegistry()

        assert len(registry) == 0
        assert registry.get_providers_for("musical_performer") == []
        assert registry.get_all_providers() == []

    def test_register_provider_adds_to_registry(self):
        """Registering a provider adds it to the registry."""
        registry = EnrichmentProviderRegistry()
        mock_provider = MagicMock(spec=EnrichmentProviderProtocol)
        mock_provider.provider_name = "test_provider"
        mock_provider.can_enrich.return_value = True

        registry.register(mock_provider)

        assert len(registry) == 1
        assert mock_provider in registry.get_all_providers()

    def test_get_providers_for_filters_by_entity_type(self):
        """Only returns providers that can handle the entity type."""
        registry = EnrichmentProviderRegistry()

        music_provider = MagicMock(spec=EnrichmentProviderProtocol)
        music_provider.provider_name = "music_provider"
        music_provider.can_enrich.side_effect = lambda t: t == "musical_performer"

        venue_provider = MagicMock(spec=EnrichmentProviderProtocol)
        venue_provider.provider_name = "venue_provider"
        venue_provider.can_enrich.side_effect = lambda t: t == "venue"

        registry.register(music_provider)
        registry.register(venue_provider)

        music_providers = registry.get_providers_for("musical_performer")
        venue_providers = registry.get_providers_for("venue")

        assert len(music_providers) == 1
        assert music_providers[0] == music_provider
        assert len(venue_providers) == 1
        assert venue_providers[0] == venue_provider

    def test_registry_is_truthy_when_has_providers(self):
        """Registry bool() returns True when providers registered."""
        registry = EnrichmentProviderRegistry()
        assert not registry

        mock_provider = MagicMock(spec=EnrichmentProviderProtocol)
        registry.register(mock_provider)
        assert registry


class TestDIPProviderInjection:
    """Test Dependency Inversion Principle for provider injection."""

    def test_accepts_injected_provider_registry(self, mock_db_pool, mock_config):
        """Processor accepts injected provider registry (DIP)."""
        registry = EnrichmentProviderRegistry()
        mock_provider = MagicMock(spec=EnrichmentProviderProtocol)
        mock_provider.provider_name = "custom_provider"
        mock_provider.can_enrich.return_value = True
        registry.register(mock_provider)

        processor = DeepEnrichmentProcessor(
            mock_db_pool, mock_config, provider_registry=registry
        )

        assert processor._provider_registry is registry
        assert len(processor._provider_registry) == 1

    def test_creates_default_registry_when_none_injected(self, mock_db_pool, mock_config):
        """Processor creates default registry when none injected."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor._provider_registry is not None
        assert isinstance(processor._provider_registry, EnrichmentProviderRegistry)

    def test_default_registry_includes_spotify_when_configured(self, mock_db_pool, mock_config):
        """Default registry includes Spotify when credentials configured."""
        mock_config.spotify_client_id = "test_id"
        mock_config.spotify_client_secret = "test_secret"

        with patch(
            "apps.enrichment.deep_enrichment.SpotifyExtractor"
        ) as MockSpotifyExtractor:
            mock_spotify = MagicMock()
            MockSpotifyExtractor.return_value = mock_spotify

            processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

            assert len(processor._provider_registry) == 1
            providers = processor._provider_registry.get_providers_for("musical_performer")
            assert len(providers) == 1
            assert providers[0].provider_name == "spotify"

    @pytest.mark.asyncio
    async def test_run_enrichment_uses_registry_providers(self, mock_db_pool, mock_config):
        """_run_enrichment_providers iterates over registry providers."""
        registry = EnrichmentProviderRegistry()

        mock_provider = MagicMock(spec=EnrichmentProviderProtocol)
        mock_provider.provider_name = "spotify"
        mock_provider.can_enrich.return_value = True
        mock_provider.enrich = AsyncMock(
            return_value=EnrichmentData(
                description="Test artist",
                provider_data={"url": "https://spotify.com/artist/123"},
                provider_name="spotify",
            )
        )
        registry.register(mock_provider)

        processor = DeepEnrichmentProcessor(
            mock_db_pool, mock_config, provider_registry=registry
        )

        entity = {"name": "Test Artist", "entity_type": "musical_performer"}
        result = await processor._run_enrichment_providers(entity, region="global")

        mock_provider.enrich.assert_called_once()
        assert result["spotify"]["url"] == "https://spotify.com/artist/123"

    @pytest.mark.asyncio
    async def test_provider_failure_does_not_crash_enrichment(self, mock_db_pool, mock_config):
        """Provider exceptions are logged but don't crash enrichment."""
        registry = EnrichmentProviderRegistry()

        failing_provider = MagicMock(spec=EnrichmentProviderProtocol)
        failing_provider.provider_name = "failing"
        failing_provider.can_enrich.return_value = True
        failing_provider.enrich = AsyncMock(side_effect=Exception("Provider error"))
        registry.register(failing_provider)

        processor = DeepEnrichmentProcessor(
            mock_db_pool, mock_config, provider_registry=registry
        )

        entity = {"name": "Test", "entity_type": "musical_performer"}
        result = await processor._run_enrichment_providers(entity, region="global")

        # Should return empty enriched data, not raise
        assert result["spotify"] == {}
        assert result["description"] == ""


class TestOCPProviderExtensibility:
    """Test Open/Closed Principle - adding providers without modifying code."""

    @pytest.mark.asyncio
    async def test_multiple_providers_can_coexist(self, mock_db_pool, mock_config):
        """Multiple providers can be registered and used together."""
        registry = EnrichmentProviderRegistry()

        spotify_provider = MagicMock(spec=EnrichmentProviderProtocol)
        spotify_provider.provider_name = "spotify"
        spotify_provider.can_enrich.return_value = True
        spotify_provider.enrich = AsyncMock(
            return_value=EnrichmentData(
                description="",
                provider_data={"url": "https://spotify.com/artist/123"},
                provider_name="spotify",
            )
        )

        # Simulate future bandcamp provider
        bandcamp_provider = MagicMock(spec=EnrichmentProviderProtocol)
        bandcamp_provider.provider_name = "bandcamp"
        bandcamp_provider.can_enrich.return_value = True
        bandcamp_provider.enrich = AsyncMock(
            return_value=EnrichmentData(
                description="",
                provider_data={"url": "https://artist.bandcamp.com"},
                provider_name="bandcamp",
            )
        )

        registry.register(spotify_provider)
        registry.register(bandcamp_provider)

        processor = DeepEnrichmentProcessor(
            mock_db_pool, mock_config, provider_registry=registry
        )

        entity = {"name": "Test", "entity_type": "musical_performer"}
        result = await processor._run_enrichment_providers(entity, region="global")

        spotify_provider.enrich.assert_called_once()
        bandcamp_provider.enrich.assert_called_once()
        assert result["spotify"]["url"] == "https://spotify.com/artist/123"
        assert result["social_media"]["bandcamp"]["url"] == "https://artist.bandcamp.com"

    def test_new_provider_can_be_added_at_runtime(self, mock_db_pool, mock_config):
        """New providers can be registered after processor creation."""
        registry = EnrichmentProviderRegistry()
        processor = DeepEnrichmentProcessor(
            mock_db_pool, mock_config, provider_registry=registry
        )

        assert len(processor._provider_registry) == 0

        # Simulate adding a new provider at runtime
        new_provider = MagicMock(spec=EnrichmentProviderProtocol)
        new_provider.provider_name = "new_service"
        new_provider.can_enrich.return_value = True
        processor._provider_registry.register(new_provider)

        assert len(processor._provider_registry) == 1
        assert processor._provider_registry.get_providers_for("any_type")[0] == new_provider
