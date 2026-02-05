"""Compose the agentic system prompt from base template + canonical schema."""

from __future__ import annotations

from pathlib import Path

from apps.agent.pipeline.prepared_bundle_schema import (
    PREPARED_BUNDLE_SCHEMA_TEXT,
    PREPARED_BUNDLE_SCHEMA_VERSION,
)

_BASE_PATH = Path(__file__).with_name("base.txt")


def build_system_prompt() -> str:
    base = _BASE_PATH.read_text(encoding="utf-8")
    prompt = base.replace("{{prepared_bundle_schema_version}}", PREPARED_BUNDLE_SCHEMA_VERSION)
    prompt = prompt.replace("{{prepared_bundle_schema}}", PREPARED_BUNDLE_SCHEMA_TEXT)
    if "{{prepared_bundle_schema}}" in prompt or "{{prepared_bundle_schema_version}}" in prompt:
        raise ValueError("System prompt template placeholders were not fully replaced")
    return prompt


__all__ = ["build_system_prompt"]
