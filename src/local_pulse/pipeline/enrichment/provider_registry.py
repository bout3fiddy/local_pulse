"""Concrete registry for enrichment providers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol


class _EnrichableProtocol(Protocol):
    """Minimal protocol for registry usage -- avoids importing protocols.py."""

    @property
    def provider_name(self) -> str: ...

    def can_enrich(self, entity_type: str) -> bool: ...


if TYPE_CHECKING:
    from local_pulse.pipeline.enrichment.protocols import EnrichmentProviderProtocol

    _Provider = EnrichmentProviderProtocol
else:
    _Provider = Any


class EnrichmentProviderRegistry:
    """
    Registry for enrichment providers (OCP compliance).

    Allows registration of providers at runtime without modifying
    the DeepEnrichmentProcessor code. New providers can be added
    by simply registering them.

    Usage:
        registry = EnrichmentProviderRegistry()
        registry.register(SoundCloudEnrichmentProvider(client_id, client_secret))
        registry.register(BandcampEnrichmentProvider())  # Future provider

        # Get all providers that can handle an entity type
        for provider in registry.get_providers_for("musical_performer"):
            result = await provider.enrich(entity)
    """

    def __init__(self) -> None:
        """Initialize empty provider registry."""
        self._providers: list[_Provider] = []

    def register(self, provider: _Provider) -> None:
        """
        Register an enrichment provider.

        @param provider: Provider instance implementing EnrichmentProviderProtocol
        @type provider: EnrichmentProviderProtocol
        """
        self._providers.append(provider)

    def get_providers_for(self, entity_type: str) -> list[_Provider]:
        """
        Get all providers that can enrich the given entity type.

        @param entity_type: Entity type string
        @type entity_type: str
        @return: List of providers that can handle this entity type
        @rtype: list[EnrichmentProviderProtocol]
        """
        return [p for p in self._providers if p.can_enrich(entity_type)]

    def get_all_providers(self) -> list[_Provider]:
        """
        Get all registered providers.

        @return: List of all registered providers
        @rtype: list[EnrichmentProviderProtocol]
        """
        return list(self._providers)

    def __len__(self) -> int:
        """Return number of registered providers."""
        return len(self._providers)

    def __bool__(self) -> bool:
        """Return True if any providers are registered."""
        return bool(self._providers)
