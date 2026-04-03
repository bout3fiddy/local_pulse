"""Multimodal OCR extraction wrapper for images."""

import logging

from local_pulse.integrations.openrouter.client import OpenRouterClient

logger = logging.getLogger(__name__)


def extract_image_text(
    client: OpenRouterClient,
    *,
    base64_image: str,
    prompt: str,
    max_tokens: int | None,
    temperature: float,
    poster_id: str | None = None,
    run_id: str | None = None,
    stage: str | None = None,
) -> str:
    """Invoke the multimodal LLM API for text extraction."""
    logger.info("Extracting text using multimodal model: %s", client.model)
    return client.generate_multimodal(
        prompt=prompt,
        base64_image=base64_image,
        max_tokens=max_tokens,
        temperature=temperature,
        poster_id=poster_id,
        run_id=run_id,
        stage=stage,
    )
