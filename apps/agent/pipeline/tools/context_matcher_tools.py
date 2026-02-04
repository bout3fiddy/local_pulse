from __future__ import annotations

from typing import Any

from apps.integrations.openrouter.client import OpenRouterClient
from apps.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate
from apps.shared.settings import settings


async def match_context_candidates(
    *,
    context_document: str,
    entity: dict[str, Any],
    candidates: list[dict[str, Any]],
    poster_id: str | None = None,
) -> dict[str, Any]:
    if not settings.openrouter_api_key:
        return {
            "matches": [],
            "skipped": True,
            "reason": "missing_openrouter_api_key",
        }

    client = OpenRouterClient(
        api_key=settings.openrouter_api_key,
        model=settings.matcher_model,
    )
    gate = ContextMatcherGate(client)
    matches = await gate.match_candidates(
        context_document=context_document,
        entity=entity,
        candidates=candidates,
        poster_id=poster_id,
    )
    return {
        "matches": matches,
        "skipped": False,
        "reason": None,
    }


__all__ = ["match_context_candidates"]
