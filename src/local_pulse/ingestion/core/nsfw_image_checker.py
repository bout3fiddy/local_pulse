"""NSFW image safety check for the new publish path.

Single-purpose vision call: classify the primary poster image as safe/unsafe.
This is *not* a vision extractor — we are deliberately not pulling text,
title, lineup, or anything else out of the image. The user provides those
fields directly via the form/CLI.

Uses OpenRouter with the configured ``multimodal_model`` (Gemini 3.1 flash
lite preview by default), in parallel with the text moderator inside
``PublishService``.

Caching: results are cached in-memory by sha256(image_bytes) so a republish
of the exact same image is instant.
"""

import asyncio
import base64
import hashlib
import logging
from collections import OrderedDict

from local_pulse.ingestion.core.safety_moderator import (
    DEFAULT_SAFETY_MAX_TOKENS,
    DEFAULT_SAFETY_TIMEOUT_SECONDS,
    SafetyVerdict,
    _parse_verdict_json,
)
from local_pulse.ingestion.core.safety_prompts import NSFW_IMAGE_PROMPT
from local_pulse.integrations.openrouter.client import OpenRouterClient
from local_pulse.integrations.openrouter.models import (
    OpenRouterAPIError,
    OpenRouterConfigurationError,
)
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

DEFAULT_NSFW_LRU_CAPACITY = 256


class _SimpleLRU:
    """Tiny in-process LRU keyed by sha256."""

    def __init__(self, capacity: int) -> None:
        self._capacity = max(capacity, 1)
        self._items: OrderedDict[str, SafetyVerdict] = OrderedDict()

    def get(self, key: str) -> SafetyVerdict | None:
        if key not in self._items:
            return None
        self._items.move_to_end(key)
        return self._items[key]

    def put(self, key: str, value: SafetyVerdict) -> None:
        if key in self._items:
            self._items.move_to_end(key)
        self._items[key] = value
        if len(self._items) > self._capacity:
            self._items.popitem(last=False)


_default_cache = _SimpleLRU(DEFAULT_NSFW_LRU_CAPACITY)


class NsfwImageChecker:
    """Run a narrow NSFW classifier against a single poster image."""

    def __init__(
        self,
        *,
        client: OpenRouterClient | None = None,
        timeout_seconds: float = DEFAULT_SAFETY_TIMEOUT_SECONDS,
        cache: _SimpleLRU | None = None,
        model: str | None = None,
    ) -> None:
        self._client = client
        self._timeout_seconds = timeout_seconds
        self._cache = cache or _default_cache
        self._model = model or settings.multimodal_model

    def _get_client(self) -> OpenRouterClient:
        if self._client is None:
            try:
                # Force the multimodal model in case it differs from text_model.
                self._client = OpenRouterClient(model=self._model)
            except OpenRouterConfigurationError as exc:
                raise RuntimeError("OpenRouter client unavailable for NSFW image check") from exc
        return self._client

    async def check(self, image_bytes: bytes) -> SafetyVerdict:
        """Return the safety verdict for the primary poster image."""
        if not image_bytes:
            # Publish path will reject for missing media separately.
            return SafetyVerdict.safe()

        digest = hashlib.sha256(image_bytes).hexdigest()
        cached = self._cache.get(digest)
        if cached is not None:
            return cached

        try:
            client = self._get_client()
        except RuntimeError as exc:
            logger.error("NSFW image checker client unavailable: %s", exc)
            verdict = SafetyVerdict.unsafe(
                "nsfw_unavailable",
                "NSFW image checker could not be initialized",
            )
            self._cache.put(digest, verdict)
            return verdict

        try:
            base64_image = base64.b64encode(image_bytes).decode("ascii")
            raw = await asyncio.wait_for(
                client.generate_multimodal_async(
                    NSFW_IMAGE_PROMPT,
                    base64_image,
                    max_tokens=DEFAULT_SAFETY_MAX_TOKENS,
                    temperature=0.0,
                    stage="safety_nsfw_image_check",
                ),
                timeout=self._timeout_seconds,
            )
        except asyncio.TimeoutError:
            logger.warning("NSFW image check timed out")
            verdict = SafetyVerdict.unsafe(
                "nsfw_timeout",
                f"NSFW image check exceeded {self._timeout_seconds}s",
            )
            self._cache.put(digest, verdict)
            return verdict
        except OpenRouterAPIError as exc:
            logger.warning("NSFW image check failed: %s", exc)
            verdict = SafetyVerdict.unsafe("nsfw_error", str(exc))
            self._cache.put(digest, verdict)
            return verdict
        except Exception as exc:  # noqa: BLE001 — fail closed on any unexpected error
            logger.exception("Unexpected NSFW image check failure")
            verdict = SafetyVerdict.unsafe("nsfw_error", str(exc))
            self._cache.put(digest, verdict)
            return verdict

        verdict = _parse_verdict_json(raw)
        self._cache.put(digest, verdict)
        return verdict
