"""
Content Moderator Service - Single Responsibility for content moderation.

Purpose:
    Handles content moderation checks for organizer agent analysis results.
    Determines if poster content is safe for display.

Responsibilities:
    - Check moderation flags in organizer agent results
    - Determine if content should be rejected
    - Provide rejection details for logging and storage

Design Principles:
    - SRP: Only handles content moderation logic
    - OCP: New moderation rules can be added without changing interface
"""

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ModerationResult:
    """Result of content moderation check."""

    is_safe: bool
    rejection_reason: str | None = None
    rejection_details: str | None = None


class ContentModerator:
    """
    Service for checking content moderation in organizer agent results.

    Extracts moderation flags from organizer agent analysis output and
    determines if the content should be rejected.
    """

    def check(self, vision_result: dict[str, Any]) -> ModerationResult:
        """
        Check content moderation for a vision result.

        @param vision_result: Organizer agent analysis result from LLM
        @return: ModerationResult with safety status and rejection details
        """
        moderation = vision_result.get("moderation", {})
        is_safe = moderation.get("is_safe", True)
        rejection_reason = moderation.get("rejection_reason", "")
        rejection_details = moderation.get("rejection_details", "")

        if not is_safe:
            logger.warning(
                f"❌ Content moderation failed: {rejection_reason} - {rejection_details}"
            )
            return ModerationResult(
                is_safe=False,
                rejection_reason=rejection_reason,
                rejection_details=rejection_details,
            )

        logger.debug("✅ Content moderation passed")
        return ModerationResult(is_safe=True)
