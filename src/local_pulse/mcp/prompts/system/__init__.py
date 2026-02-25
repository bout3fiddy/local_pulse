"""Compose the MCP ingest system prompt from template + canonical schema."""

from __future__ import annotations

import re
from pathlib import Path

_BASE_PATH = Path(__file__).with_name("base.txt")
_SCHEMA_PATH = Path(__file__).with_name("prepared_bundle_schema.txt")

PREPARED_BUNDLE_SCHEMA_TEXT = _SCHEMA_PATH.read_text(encoding="utf-8")

_VERSION_MATCH = re.search(r'"schema_version"\s*:\s*"([^\"]+)"', PREPARED_BUNDLE_SCHEMA_TEXT)
if not _VERSION_MATCH:
    raise ValueError("prepared_bundle_schema.txt is missing schema_version")

PREPARED_BUNDLE_SCHEMA_VERSION = _VERSION_MATCH.group(1)


def build_system_prompt() -> str:
    base = _BASE_PATH.read_text(encoding="utf-8")
    prompt = base.replace("{{prepared_bundle_schema_version}}", PREPARED_BUNDLE_SCHEMA_VERSION)
    prompt = prompt.replace("{{prepared_bundle_schema}}", PREPARED_BUNDLE_SCHEMA_TEXT)
    if "{{prepared_bundle_schema}}" in prompt or "{{prepared_bundle_schema_version}}" in prompt:
        raise ValueError("System prompt template placeholders were not fully replaced")
    return prompt


__all__ = [
    "PREPARED_BUNDLE_SCHEMA_TEXT",
    "PREPARED_BUNDLE_SCHEMA_VERSION",
    "build_system_prompt",
]
