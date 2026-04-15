"""Scoped configuration domain models.

These typed config objects are built once at composition roots and injected
downward.  Leaf modules should import these types for annotations and receive
instances via constructor injection — not import the global ``settings`` proxy.
"""

from local_pulse.shared.config.domains import (
    AuthDomain,
    DedupeDomain,
    ExternalApiDomain,
    LocaleDomain,
    MediaDomain,
    RuntimeSettingsDomain,
    ServiceUrlsDomain,
    StorageDomain,
)

__all__ = [
    "AuthDomain",
    "DedupeDomain",
    "ExternalApiDomain",
    "LocaleDomain",
    "MediaDomain",
    "RuntimeSettingsDomain",
    "ServiceUrlsDomain",
    "StorageDomain",
]
