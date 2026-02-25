"""Compatibility package for public runtime service modules.

MAK-236 moved frontend runtime files to ``services/public-runtime`` while
preserving the ``apps.frontend`` import surface during transition.
"""

from __future__ import annotations

from pathlib import Path

_SERVICE_ROOT = Path(__file__).resolve().parents[2] / "services" / "public-runtime"
if _SERVICE_ROOT.is_dir():
    __path__.append(str(_SERVICE_ROOT))
