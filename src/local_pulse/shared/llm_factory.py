"""LLM provider factory."""

from local_pulse.integrations.openrouter.client import OpenRouterClient


def create_llm_client(
    *,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float = 30.0,
    max_retries: int | None = None,
) -> OpenRouterClient:
    """Instantiate an OpenRouterClient with the given configuration."""
    return OpenRouterClient(
        api_key=api_key,
        model=model,
        timeout=timeout,
        max_retries=max_retries,
    )
