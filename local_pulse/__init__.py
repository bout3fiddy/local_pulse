"""Local Pulse compatibility namespace package.

This package allows `local_pulse.*` imports to coexist with legacy `apps.*`
imports during the MAK-236 repository migration.
"""

from __future__ import annotations

import pkgutil
from pathlib import Path

__path__ = pkgutil.extend_path(__path__, __name__)  # type: ignore[name-defined]

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_LOCAL_PULSE_DIR = _REPO_ROOT / "src" / "local_pulse"
_APPS_DIR = _REPO_ROOT / "apps"

if _SRC_LOCAL_PULSE_DIR.is_dir():
    src_namespace_path = str(_SRC_LOCAL_PULSE_DIR)
    if src_namespace_path not in __path__:
        __path__.insert(0, src_namespace_path)

if _APPS_DIR.is_dir():
    apps_namespace_path = str(_APPS_DIR)
    if apps_namespace_path not in __path__:
        __path__.append(apps_namespace_path)
