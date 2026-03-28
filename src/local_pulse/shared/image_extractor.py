"""Multimodal OCR extraction wrapper for images."""

import logging
from dataclasses import dataclass

from local_pulse.shared.llm_client import LLMClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImageExtractor:
    """Extract text from base64-encoded images via an LLM provider."""

    client: LLMClient

    def extract_text(
        self,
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
        logger.info("Extracting text using multimodal model: %s", self.client.model)
        return self.client.generate_multimodal(
            prompt=prompt,
            base64_image=base64_image,
            max_tokens=max_tokens,
            temperature=temperature,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
