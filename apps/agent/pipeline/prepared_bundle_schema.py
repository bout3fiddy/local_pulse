"""Canonical prepared bundle schema used by the agentic orchestrator prompt."""

from __future__ import annotations

import re
from pathlib import Path

_SCHEMA_PATH = (
    Path(__file__).resolve().parents[1] / "prompts" / "system" / "prepared_bundle_schema.txt"
)

PREPARED_BUNDLE_SCHEMA_TEXT = _SCHEMA_PATH.read_text(encoding="utf-8")

_VERSION_MATCH = re.search(r"\"schema_version\"\s*:\s*\"([^\"]+)\"", PREPARED_BUNDLE_SCHEMA_TEXT)
if not _VERSION_MATCH:
    raise ValueError("prepared_bundle_schema.txt is missing schema_version")

PREPARED_BUNDLE_SCHEMA_VERSION = _VERSION_MATCH.group(1)

__all__ = ["PREPARED_BUNDLE_SCHEMA_TEXT", "PREPARED_BUNDLE_SCHEMA_VERSION"]
