"""Tests for Deep Enrichment services after SRP refactor."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.deep_enrichment import DeepEnrichmentProcessor
from local_pulse.pipeline.enrichment.protocols import EnrichmentData
from local_pulse.pipeline.enrichment.provider_registry import EnrichmentProviderRegistry
from local_pulse.pipeline.enrichment.services.entity_cache import CachedEntity
from local_pulse.pipeline.enrichment.services.entity_enrichment_runner import (
    EnrichmentContext,
    EntityEnrichmentRunner,
)
from local_pulse.pipeline.enrichment.services.entity_ranker import EntityRanker, EntityRankingResult
from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator

POSTER_ID = "poster-123"
RUN_ID = "run-123"
DEFAULT_DB_URL = "postgresql://user:pass@localhost:5432/db"


class TestEntityRanker:
    def test_get_top_entities_sorts_by_importance(self) -> None:
        validator = MagicMock(spec=EntityValidator)
        validator.is_title_match.return_value = False
        ranker = EntityRanker(validator)

        entities = [
            {"name": "Low", "entity_type": "musical_performer", "importance_score": 0.2},
            {"name": "High", "entity_type": "musical_performer", "importance_score": 0.9},
            {"name": "Medium", "entity_type": "musical_performer", "importance_score": 0.6},
        ]

        top = ranker.get_top_entities(entities, max_count=2)

        assert [e["name"] for e in top] == ["High", "Medium"]

    def test_get_top_entities_excludes_venues(self) -> None:
        validator = MagicMock(spec=EntityValidator)
        validator.is_title_match.return_value = False
        ranker = EntityRanker(validator)

        entities = [
            {"name": "Venue", "entity_type": "venue", "importance_score": 1.0},
            {"name": "Performer", "entity_type": "musical_performer", "importance_score": 0.8},
        ]

        top = ranker.get_top_entities(entities, max_count=5)

        assert len(top) == 1
        assert top[0]["name"] == "Performer"

    def test_get_top_entities_dedupes_same_name_with_priority(self) -> None:
        validator = MagicMock(spec=EntityValidator)
        validator.is_title_match.return_value = False
        ranker = EntityRanker(validator)

        entities = [
            {"name": "Artist", "entity_type": "musical_performer", "importance_score": 0.2},
            {"name": "Artist", "entity_type": "musical_performer", "importance_score": 0.9},
            {"name": "Other", "entity_type": "musical_performer", "importance_score": 0.8},
        ]

        top = ranker.get_top_entities(entities, max_count=3, performers=["artist"])

        assert [entity["name"] for entity in top] == ["Artist", "Other"]


class TestEntityEnrichmentRunner:
    @pytest.mark.asyncio
    async def test_enrich_entities_uses_cache_when_fresh(self) -> None:
        entity_cache = MagicMock()
        cached = CachedEntity(
            id="cache-id",
            data={"description": "cached", "soundcloud": {"url": "https://soundcloud.com/cached"}},
            last_enriched_at=datetime.now() - timedelta(days=1),
            hit_count=1,
        )
        entity_cache.get = AsyncMock(return_value=cached)
        entity_cache.is_fresh.return_value = True
        entity_cache.increment_hit_count = AsyncMock()
        entity_cache.parse_cached_data.return_value = {
            "description": "cached",
            "soundcloud": {"url": "https://soundcloud.com/cached"},
        }
        entity_cache.store = AsyncMock()

        validator = MagicMock(spec=EntityValidator)
        validator.has_useful_content.return_value = True

        provider_registry = MagicMock(spec=EnrichmentProviderRegistry)
        provider_registry.get_providers_for.return_value = []

        runner = EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=validator,
            provider_registry=provider_registry,
        )

        entities = [{"name": "Artist", "entity_type": "musical_performer"}]

        enriched, hits, misses = await runner.enrich_entities(
            entities, context=EnrichmentContext(region="NL")
        )

        assert hits == 1
        assert misses == 0
        assert enriched[0]["from_cache"] is True
        entity_cache.increment_hit_count.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_enrich_entities_calls_provider_on_cache_miss(self) -> None:
        entity_cache = MagicMock()
        entity_cache.get = AsyncMock(return_value=None)
        entity_cache.is_fresh.return_value = False
        entity_cache.increment_hit_count = AsyncMock()
        entity_cache.parse_cached_data.return_value = {}
        entity_cache.store = AsyncMock()

        validator = MagicMock(spec=EntityValidator)
        validator.has_useful_content.return_value = True

        provider = MagicMock()
        provider.provider_name = "soundcloud"
        provider.enrich = AsyncMock(
            return_value=EnrichmentData(
                description="artist bio",
                provider_data={"url": "https://soundcloud.com/example"},
                provider_name="soundcloud",
            )
        )

        provider_registry = MagicMock(spec=EnrichmentProviderRegistry)
        provider_registry.get_providers_for.return_value = [provider]

        runner = EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=validator,
            provider_registry=provider_registry,
        )

        entities = [{"name": "Artist", "entity_type": "musical_performer"}]

        enriched, hits, misses = await runner.enrich_entities(
            entities, context=EnrichmentContext(region="NL")
        )

        assert hits == 0
        assert misses == 1
        assert enriched[0]["from_cache"] is False
        assert enriched[0]["description"] == "artist bio"
        assert enriched[0]["soundcloud"]["url"] == "https://soundcloud.com/example"
        entity_cache.store.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_enrich_entities_maps_website_metadata(self) -> None:
        entity_cache = MagicMock()
        entity_cache.get = AsyncMock(return_value=None)
        entity_cache.is_fresh.return_value = False
        entity_cache.increment_hit_count = AsyncMock()
        entity_cache.parse_cached_data.return_value = {}
        entity_cache.store = AsyncMock()

        validator = MagicMock(spec=EntityValidator)
        validator.has_useful_content.return_value = True

        provider = MagicMock()
        provider.provider_name = "website_metadata"
        provider.enrich = AsyncMock(
            return_value=EnrichmentData(
                description="About the collective",
                provider_data={"url": "https://example.com"},
                provider_name="website_metadata",
            )
        )

        provider_registry = MagicMock(spec=EnrichmentProviderRegistry)
        provider_registry.get_providers_for.return_value = [provider]

        runner = EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=validator,
            provider_registry=provider_registry,
        )

        entities = [{"name": "Collective", "entity_type": "organization"}]

        enriched, hits, misses = await runner.enrich_entities(
            entities, context=EnrichmentContext(region="NL")
        )

        assert hits == 0
        assert misses == 1
        assert enriched[0]["social_media"]["website"] == "https://example.com"
        assert enriched[0]["description"] == "About the collective"

    @pytest.mark.asyncio
    async def test_enrich_entities_handles_provider_exception(self) -> None:
        entity_cache = MagicMock()
        entity_cache.get = AsyncMock(return_value=None)
        entity_cache.is_fresh.return_value = False
        entity_cache.increment_hit_count = AsyncMock()
        entity_cache.parse_cached_data.return_value = {}
        entity_cache.store = AsyncMock()

        validator = MagicMock(spec=EntityValidator)
        validator.has_useful_content.return_value = True

        provider = MagicMock()
        provider.provider_name = "soundcloud"
        provider.enrich = AsyncMock(side_effect=RuntimeError("provider failed"))

        provider_registry = MagicMock(spec=EnrichmentProviderRegistry)
        provider_registry.get_providers_for.return_value = [provider]

        runner = EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=validator,
            provider_registry=provider_registry,
        )

        entities = [{"name": "Artist", "entity_type": "musical_performer"}]

        enriched, hits, misses = await runner.enrich_entities(
            entities, context=EnrichmentContext(region="NL")
        )

        assert hits == 0
        assert misses == 1
        assert enriched[0]["from_cache"] is False
        assert enriched[0]["description"] == ""

    @pytest.mark.asyncio
    async def test_enrich_entities_maps_soundcloud_data(self) -> None:
        entity_cache = MagicMock()
        entity_cache.get = AsyncMock(return_value=None)
        entity_cache.is_fresh.return_value = False
        entity_cache.increment_hit_count = AsyncMock()
        entity_cache.parse_cached_data.return_value = {}
        entity_cache.store = AsyncMock()

        validator = MagicMock(spec=EntityValidator)
        validator.has_useful_content.return_value = True

        provider = MagicMock()
        provider.provider_name = "soundcloud"
        provider.enrich = AsyncMock(
            return_value=EnrichmentData(
                description="soundcloud bio",
                provider_data={"url": "https://soundcloud.com/example"},
                provider_name="soundcloud",
            )
        )

        provider_registry = MagicMock(spec=EnrichmentProviderRegistry)
        provider_registry.get_providers_for.return_value = [provider]

        runner = EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=validator,
            provider_registry=provider_registry,
        )

        entities = [{"name": "Artist", "entity_type": "musical_performer"}]

        enriched, hits, misses = await runner.enrich_entities(
            entities, context=EnrichmentContext(region="NL")
        )

        assert hits == 0
        assert misses == 1
        assert enriched[0]["soundcloud"]["url"] == "https://soundcloud.com/example"
        assert enriched[0]["social_media"]["soundcloud"] == "https://soundcloud.com/example"

    @pytest.mark.asyncio
    async def test_enrich_entities_merges_known_urls(self) -> None:
        entity_cache = MagicMock()
        entity_cache.get = AsyncMock(return_value=None)
        entity_cache.is_fresh.return_value = False
        entity_cache.increment_hit_count = AsyncMock()
        entity_cache.parse_cached_data.return_value = {}
        entity_cache.store = AsyncMock()

        validator = MagicMock(spec=EntityValidator)
        validator.has_useful_content.return_value = True

        provider_registry = MagicMock(spec=EnrichmentProviderRegistry)
        provider_registry.get_providers_for.return_value = []

        runner = EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=validator,
            provider_registry=provider_registry,
        )

        entities = [
            {
                "name": "Speaker",
                "entity_type": "organization",
                "known_urls": {"website": "https://example.com"},
            }
        ]

        enriched, hits, misses = await runner.enrich_entities(
            entities, context=EnrichmentContext(region="NL")
        )

        assert hits == 0
        assert misses == 1
        assert enriched[0]["social_media"]["website"] == "https://example.com"


class DummyProviderRegistry:
    def __init__(self, providers: list[object] | None = None) -> None:
        self._providers = providers or []

    def get_all_providers(self) -> list[object]:
        return list(self._providers)


class DummyProvider:
    def __init__(self, extractor: object | None = None) -> None:
        self.provider_name = "soundcloud"
        self.extractor = extractor


class TestDeepEnrichmentProcessorInit:
    def test_init_uses_injected_registry(self) -> None:
        registry = DummyProviderRegistry()
        processor = DeepEnrichmentProcessor(
            db_pool=MagicMock(),
            config=WorkerConfig(database_url=DEFAULT_DB_URL),
            provider_registry=registry,
            entity_cache=MagicMock(),
            entity_validator=MagicMock(),
            entity_ranker=MagicMock(),
            enrichment_runner=MagicMock(),
            entity_store=MagicMock(),
        )

        assert processor._provider_registry is registry


class TestDeepEnrichmentProcessorRegistry:
    def test_create_default_registry_registers_soundcloud_provider(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        created_extractor = object()

        class DummyProviderImpl:
            provider_name = "soundcloud"

            def __init__(self, soundcloud_extractor: object, entity_validator: object) -> None:
                self.extractor = soundcloud_extractor
                self._validator = entity_validator

        monkeypatch.setattr(
            "local_pulse.pipeline.enrichment.deep_enrichment.SoundCloudExtractor",
            lambda client_id, client_secret, timeout: created_extractor,
        )
        monkeypatch.setattr(
            "local_pulse.pipeline.enrichment.deep_enrichment.SoundCloudEnrichmentProvider",
            DummyProviderImpl,
        )

        processor = object.__new__(DeepEnrichmentProcessor)
        processor.entity_validator = MagicMock()

        config = WorkerConfig(
            database_url=DEFAULT_DB_URL,
            soundcloud_client_id="client-id",
            soundcloud_client_secret="client-secret",
            soundcloud_timeout_seconds=15,
        )

        registry = processor._create_default_registry(config)

        providers = registry.get_all_providers()
        provider_names = {provider.provider_name for provider in providers}
        assert "soundcloud" in provider_names
        assert {
            "instagram",
            "event_platform",
            "website_metadata",
            "wikipedia",
        }.issubset(provider_names)

        soundcloud_provider = next(p for p in providers if p.provider_name == "soundcloud")
        assert soundcloud_provider.extractor is created_extractor

    def test_create_default_registry_handles_soundcloud_failure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _raise_error(*args: object, **kwargs: object) -> None:
            raise RuntimeError("boom")

        monkeypatch.setattr(
            "local_pulse.pipeline.enrichment.deep_enrichment.SoundCloudExtractor", _raise_error
        )

        processor = object.__new__(DeepEnrichmentProcessor)
        processor.entity_validator = MagicMock()

        config = WorkerConfig(
            database_url=DEFAULT_DB_URL,
            soundcloud_client_id="client-id",
            soundcloud_client_secret="client-secret",
            soundcloud_timeout_seconds=15,
        )

        registry = processor._create_default_registry(config)

        provider_names = {provider.provider_name for provider in registry.get_all_providers()}
        assert "soundcloud" not in provider_names
        assert {
            "instagram",
            "event_platform",
            "website_metadata",
            "wikipedia",
        }.issubset(provider_names)

    def test_registry_contains_soundcloud_provider(self) -> None:
        extractor = object()
        provider = DummyProvider(extractor=extractor)
        registry = DummyProviderRegistry([provider])

        providers = registry.get_all_providers()
        soundcloud_providers = [p for p in providers if p.provider_name == "soundcloud"]
        assert len(soundcloud_providers) == 1
        assert soundcloud_providers[0].extractor is extractor


class TestDeepEnrichmentProcessorHelpers:
    @pytest.mark.asyncio
    async def test_load_organizer_agent_data_returns_none_when_missing(self) -> None:
        conn = MagicMock()
        conn.fetchrow = AsyncMock(return_value=None)

        class DummyPool:
            @asynccontextmanager
            async def acquire(self):
                yield conn

        processor = object.__new__(DeepEnrichmentProcessor)
        processor.db_pool = DummyPool()

        assert await processor._load_organizer_agent_data(POSTER_ID) is None

    @pytest.mark.asyncio
    async def test_load_organizer_agent_data_parses_json_fields(self) -> None:
        row = {
            "extracted_entities": '[{"name": "Artist", "entity_type": "musical_performer"}]',
            "extracted_events": '[{"title": "Show"}]',
            "vision_context": '{"search_context": "context"}',
            "poster_text": "Poster text",
            "context_document": "Context doc",
        }

        conn = MagicMock()
        conn.fetchrow = AsyncMock(return_value=row)

        class DummyPool:
            @asynccontextmanager
            async def acquire(self):
                yield conn

        processor = object.__new__(DeepEnrichmentProcessor)
        processor.db_pool = DummyPool()

        result = await processor._load_organizer_agent_data(POSTER_ID)

        assert result is not None
        assert result["entities"][0]["name"] == "Artist"
        assert result["events"][0]["title"] == "Show"
        assert result["vision_context"]["search_context"] == "context"
        assert result["poster_text"] == "Poster text"
        assert result["context_document"] == "Context doc"

    @pytest.mark.asyncio
    async def test_load_poster_metadata_returns_dict(self) -> None:
        row = {"location_hint": "Utrecht", "region": "nl", "user_provided_urls": {"a": "b"}}

        conn = MagicMock()
        conn.fetchrow = AsyncMock(return_value=row)

        class DummyPool:
            @asynccontextmanager
            async def acquire(self):
                yield conn

        processor = object.__new__(DeepEnrichmentProcessor)
        processor.db_pool = DummyPool()

        result = await processor._load_poster_metadata(POSTER_ID)

        assert result == row

    @pytest.mark.asyncio
    async def test_load_poster_metadata_returns_none_when_missing(self) -> None:
        conn = MagicMock()
        conn.fetchrow = AsyncMock(return_value=None)

        class DummyPool:
            @asynccontextmanager
            async def acquire(self):
                yield conn

        processor = object.__new__(DeepEnrichmentProcessor)
        processor.db_pool = DummyPool()

        assert await processor._load_poster_metadata(POSTER_ID) is None

    def test_extract_region_uses_global_for_missing_hint(self) -> None:
        processor = object.__new__(DeepEnrichmentProcessor)
        assert processor._extract_region(None) == "global"

    def test_extract_region_normalizes_hint(self) -> None:
        processor = object.__new__(DeepEnrichmentProcessor)
        assert processor._extract_region("  New York ") == "new york"


class TestDeepEnrichmentProcessorExecute:
    @pytest.mark.asyncio
    async def test_execute_returns_error_when_vision_missing(self) -> None:
        processor = object.__new__(DeepEnrichmentProcessor)
        processor._load_organizer_agent_data = AsyncMock(return_value=None)
        processor._load_poster_metadata = AsyncMock()

        result = await processor._execute(POSTER_ID, RUN_ID)

        assert result.success is False
        assert result.error == "No organizer agent data found - run Stage 2 first"

    @pytest.mark.asyncio
    async def test_execute_returns_error_when_poster_missing(self) -> None:
        processor = object.__new__(DeepEnrichmentProcessor)
        processor._load_organizer_agent_data = AsyncMock(return_value={"entities": [], "events": []})
        processor._load_poster_metadata = AsyncMock(return_value=None)

        result = await processor._execute(POSTER_ID, RUN_ID)

        assert result.success is False
        assert result.error == "Poster not found"

    @pytest.mark.asyncio
    async def test_execute_returns_success_when_no_entities_to_enrich(self) -> None:
        processor = object.__new__(DeepEnrichmentProcessor)
        processor._load_organizer_agent_data = AsyncMock(
            return_value={"entities": [], "events": [], "vision_context": {}}
        )
        processor._load_poster_metadata = AsyncMock(return_value={"location_hint": None})
        processor._entity_ranker = MagicMock()
        processor._entity_ranker.rank_entities.return_value = EntityRankingResult(
            top_entities=[],
            candidate_count=0,
        )

        result = await processor._execute(POSTER_ID, RUN_ID)

        assert result.success is True
        assert result.entities_enriched == 0

    @pytest.mark.asyncio
    async def test_execute_enriches_entities_and_stores_results(self) -> None:
        processor = object.__new__(DeepEnrichmentProcessor)
        processor._load_organizer_agent_data = AsyncMock(
            return_value={
                "entities": [
                    {"name": "Artist", "entity_type": "musical_performer"},
                    {"name": "Other", "entity_type": "musical_performer"},
                ],
                "events": [{"title": "Show"}],
                "vision_context": {"search_context": "context"},
                "context_document": "Base doc",
            }
        )
        processor._load_poster_metadata = AsyncMock(
            return_value={"location_hint": "Utrecht", "user_provided_urls": None}
        )
        processor._entity_ranker = MagicMock()
        processor._entity_ranker.rank_entities.return_value = EntityRankingResult(
            top_entities=[{"name": "Artist", "entity_type": "musical_performer"}],
            candidate_count=2,
        )
        processor._enrichment_runner = MagicMock()
        processor._enrichment_runner.enrich_entities = AsyncMock(
            return_value=(
                [{"name": "Artist", "entity_type": "musical_performer"}],
                1,
                0,
            )
        )
        processor._entity_store = MagicMock()
        processor._entity_store.store_entities = AsyncMock()

        result = await processor._execute(POSTER_ID, RUN_ID)

        assert result.success is True
        assert result.entities_enriched == 1
        assert result.cache_hits == 1
        assert result.cache_misses == 0
        processor._entity_store.store_entities.assert_awaited_once()
