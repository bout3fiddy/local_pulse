"""Compatibility package for admin analytics service modules.

MAK-236 moved service files to ``services/admin-platform`` while preserving the
``apps.admin_platform`` import surface during transition.
"""

from __future__ import annotations

from pathlib import Path

_SERVICE_ROOT = Path(__file__).resolve().parents[2] / "services" / "admin-platform"
if _SERVICE_ROOT.is_dir():
    __path__.append(str(_SERVICE_ROOT))
