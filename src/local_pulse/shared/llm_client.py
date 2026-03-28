"""Provider-agnostic LLM client protocols."""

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


class LLMClient(Protocol):
    """Full-featured provider-agnostic LLM client protocol.

    Covers sync text, async text, and multimodal generation.
    """

    model: str

    def generate_text(
        self,
        query: str,
        max_tokens: int | None = None,
        temperature: float = 0.7,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str: ...

    async def generate_text_async(
        self,
        query: str,
        max_tokens: int | None = None,
        temperature: float = 0.7,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str: ...

    def generate_multimodal(
        self,
        prompt: str,
        base64_image: str,
        max_tokens: int | None = None,
        temperature: float = 0.7,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str: ...


__all__ = ["LLMClient", "TextGenerationClient"]
