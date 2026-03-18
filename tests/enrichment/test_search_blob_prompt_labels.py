"""Tests ensuring copywriter prompt labels stay compatible with search blob extraction."""

from pathlib import Path
from unittest.mock import patch

from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import PROMPT_PATH, _load_prompt

REQUIRED_LABELS = (
    "Date",
    "Time",
    "Price",
    "Ticketing",
    "Venue",
)


def test_copywriter_prompt_contains_required_labels() -> None:
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    for label in REQUIRED_LABELS:
        assert f"**{label}:**" in prompt_text


def test_load_prompt_reads_prompt_with_required_labels() -> None:
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")

    with patch.object(Path, "exists", return_value=True), patch.object(
        Path, "read_text", return_value=prompt_text
    ) as read_mock:
        loaded = _load_prompt(PROMPT_PATH)

    read_mock.assert_called_once_with(encoding="utf-8")
    for label in REQUIRED_LABELS:
        assert f"**{label}:**" in loaded
