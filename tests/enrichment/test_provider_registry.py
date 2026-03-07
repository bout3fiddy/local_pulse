"""Tests for the extracted EnrichmentProviderRegistry module."""

from local_pulse.pipeline.enrichment.provider_registry import EnrichmentProviderRegistry


class _StubProvider:
    """Minimal provider stub for registry tests."""

    def __init__(self, name: str, enrichable_types: frozenset[str]) -> None:
        self._name = name
        self._enrichable_types = enrichable_types

    @property
    def provider_name(self) -> str:
        return self._name

    def can_enrich(self, entity_type: str) -> bool:
        return entity_type in self._enrichable_types


def _music_provider(name: str = "spotify") -> _StubProvider:
    return _StubProvider(name, frozenset({"musical_performer", "dj"}))


def _venue_provider(name: str = "places") -> _StubProvider:
    return _StubProvider(name, frozenset({"venue"}))


class TestEnrichmentProviderRegistry:
    def test_empty_registry_is_falsy(self) -> None:
        registry = EnrichmentProviderRegistry()
        assert len(registry) == 0
        assert not registry

    def test_register_makes_registry_truthy(self) -> None:
        registry = EnrichmentProviderRegistry()
        registry.register(_music_provider())
        assert len(registry) == 1
        assert bool(registry)

    def test_get_providers_for_filters_by_entity_type(self) -> None:
        registry = EnrichmentProviderRegistry()
        music = _music_provider()
        venue = _venue_provider()
        registry.register(music)
        registry.register(venue)

        assert registry.get_providers_for("musical_performer") == [music]
        assert registry.get_providers_for("venue") == [venue]
        assert registry.get_providers_for("organization") == []

    def test_get_all_providers_returns_copy(self) -> None:
        registry = EnrichmentProviderRegistry()
        music = _music_provider()
        registry.register(music)

        all_providers = registry.get_all_providers()
        assert all_providers == [music]
        # Mutating the returned list must not affect the registry
        all_providers.clear()
        assert len(registry) == 1

    def test_multiple_providers_same_entity_type(self) -> None:
        registry = EnrichmentProviderRegistry()
        p1 = _music_provider("spotify")
        p2 = _music_provider("soundcloud")
        registry.register(p1)
        registry.register(p2)

        matching = registry.get_providers_for("dj")
        assert matching == [p1, p2]
