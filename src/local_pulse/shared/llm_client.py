"""Backward-compatible aliases for the concrete LLM client.

The ``LLMClient`` and ``TextGenerationClient`` Protocols that used to live
here were single-implementation abstractions over ``OpenRouterClient``.
This module now re-exports the concrete class under the old names so that
existing callers continue to work without change while we migrate them.
"""

from local_pulse.integrations.openrouter.client import OpenRouterClient

# Backward-compatible aliases — callers can keep importing these names.
LLMClient = OpenRouterClient
TextGenerationClient = OpenRouterClient

__all__ = ["LLMClient", "TextGenerationClient"]
