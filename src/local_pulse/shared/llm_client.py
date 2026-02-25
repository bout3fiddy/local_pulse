"""Shared LLM client protocols."""

from __future__ import annotations

from typing import Protocol


class TextGenerationClient(Protocol):
    """Protocol for async text generation clients."""

    async def generate_text_async(
        self,
        query: str,
        max_tokens: int | None = None,
        temperature: float = 0.0,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        """Generate text from a prompt."""
        ...


__all__ = ["TextGenerationClient"]
