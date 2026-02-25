"""Compatibility shim for MAK-236 service-path migration.

Legacy imports (`apps.enrichment.*`) resolve modules now stored in
`services/enrichment-worker/*`.
"""

from __future__ import annotations

import pkgutil
from pathlib import Path

__path__ = pkgutil.extend_path(__path__, __name__)  # type: ignore[name-defined]

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_SERVICE_DIR = _REPO_ROOT / "services" / "enrichment-worker"

if _SERVICE_DIR.is_dir():
    service_path = str(_SERVICE_DIR)
    if service_path not in __path__:
        __path__.insert(0, service_path)
