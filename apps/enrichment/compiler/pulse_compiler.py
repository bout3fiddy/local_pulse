"""
Pulse Script Compiler - Stage 3 of the 3-Stage Pipeline

Purpose:
    Transforms enriched context documents into structured Pulse Script markdown
    that renders as rich frontend components. This is the final stage that
    produces human-readable, beautifully formatted event pages.

Architecture:
    1. Load context_document from vision_analysis (already enriched with Spotify data)
    2. Send to LLM with compiler prompt
    3. Store compiled Pulse Script to posters.compiled_pulse_script
    4. Update poster status to "compiled"

Design Decisions:
    - Uses Gemini 3 Flash for best quality/cost balance
    - Prompt is carefully tuned to prevent hallucination and marketing fluff
    - Output is raw Markdown that the frontend interpreter renders
"""

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import asyncpg

from apps.enrichment.compiler.search_blob_extractor import extract_search_blob
from apps.enrichment.config import WorkerConfig
from apps.enrichment.core.openrouter import OpenRouterClient

logger = logging.getLogger(__name__)

# Compiler uses config.text_model (default: google/gemini-3-flash-preview)
COMPILER_TEMPERATURE = 0.3

# Load prompt from file
PROMPT_PATH = Path(__file__).parent / "prompts" / "compiler_agent_prompt.md"


@dataclass
class CompilationResult:
    """
    Result container for Pulse Script compilation.

    @param success: Whether compilation succeeded
    @param poster_id: UUID of compiled poster
    @param pulse_script: Generated Pulse Script markdown (if successful)
    @param processing_time: Total processing time in seconds
    @param error: Error message if failed
    """

    success: bool
    poster_id: str
    pulse_script: Optional[str] = None
    processing_time: float = 0.0
    error: Optional[str] = None


class PulseScriptCompiler:
    """
    Compiles context documents into Pulse Script markdown.

    This is Stage 3 of the enrichment pipeline, producing the final
    human-readable event pages from enriched context documents.
    """

    def __init__(self, db_pool: asyncpg.Pool, config: WorkerConfig):
        """
        Initialize Pulse Script compiler.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        """
        self.db_pool = db_pool
        self.config = config

        # Initialize LLM client with text model from config
        self.openrouter_client = OpenRouterClient(
            api_key=config.openrouter_api_key,
            model=config.text_model,
        )

        # Load compiler prompt
        self.system_prompt = self._load_prompt()

        logger.info("🎨 Pulse Script Compiler initialized")
        logger.info(f"   Model: {config.text_model}")
        logger.info(f"   Prompt: {len(self.system_prompt)} chars")

    def _load_prompt(self) -> str:
        """
        Load compiler prompt from file.

        @return: Compiler system prompt
        @rtype: str
        """
        if not PROMPT_PATH.exists():
            raise FileNotFoundError(f"Compiler prompt not found: {PROMPT_PATH}")

        return PROMPT_PATH.read_text(encoding="utf-8")

    async def compile(
        self,
        poster_id: str,
        *,
        force: bool = False,
        poster_id_for_tracking: Optional[str] = None,
        run_id: Optional[str] = None,
    ) -> CompilationResult:
        """
        Compile a poster's context document into Pulse Script.

        @param poster_id: UUID of poster to compile
        @type poster_id: str
        @param force: If True, recompile even if already compiled
        @type force: bool
        @param poster_id_for_tracking: Poster ID for cost tracking (defaults to poster_id)
        @type poster_id_for_tracking: Optional[str]
        @param run_id: Run ID for cost tracking
        @type run_id: Optional[str]
        @return: CompilationResult with status and output
        @rtype: CompilationResult
        """
        start_time = time.time()
        tracking_poster_id = poster_id_for_tracking or poster_id

        logger.info(f"🎨 Starting Pulse Script compilation for poster_id={poster_id}")

        try:
            # Check if already compiled (unless force)
            if not force:
                existing = await self._get_existing_pulse_script(poster_id)
                if existing:
                    logger.info("   Already compiled, skipping (use force=True to recompile)")
                    return CompilationResult(
                        success=True,
                        poster_id=poster_id,
                        pulse_script=existing,
                        processing_time=time.time() - start_time,
                    )

            # Load context document
            context_doc = await self._load_context_document(poster_id)
            if not context_doc:
                return CompilationResult(
                    success=False,
                    poster_id=poster_id,
                    error="No context document found - run enrichment first",
                    processing_time=time.time() - start_time,
                )

            logger.info(f"   Context document: {len(context_doc)} chars")

            # Build the full prompt
            full_prompt = f"{self.system_prompt}\n\n---\n\n## CONTEXT DOCUMENT\n\n{context_doc}"

            # Call LLM
            logger.info("   Calling LLM compiler...")
            pulse_script = self.openrouter_client.generate_text(
                query=full_prompt,
                temperature=COMPILER_TEMPERATURE,
                poster_id=tracking_poster_id,
                run_id=run_id,
                stage="compile",
            )

            # Clean up output (remove any code fences if present)
            # Must clean BEFORE checking for empty - LLM may return only code fences
            pulse_script = self._clean_output(pulse_script) if pulse_script else ""

            if not pulse_script or not pulse_script.strip():
                return CompilationResult(
                    success=False,
                    poster_id=poster_id,
                    error="LLM returned empty response (or only code fences)",
                    processing_time=time.time() - start_time,
                )

            logger.info(f"   Generated Pulse Script: {len(pulse_script)} chars")

            await self._store_pulse_script(poster_id, pulse_script)
            await self._store_search_blob(poster_id, pulse_script)
            await self._update_poster_status(poster_id, "compiled")

            processing_time = time.time() - start_time
            logger.info(f"✅ Compilation complete ({processing_time:.2f}s)")

            return CompilationResult(
                success=True,
                poster_id=poster_id,
                pulse_script=pulse_script,
                processing_time=processing_time,
            )

        except Exception as e:
            logger.error(f"❌ Compilation failed: {e}", exc_info=True)
            return CompilationResult(
                success=False,
                poster_id=poster_id,
                error=str(e),
                processing_time=time.time() - start_time,
            )

    def _clean_output(self, output: str) -> str:
        """
        Clean LLM output by removing code fences and extra whitespace.

        Only removes code fences if BOTH opening and closing fences are present.
        This prevents corrupting valid markdown that legitimately ends with a code block.

        Handles edge cases where LLM returns only code fences without content:
        - "```" -> ""
        - "```markdown```" -> ""
        - "```\n```" -> ""

        @param output: Raw LLM output
        @type output: str
        @return: Cleaned Pulse Script
        @rtype: str
        """
        output = output.strip()

        # Only remove code fences if BOTH opening and closing are present
        # This prevents corrupting valid markdown that legitimately ends with a code block
        if output.startswith("```") and output.endswith("```"):
            # Find the end of the first line (language tag like ```markdown)
            first_newline = output.find("\n")
            # Remove opening fence (including language tag) and closing fence if newline found
            # Otherwise: LLM returned only fences (e.g., "```markdown```") - return empty string
            output = output[first_newline + 1 : -3] if first_newline > 0 else ""

        return output.strip()

    async def _get_existing_pulse_script(self, poster_id: str) -> Optional[str]:
        """
        Check if poster already has compiled Pulse Script.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Existing Pulse Script or None
        @rtype: Optional[str]
        """
        query = """
            SELECT compiled_pulse_script
            FROM posters
            WHERE poster_id = $1 AND compiled_pulse_script IS NOT NULL
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        return row["compiled_pulse_script"] if row else None

    async def _load_context_document(self, poster_id: str) -> Optional[str]:
        """
        Load context document from vision_analysis.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Context document string or None
        @rtype: Optional[str]
        """
        query = """
            SELECT context_document
            FROM vision_analysis
            WHERE poster_id = $1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row or not row["context_document"]:
            return None

        return row["context_document"]

    async def _store_pulse_script(self, poster_id: str, pulse_script: str) -> None:
        """
        Store compiled Pulse Script to posters table.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param pulse_script: Compiled Pulse Script markdown
        @type pulse_script: str
        """
        query = """
            UPDATE posters
            SET compiled_pulse_script = $1,
                compiled_at = NOW(),
                updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, pulse_script, poster_id)

        logger.debug(f"Stored Pulse Script for poster_id={poster_id}")

    async def _store_search_blob(self, poster_id: str, pulse_script: str) -> None:
        search_blob = extract_search_blob(pulse_script)
        if not search_blob or not search_blob.get("title"):
            logger.warning(f"Could not extract search_blob for poster_id={poster_id}")
            return

        query = """
            UPDATE posters
            SET search_blob = $1::jsonb, updated_at = NOW()
            WHERE poster_id = $2
        """
        async with self.db_pool.acquire() as conn:
            await conn.execute(query, json.dumps(search_blob), poster_id)

        logger.info(
            f"   Stored search_blob: title='{search_blob.get('title')}', city='{search_blob.get('venue_city')}'"
        )

    async def _update_poster_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status in database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value
        @type status: str
        """
        query = """
            UPDATE posters
            SET status = $1, updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, status, poster_id)

        logger.info(f"   Status updated to: {status}")


async def compile_context_document(
    db_pool: asyncpg.Pool,
    config: WorkerConfig,
    poster_id: str,
    *,
    force: bool = False,
) -> CompilationResult:
    """
    Convenience function to compile a single poster's context document.

    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param config: Worker configuration
    @type config: WorkerConfig
    @param poster_id: UUID of poster to compile
    @type poster_id: str
    @param force: If True, recompile even if already compiled
    @type force: bool
    @return: CompilationResult with status and output
    @rtype: CompilationResult
    """
    compiler = PulseScriptCompiler(db_pool, config)
    return await compiler.compile(poster_id, force=force)
