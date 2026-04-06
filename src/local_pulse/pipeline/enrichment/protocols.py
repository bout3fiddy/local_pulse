"""Protocol definitions for enrichment services."""

from typing import Any, Protocol

from local_pulse.pipeline.enrichment.services.content_moderator import ModerationResult
from local_pulse.pipeline.enrichment.services.organizer_agent_processor import (
    OrganizerAgentContext,
    OrganizerAgentResult,
)


class OrganizerAgentProcessorProtocol(Protocol):
    """Protocol for organizer agent analysis operations."""

    async def analyze(
        self,
        image_path: str,
        context_doc: str,
        context: OrganizerAgentContext | None = None,
    ) -> OrganizerAgentResult: ...


class ContentModeratorProtocol(Protocol):
    """Protocol for content moderation operations."""

    def check(self, vision_result: dict[str, Any]) -> ModerationResult: ...
