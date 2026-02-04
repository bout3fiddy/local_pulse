from __future__ import annotations

from typing import Any

from apps.pipeline.enrichment.services.content_moderator import ContentModerator


def moderate_content(vision_result: dict[str, Any]) -> dict[str, Any]:
    moderator = ContentModerator()
    result = moderator.check(vision_result)
    return {
        "is_safe": result.is_safe,
        "rejection_reason": result.rejection_reason,
        "rejection_details": result.rejection_details,
    }


__all__ = ["moderate_content"]
