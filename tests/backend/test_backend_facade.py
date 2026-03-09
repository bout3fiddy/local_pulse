"""Tests for the backend facade re-export surface.

Verifies that the facade modules under ``local_pulse.backend`` expose
the exact symbols that MCP and other consumers depend on, and that
those symbols are the canonical originals (same identity, not copies).
"""

from __future__ import annotations

# ── database facade ──────────────────────────────────────────────────


def test_database_facade_exports_db_singleton():
    from local_pulse.backend.database import db

    assert db is not None
    # Must be the exact same object as the original singleton
    from local_pulse.public_runtime.database import db as original_db

    assert db is original_db


def test_database_facade_exports_database_class():
    from local_pulse.backend.database import Database
    from local_pulse.public_runtime.database import Database as OriginalDatabase

    assert Database is OriginalDatabase


# ── event serialization facade ───────────────────────────────────────


def test_event_serialization_facade_exports_serialize_event_detail():
    from local_pulse.backend.event_serialization import serialize_event_detail
    from local_pulse.public_runtime.services.serialization_service import (
        serialize_event_detail as original,
    )

    assert serialize_event_detail is original


# ── url_service facade ───────────────────────────────────────────────


def test_url_service_facade_exports_to_absolute_url():
    from local_pulse.backend.url_service import to_absolute_url
    from local_pulse.public_runtime.services.seo_url_service import (
        to_absolute_url as original,
    )

    assert to_absolute_url is original


def test_url_service_facade_exports_build_event_path_from_detail():
    from local_pulse.backend.url_service import build_event_path_from_detail
    from local_pulse.public_runtime.services.seo_url_service import (
        build_event_path_from_detail as original,
    )

    assert build_event_path_from_detail is original


def test_url_service_facade_exports_build_event_path_from_search_blob():
    from local_pulse.backend.url_service import build_event_path_from_search_blob
    from local_pulse.public_runtime.services.seo_url_service import (
        build_event_path_from_search_blob as original,
    )

    assert build_event_path_from_search_blob is original


# ── time_utils facade ────────────────────────────────────────────────


def test_time_utils_facade_exports_resolve_timezone_name():
    from local_pulse.backend.time_utils import resolve_timezone_name
    from local_pulse.public_runtime.utils.time_window import (
        resolve_timezone_name as original,
    )

    assert resolve_timezone_name is original


def test_time_utils_resolve_timezone_name_returns_utc_for_none():
    from local_pulse.backend.time_utils import resolve_timezone_name

    assert resolve_timezone_name(None) == "UTC"


def test_time_utils_resolve_timezone_name_valid():
    from local_pulse.backend.time_utils import resolve_timezone_name

    assert resolve_timezone_name("Europe/Amsterdam") == "Europe/Amsterdam"


def test_time_utils_resolve_timezone_name_invalid():
    import pytest

    from local_pulse.backend.time_utils import resolve_timezone_name

    with pytest.raises(ValueError, match="Invalid timezone"):
        resolve_timezone_name("Not/A/Real/Zone")


# ── models facade ────────────────────────────────────────────────────


def test_models_facade_exports_event_detail():
    from local_pulse.backend.models import EventDetail
    from local_pulse.public_runtime.models import EventDetail as OriginalEventDetail

    assert EventDetail is OriginalEventDetail


def test_models_facade_exports_event_summary():
    from local_pulse.backend.models import EventSummary
    from local_pulse.public_runtime.models import EventSummary as OriginalEventSummary

    assert EventSummary is OriginalEventSummary


# ── MCP no longer imports public_runtime ─────────────────────────────


def test_mcp_modules_do_not_import_public_runtime_directly():
    """Verify the boundary invariant: no MCP module imports public_runtime."""
    import pathlib

    mcp_root = pathlib.Path(__file__).resolve().parents[2] / "src" / "local_pulse" / "mcp"
    violations: list[str] = []
    for py_file in mcp_root.rglob("*.py"):
        text = py_file.read_text()
        for line_no, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if (
                "from local_pulse.public_runtime" in stripped
                or "import local_pulse.public_runtime" in stripped
            ):
                violations.append(f"{py_file.relative_to(mcp_root)}:{line_no}: {stripped}")

    assert violations == [], (
        "MCP modules must not import public_runtime directly. Violations:\n" + "\n".join(violations)
    )
