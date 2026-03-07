"""Scoped configuration domain models.

These typed config objects are built once at composition roots and injected
downward.  Leaf modules should import these types for annotations and receive
instances via constructor injection — not import the global ``settings`` proxy.
"""

from local_pulse.shared.config.domains import (
    AnalyticsDomain,
    AuthDomain,
    ConsentCookieDomain,
    DedupeDomain,
    EnrichmentDomain,
    ExternalApiDomain,
    LocaleDomain,
    MediaDomain,
    RuntimeSettingsDomain,
    ServiceUrlsDomain,
    SettingsDomains,
    StorageDomain,
    SupabaseDomain,
)

__all__ = [
    "AnalyticsDomain",
    "AuthDomain",
    "ConsentCookieDomain",
    "DedupeDomain",
    "EnrichmentDomain",
    "ExternalApiDomain",
    "LocaleDomain",
    "MediaDomain",
    "RuntimeSettingsDomain",
    "ServiceUrlsDomain",
    "SettingsDomains",
    "StorageDomain",
    "SupabaseDomain",
]
