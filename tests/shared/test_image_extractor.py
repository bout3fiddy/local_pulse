"""Tests for extract_image_text function."""

from unittest.mock import MagicMock

from local_pulse.shared.image_extractor import extract_image_text


def test_extract_image_text_delegates_to_openrouter() -> None:
    client = MagicMock()
    client.model = "vision-model"
    client.generate_multimodal.return_value = "extracted"

    result = extract_image_text(
        client,
        base64_image="abc",
        prompt="Extract",
        max_tokens=120,
        temperature=0.3,
        poster_id="poster-1",
        run_id="run-1",
        stage="vision",
    )

    assert result == "extracted"
    client.generate_multimodal.assert_called_once_with(
        prompt="Extract",
        base64_image="abc",
        max_tokens=120,
        temperature=0.3,
        poster_id="poster-1",
        run_id="run-1",
        stage="vision",
    )
