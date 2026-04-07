"""Text-only safety moderator for the new publish path.

Runs the user-submitted event text through ``text_model`` (Gemini 3.1 flash
lite preview by default — same model the rest of the app uses) and returns
a binary safety verdict + a short rejection reason.

Replaces the vision-coupled moderator in the deleted enrichment pipeline:
the verdict is still LLM-driven but the input is now plain text from the
form/CLI rather than vision_result JSON.

Fail-closed: any timeout, parse error, or transport failure is treated as
"unsafe" so we never accidentally publish unmoderated content.
"""

import asyncio
import json
import logging
from dataclasses import dataclass

from local_pulse.ingestion.core.event_draft_data import EventDraftData
from local_pulse.ingestion.core.safety_prompts import render_safety_text_prompt
from local_pulse.integrations.openrouter.client import OpenRouterClient
from local_pulse.integrations.openrouter.models import (
    OpenRouterAPIError,
    OpenRouterConfigurationError,
)

logger = logging.getLogger(__name__)

DEFAULT_SAFETY_TIMEOUT_SECONDS = 5.0
DEFAULT_SAFETY_MAX_TOKENS = 200


@dataclass(frozen=True)
class SafetyVerdict:
    """Result of a single safety check (text or NSFW image)."""

    is_safe: bool
    reason: str | None = None
    details: str | None = None

    @classmethod
    def safe(cls) -> "SafetyVerdict":
        return cls(is_safe=True, reason=None, details=None)

    @classmethod
    def unsafe(cls, reason: str, details: str | None = None) -> "SafetyVerdict":
        return cls(is_safe=False, reason=reason, details=details)


def _parse_verdict_json(raw: str) -> SafetyVerdict:
    """Parse the LLM JSON blob into a SafetyVerdict.

    Tolerant of leading/trailing whitespace and stray code fences.
    """
    if not raw:
        return SafetyVerdict.unsafe("moderator_empty", "Moderator returned empty response")

    cleaned = raw.strip()
    if cleaned.startswith("```"):
        # Strip leading ``` or ```json fences if a model insists on emitting them.
        first_newline = cleaned.find("\n")
        if first_newline >= 0:
            cleaned = cleaned[first_newline + 1 :]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning("Safety moderator returned invalid JSON: %s", exc)
        return SafetyVerdict.unsafe("moderator_invalid_json", str(exc))

    if not isinstance(payload, dict):
        return SafetyVerdict.unsafe("moderator_invalid_shape", "Expected JSON object")

    is_safe_raw = payload.get("is_safe")
    if not isinstance(is_safe_raw, bool):
        return SafetyVerdict.unsafe(
            "moderator_invalid_shape",
            "Missing is_safe boolean",
        )

    reason_value = payload.get("reason") or None
    details_value = payload.get("details") or None
    if reason_value is not None and not isinstance(reason_value, str):
        reason_value = str(reason_value)
    if details_value is not None and not isinstance(details_value, str):
        details_value = str(details_value)

    if is_safe_raw:
        return SafetyVerdict.safe()
    return SafetyVerdict.unsafe(
        reason_value or "unsafe",
        details_value,
    )


class SafetyModerator:
    """Run text moderation against the user-submitted event JSON."""

    def __init__(
        self,
        *,
        client: OpenRouterClient | None = None,
        timeout_seconds: float = DEFAULT_SAFETY_TIMEOUT_SECONDS,
    ) -> None:
        self._client = client
        self._timeout_seconds = timeout_seconds

    def _get_client(self) -> OpenRouterClient:
        if self._client is None:
            try:
                self._client = OpenRouterClient()
            except OpenRouterConfigurationError as exc:
                raise RuntimeError("OpenRouter client unavailable for safety moderation") from exc
        return self._client

    async def check_text(self, data: EventDraftData) -> SafetyVerdict:
        """Run the text moderator against the user's event JSON."""
        text_blob = data.safety_text_blob().strip()
        if not text_blob:
            # Nothing to moderate; the publish path will reject for missing
            # title separately.
            return SafetyVerdict.safe()

        prompt = render_safety_text_prompt(text_blob)
        try:
            client = self._get_client()
        except RuntimeError as exc:
            logger.error("Safety moderator client unavailable: %s", exc)
            return SafetyVerdict.unsafe(
                "moderator_unavailable",
                "Safety moderator could not be initialized",
            )

        try:
            raw = await asyncio.wait_for(
                client.generate_text_async(
                    prompt,
                    max_tokens=DEFAULT_SAFETY_MAX_TOKENS,
                    temperature=0.0,
                    stage="safety_text_moderation",
                ),
                timeout=self._timeout_seconds,
            )
        except asyncio.TimeoutError:
            logger.warning("Safety text moderation timed out")
            return SafetyVerdict.unsafe(
                "moderator_timeout",
                f"Text moderator exceeded {self._timeout_seconds}s",
            )
        except OpenRouterAPIError as exc:
            logger.warning("Safety text moderation failed: %s", exc)
            return SafetyVerdict.unsafe("moderator_error", str(exc))
        except Exception as exc:  # noqa: BLE001 — fail closed on any unexpected error
            logger.exception("Unexpected safety text moderation failure")
            return SafetyVerdict.unsafe("moderator_error", str(exc))

        return _parse_verdict_json(raw)
