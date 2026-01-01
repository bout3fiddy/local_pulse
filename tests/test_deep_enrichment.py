"""Tests for Deep Enrichment services after SRP refactor."""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from apps.enrichment.protocols import EnrichmentData, EnrichmentProviderRegistry
from apps.enrichment.services.entity_cache import CachedEntity
from apps.enrichment.services.entity_enrichment_runner import EntityEnrichmentRunner
from apps.enrichment.services.entity_ranker import EntityRanker
from apps.enrichment.services.entity_validator import EntityValidator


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

        top, event_entities = ranker.get_top_entities(entities, max_count=2)

        assert [e["name"] for e in top] == ["High", "Medium"]
        assert event_entities == []

    def test_get_top_entities_excludes_venues(self) -> None:
        validator = MagicMock(spec=EntityValidator)
        validator.is_title_match.return_value = False
        ranker = EntityRanker(validator)

        entities = [
            {"name": "Venue", "entity_type": "venue", "importance_score": 1.0},
            {"name": "Performer", "entity_type": "musical_performer", "importance_score": 0.8},
        ]

        top, _ = ranker.get_top_entities(entities, max_count=5)

        assert len(top) == 1
        assert top[0]["name"] == "Performer"


class TestEntityEnrichmentRunner:
    @pytest.mark.asyncio
    async def test_enrich_entities_uses_cache_when_fresh(self) -> None:
        entity_cache = MagicMock()
        cached = CachedEntity(
            id="cache-id",
            data={"description": "cached", "spotify": {"url": "spotify"}},
            last_enriched_at=datetime.now() - timedelta(days=1),
            hit_count=1,
        )
        entity_cache.get = AsyncMock(return_value=cached)
        entity_cache.is_fresh.return_value = True
        entity_cache.increment_hit_count = AsyncMock()
        entity_cache.parse_cached_data.return_value = {"description": "cached", "spotify": {}}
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

        enriched, hits, misses = await runner.enrich_entities(entities, region="NL")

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
        provider.provider_name = "spotify"
        provider.enrich = AsyncMock(
            return_value=EnrichmentData(
                description="artist bio",
                provider_data={"url": "spotify"},
                provider_name="spotify",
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

        enriched, hits, misses = await runner.enrich_entities(entities, region="NL")

        assert hits == 0
        assert misses == 1
        assert enriched[0]["from_cache"] is False
        assert enriched[0]["description"] == "artist bio"
        entity_cache.store.assert_awaited_once()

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
        provider.provider_name = "spotify"
        provider.enrich = AsyncMock(side_effect=RuntimeError("provider failed"))

        provider_registry = MagicMock(spec=EnrichmentProviderRegistry)
        provider_registry.get_providers_for.return_value = [provider]

        runner = EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=validator,
            provider_registry=provider_registry,
        )

        entities = [{"name": "Artist", "entity_type": "musical_performer"}]

        enriched, hits, misses = await runner.enrich_entities(entities, region="NL")

        assert hits == 0
        assert misses == 1
        assert enriched[0]["from_cache"] is False
        assert enriched[0]["description"] == ""
