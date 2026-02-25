"""
Local Pulse Applications - Microservices Architecture

Four consolidated microservices:
    - ingestion/: Poster detection, vision analysis, and deduplication service
    - enrichment/: Entity enrichment and event description enhancement service
    - frontend/: Web UI for event discovery
    - shared/: Common utilities (entity types, image processing)
"""

from __future__ import annotations

import pkgutil
from pathlib import Path

__path__ = pkgutil.extend_path(__path__, __name__)  # type: ignore[name-defined]

# MAK-236 compatibility bridge: allow legacy `apps.*` imports to resolve modules
# moved into `src/local_pulse/*` during the repo reorganization.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_LOCAL_PULSE_DIR = _REPO_ROOT / "src" / "local_pulse"

if _SRC_LOCAL_PULSE_DIR.is_dir():
    src_namespace_path = str(_SRC_LOCAL_PULSE_DIR)
    if src_namespace_path not in __path__:
        __path__.insert(0, src_namespace_path)
