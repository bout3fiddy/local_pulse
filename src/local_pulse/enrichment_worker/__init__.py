"""Canonical namespace package for enrichment worker service modules."""

from __future__ import annotations

import pkgutil
from pathlib import Path

__path__ = pkgutil.extend_path(__path__, __name__)  # type: ignore[name-defined]

_SERVICE_DIR = Path(__file__).resolve().parents[3] / "services" / "enrichment-worker"

if _SERVICE_DIR.is_dir():
    service_path = str(_SERVICE_DIR)
    if service_path not in __path__:
        __path__.insert(0, service_path)
