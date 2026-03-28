"""LLM provider factory."""

from local_pulse.shared.llm_client import LLMClient
from local_pulse.shared.settings import settings


class LLMConfigurationError(RuntimeError):
    """Raised when the LLM provider cannot be configured."""


def create_llm_client(
    *,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float = 30.0,
    max_retries: int | None = None,
) -> LLMClient:
    """Instantiate the configured LLM provider."""
    provider = settings.llm_provider
    if provider == "openrouter":
        from local_pulse.integrations.openrouter.client import OpenRouterClient

        return OpenRouterClient(
            api_key=api_key,
            model=model,
            timeout=timeout,
            max_retries=max_retries,
        )
    raise LLMConfigurationError(f"Unknown LLM provider: {provider!r}")
