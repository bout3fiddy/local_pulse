"""
Copywriter Agent - Stage 4 of the Enrichment Pipeline

Purpose:
    Transforms enriched context documents into structured event copy
    stored in typed database columns. This is the final stage that
    produces human-readable event pages from enriched context documents.

Architecture:
    1. Load context_document from vision_analysis (already enriched)
    2. Send to LLM with structured JSON prompt
    3. Parse JSON response into CopywriterOutput models
    4. Store structured data to events + entities tables
    5. Build search_blob from upstream organizer agent data
    6. Update poster status to "compiled"
"""

import json
import logging
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import asyncpg

from local_pulse.pipeline.compiler.indexing_payload import build_indexing_payload
from local_pulse.pipeline.compiler.search_blob import (
    build_search_blob_from_payload,
)
from local_pulse.pipeline.enrichment.config import COPYWRITER_TEMPERATURE, WorkerConfig
from local_pulse.pipeline.enrichment.copywriter.copywriter_output_models import (
    CopywriterOutput,
)
from local_pulse.pipeline.enrichment.repositories.copywriter_repository import CopywriterRepository
from local_pulse.pipeline.enrichment.utils.metrics import increment_metric
from local_pulse.shared.entity_types import PosterResultBase
from local_pulse.integrations.openrouter.client import OpenRouterClient
from local_pulse.shared.llm_factory import create_llm_client

logger = logging.getLogger(__name__)

# Default prompt path — structured JSON output
PROMPT_PATH = Path(__file__).parent / "prompts" / "copywriter_structured_prompt.md"


def _load_prompt(prompt_path: Path = PROMPT_PATH) -> str:
    """Load copywriter prompt from file.

    @raises FileNotFoundError: If prompt file doesn't exist
    """
    if not prompt_path.exists():
        raise FileNotFoundError(f"Copywriter prompt not found: {prompt_path}")
    return prompt_path.read_text(encoding="utf-8")


def _clean_llm_output(output: str) -> str:
    """Clean LLM output by removing code fences and extra whitespace.

    Only removes code fences if BOTH opening and closing fences are present.
    This prevents corrupting valid JSON that legitimately contains backticks.
    """
    output = output.strip()

    # Only remove code fences if BOTH opening and closing are present
    if output.startswith("```") and output.endswith("```"):
        first_newline = output.find("\n")
        # Remove opening fence (including language tag) and closing fence if newline found
        # Otherwise: LLM returned only fences (e.g., "```json```") - return empty string
        output = output[first_newline + 1 : -3] if first_newline > 0 else ""

    return output.strip()


def _parse_structured_output(raw: str) -> CopywriterOutput:
    """Parse LLM JSON response into CopywriterOutput.

    @raises ValueError: If JSON is invalid or doesn't match schema
    """
    cleaned = _clean_llm_output(raw)
    if not cleaned:
        raise ValueError("LLM returned empty response")

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM returned invalid JSON: {e}") from e

    return CopywriterOutput.model_validate(data)


@dataclass
class CopywriterResult(PosterResultBase):
    """
    Result container for copywriter output.

    @param success: Whether copywriting succeeded
    @param poster_id: UUID of processed poster
    @param processing_time: Total processing time in seconds
    @param error: Error message if failed
    """

    @classmethod
    def create_success(
        cls,
        poster_id: str,
        processing_time: float,
    ) -> "CopywriterResult":
        return cls(
            success=True,
            poster_id=poster_id,
            processing_time=processing_time,
        )

    @classmethod
    def create_failure(
        cls,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> "CopywriterResult":
        return cls(
            success=False,
            poster_id=poster_id,
            error=error,
            processing_time=processing_time,
        )


class CopywriterAgent:
    """
    Writes structured event copy from enriched context documents.

    This is Stage 4 of the enrichment pipeline. Outputs structured JSON
    that is parsed into typed database columns.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
        *,
        repository: CopywriterRepository | None = None,
        llm_client: OpenRouterClient | None = None,
        prompt_path: Path = PROMPT_PATH,
    ) -> None:
        self.db_pool = db_pool
        self.config = config
        self.repository = repository or CopywriterRepository(db_pool)
        self.openrouter_client = llm_client or create_llm_client(
            api_key=config.openrouter_api_key,
            model=config.text_model,
        )
        self.system_prompt = _load_prompt(prompt_path)

        logger.info("Copywriter Agent initialized")
        logger.info(f"   Model: {config.text_model}")
        logger.info(f"   Prompt: {len(self.system_prompt)} chars")

    async def _maybe_use_cached_output(
        self,
        poster_id: str,
        *,
        force: bool,
        start_time: float,
    ) -> CopywriterResult | None:
        if force:
            return None
        state = await self.repository.get_copywriter_state(poster_id)
        if state.is_current():
            logger.info("   Output is current, skipping (use force=True to rewrite)")
            return CopywriterResult.create_success(
                poster_id=poster_id,
                processing_time=time.time() - start_time,
            )
        return None

    def _build_prompt(self, context_doc: str) -> str:
        return f"{self.system_prompt}\n\n---\n\n## CONTEXT DOCUMENT\n\n{context_doc}"

    async def _call_copywriter_llm(
        self,
        prompt: str,
        *,
        poster_id: str,
        run_id: str | None,
    ) -> str:
        logger.info("   Calling LLM copywriter...")
        return await self.openrouter_client.generate_text_async(
            query=prompt,
            max_tokens=self.config.copywriter_max_tokens,
            temperature=COPYWRITER_TEMPERATURE,
            poster_id=poster_id,
            run_id=run_id,
            stage="compile",
        )

    async def _build_search_blob(
        self,
        poster_id: str,
        structured_output: CopywriterOutput,
    ) -> dict[str, Any]:
        """Build search_blob from upstream organizer agent data + structured output."""
        events, entities, organizer_context = await self.repository.load_organizer_agent_data(
            poster_id
        )
        venue_data = await self.repository.load_venue_data(poster_id)

        organizer_payload: dict[str, Any] = {}
        if events is not None:
            organizer_payload["events"] = events if isinstance(events, list) else []
        if entities is not None:
            organizer_payload["entities"] = entities if isinstance(entities, list) else []
        if organizer_context is not None:
            organizer_payload["vision_context"] = (
                organizer_context if isinstance(organizer_context, dict) else {}
            )

        payload = build_indexing_payload(
            vision_result=organizer_payload,
            venue_data=venue_data if isinstance(venue_data, dict) else None,
        )

        # Merge copywriter-refined data into the payload so search_blob
        # reflects the final copy, not just pre-enrichment organizer agent data.
        refined = structured_output.event
        payload = replace(
            payload,
            title=refined.title or payload.title,
            genre_tags=refined.genre_tags or payload.genre_tags,
            vibe_tags=refined.vibe_tags or payload.vibe_tags,
            type_tags=refined.type_tags or payload.type_tags,
        )

        # Build search_blob — pass description as pulse_script for full_text extraction
        description_text = structured_output.event.description
        if structured_output.event.description_paragraphs:
            description_text += "\n\n" + "\n\n".join(structured_output.event.description_paragraphs)
        return build_search_blob_from_payload(payload, pulse_script=description_text)

    async def write(
        self,
        poster_id: str,
        *,
        force: bool = False,
        poster_id_for_tracking: str | None = None,
        run_id: str | None = None,
    ) -> CopywriterResult:
        """
        Write structured event copy from a poster's context document.

        @param poster_id: UUID of poster to process
        @param force: If True, rewrite even if already written
        @param poster_id_for_tracking: Poster ID for cost tracking
        @param run_id: Run ID for cost tracking
        @return: CopywriterResult with status
        """
        start_time = time.time()
        tracking_poster_id = poster_id_for_tracking or poster_id

        logger.info(f"Starting copywriter for poster_id={poster_id}")

        try:
            # Check if already written and context unchanged (unless force)
            cached = await self._maybe_use_cached_output(
                poster_id,
                force=force,
                start_time=start_time,
            )
            if cached:
                return cached

            # Load context document
            context_doc = await self.repository.load_context_document(poster_id)
            if not context_doc:
                return CopywriterResult.create_failure(
                    poster_id=poster_id,
                    error="No context document found - run enrichment first",
                    processing_time=time.time() - start_time,
                )

            logger.info(f"   Context document: {len(context_doc)} chars")

            # Build the full prompt and call LLM
            full_prompt = self._build_prompt(context_doc)
            raw_output = await self._call_copywriter_llm(
                full_prompt,
                poster_id=tracking_poster_id,
                run_id=run_id,
            )

            if not raw_output or not raw_output.strip():
                return CopywriterResult.create_failure(
                    poster_id=poster_id,
                    error="LLM returned empty response",
                    processing_time=time.time() - start_time,
                )

            # Parse structured JSON output
            try:
                structured_output = _parse_structured_output(raw_output)
            except ValueError as e:
                logger.warning("Structured parse failed: %s", e)
                increment_metric("copywriter_parse_failures")
                return CopywriterResult.create_failure(
                    poster_id=poster_id,
                    error=f"Failed to parse structured output: {e}",
                    processing_time=time.time() - start_time,
                )

            logger.info(
                "   Parsed structured output: %d entities, %d genre_tags",
                len(structured_output.entities),
                len(structured_output.event.genre_tags),
            )

            # Build search_blob from upstream data
            search_blob = await self._build_search_blob(poster_id, structured_output)

            # Store structured data to events + entities + posters
            event_data = structured_output.event.model_dump(mode="python")
            entities_data = [e.model_dump(mode="python") for e in structured_output.entities]

            await self.repository.store_structured_output(
                poster_id,
                event_data=event_data,
                entities_data=entities_data,
                search_blob=search_blob,
            )

            processing_time = time.time() - start_time
            logger.info(f"Copywriting complete ({processing_time:.2f}s)")

            return CopywriterResult.create_success(
                poster_id=poster_id,
                processing_time=processing_time,
            )

        except Exception as e:
            logger.error(f"Copywriting failed: {e}", exc_info=True)
            return CopywriterResult.create_failure(
                poster_id=poster_id,
                error=str(e),
                processing_time=time.time() - start_time,
            )


async def write_event_copy(
    db_pool: asyncpg.Pool,
    config: WorkerConfig,
    poster_id: str,
    *,
    force: bool = False,
) -> CopywriterResult:
    """Convenience function to write event copy for a single poster."""
    agent = CopywriterAgent(db_pool, config)
    return await agent.write(poster_id, force=force)
