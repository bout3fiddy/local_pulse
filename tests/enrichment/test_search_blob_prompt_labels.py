"""Tests ensuring copywriter structured prompt contains required schema fields."""

from pathlib import Path
from unittest.mock import patch

from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import PROMPT_PATH, _load_prompt

REQUIRED_SCHEMA_FIELDS = (
    "genre_tags",
    "vibe_tags",
    "type_tags",
    "description",
    "description_paragraphs",
    "lineup_text",
    "embed_urls",
    "entity_type",
    "origin",
)


def test_copywriter_prompt_contains_required_schema_fields() -> None:
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    for field in REQUIRED_SCHEMA_FIELDS:
        assert field in prompt_text, f"Missing schema field '{field}' in prompt"


def test_copywriter_prompt_requests_json_output() -> None:
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    assert "JSON" in prompt_text
    assert '"event"' in prompt_text
    assert '"entities"' in prompt_text


def test_load_prompt_reads_prompt_file() -> None:
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")

    with patch.object(Path, "exists", return_value=True), patch.object(
        Path, "read_text", return_value=prompt_text
    ) as read_mock:
        loaded = _load_prompt(PROMPT_PATH)

    read_mock.assert_called_once_with(encoding="utf-8")
    assert "JSON" in loaded
