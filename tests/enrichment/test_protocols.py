"""Tests for enrichment protocol imports and provider registry."""

from local_pulse.pipeline.enrichment.protocols import (
    ContentModeratorProtocol,
    EnrichmentData,
    EnrichmentProviderProtocol,
    EnrichmentProviderRegistry,
    PlacesExtractorProtocol,
    VenueResolverProtocol,
    OrganizerAgentProcessorProtocol,
    OrganizerAgentStorageProtocol,
)
from local_pulse.pipeline.enrichment.provider_registry import (
    EnrichmentProviderRegistry as DirectRegistry,
)


def test_protocols_imports_without_circular_error() -> None:
    """Protocol classes should import without triggering circular import errors."""
    assert ContentModeratorProtocol is not None
    assert PlacesExtractorProtocol is not None
    assert OrganizerAgentProcessorProtocol is not None
    assert OrganizerAgentStorageProtocol is not None
    assert VenueResolverProtocol is not None
    assert EnrichmentProviderProtocol is not None
    assert EnrichmentData is not None


def test_registry_re_export_matches_canonical() -> None:
    """The backward-compatible re-export must resolve to the same class."""
    assert EnrichmentProviderRegistry is DirectRegistry


def test_registry_register_and_query() -> None:
    """Registry should register providers and filter by entity type."""

    class StubProvider:
        provider_name = "stub"

        def can_enrich(self, entity_type: str) -> bool:
            return entity_type == "musical_performer"

        async def enrich(self, entity, **kwargs):
            return None

    registry = EnrichmentProviderRegistry()
    assert len(registry) == 0
    assert not registry

    provider = StubProvider()
    registry.register(provider)

    assert len(registry) == 1
    assert bool(registry)
    assert registry.get_providers_for("musical_performer") == [provider]
    assert registry.get_providers_for("venue") == []
    assert registry.get_all_providers() == [provider]
