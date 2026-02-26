"""Tests ensuring compiler prompt labels stay compatible with search blob extraction."""

from pathlib import Path
from unittest.mock import patch

from local_pulse.pipeline.enrichment.compiler.pulse_compiler import PROMPT_PATH, PromptLoader

REQUIRED_LABELS = (
    "Date",
    "Time",
    "Price",
    "Ticketing",
    "Venue",
)


def test_compiler_prompt_contains_required_labels() -> None:
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    for label in REQUIRED_LABELS:
        assert f"**{label}:**" in prompt_text


def test_prompt_loader_reads_prompt_with_required_labels() -> None:
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    loader = PromptLoader(prompt_path=PROMPT_PATH)

    with patch.object(Path, "exists", return_value=True), patch.object(
        Path, "read_text", return_value=prompt_text
    ) as read_mock:
        loaded = loader.load()

    read_mock.assert_called_once_with(encoding="utf-8")
    for label in REQUIRED_LABELS:
        assert f"**{label}:**" in loaded
