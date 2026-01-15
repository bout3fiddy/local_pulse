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
import re
import time
from dataclasses import dataclass
from pathlib import Path

import asyncpg

from apps.frontend.services.slug_service import create_slug
from apps.integrations.openrouter.client import OpenRouterClient
from apps.pipeline.compiler.search_blob_extractor import extract_search_blob
from apps.pipeline.enrichment.compiler.artist_credit import ArtistCredit
from apps.pipeline.enrichment.compiler.spotify_dedupe import (
    collect_spotify_variants,
    dedupe_url_lines,
    insert_headliner_url,
    strip_non_headliner_spotify,
)
from apps.pipeline.enrichment.config import COMPILER_TEMPERATURE, WorkerConfig
from apps.pipeline.enrichment.repositories.compiler_repository import CompilerRepository
from apps.pipeline.enrichment.utils.metrics import increment_metric
from apps.shared.entity_types import PosterResultBase

logger = logging.getLogger(__name__)

# Default prompt path
PROMPT_PATH = Path(__file__).parent / "prompts" / "compiler_agent_prompt.md"
HEADLINER_SECTION_PATTERN = re.compile(r"=== HEADLINER ===(.*?)(?=\n===|\Z)", re.DOTALL)
SPOTIFY_URL_PATTERN = re.compile(r"Spotify URL:\s*(\S+)", re.IGNORECASE)
ENTITY_SEPARATOR = "## Entity:"
ARTIST_CREDIT_PROMPT = """You are extracting artist credits from a context document.
Return JSON only. No markdown. No code fences.

Rules:
- Only include visual art / illustration / design / poster / creative direction credits explicitly stated in the context document.
- Do not infer or guess from performer names, lineup entries, venue info, or general descriptions.
- Output credits only: names, roles, and links. Do not add bios or stylistic descriptions.
- Keep the artist name exactly as written in the document.
- If a role label is present, use it as the role string exactly as written.
- Role must be a short label (e.g., Artwork, Illustration, Visuals, Design, Poster Art, Creative Direction), not a sentence.
- If the role is not explicitly stated, set "role" to null.
- If URLs are present, capture the full URL as written in the context document.
  - instagram_url: only instagram.com URLs
  - website_url: any other official site URL
- If no explicit credit is present, return {"credits": []}.

Output schema:
{"credits":[{"name":"", "role":null, "instagram_url":null, "website_url":null}]}
"""


class PromptLoader:
    """
    Handles loading prompts from filesystem.

    Single responsibility: file I/O for prompt loading.
    """

    def __init__(self, prompt_path: Path = PROMPT_PATH) -> None:
        """
        Initialize the prompt loader.

        @param prompt_path: Path to the compiler prompt file
        @type prompt_path: Path
        """
        self.prompt_path = prompt_path

    def load(self) -> str:
        """
        Load compiler prompt from file.

        @return: Compiler system prompt
        @rtype: str
        @raises FileNotFoundError: If prompt file doesn't exist
        """
        if not self.prompt_path.exists():
            raise FileNotFoundError(f"Compiler prompt not found: {self.prompt_path}")

        return self.prompt_path.read_text(encoding="utf-8")


class OutputCleaner:
    """
    Handles cleaning LLM output by removing code fences and extra whitespace.

    Single responsibility: text processing for output cleaning.
    """

    def clean(self, output: str) -> str:
        """
        Clean LLM output by removing code fences and extra whitespace.

        Only removes code fences if BOTH opening and closing fences are present.
        This prevents corrupting valid markdown that legitimately ends with a code block.

        Handles edge cases where LLM returns only code fences without content:
        - "```" -> ""
        - "```markdown```" -> ""
        - "```\\n```" -> ""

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


@dataclass
class CompilationResult(PosterResultBase):
    """
    Result container for Pulse Script compilation.

    @param success: Whether compilation succeeded
    @param poster_id: UUID of compiled poster
    @param pulse_script: Generated Pulse Script markdown (if successful)
    @param processing_time: Total processing time in seconds
    @param error: Error message if failed
    """

    pulse_script: str | None = None

    @classmethod
    def create_success(
        cls,
        poster_id: str,
        pulse_script: str,
        processing_time: float,
    ) -> "CompilationResult":
        """
        Factory method for successful compilation result.

        @param poster_id: UUID of compiled poster
        @param pulse_script: Generated Pulse Script markdown
        @param processing_time: Total processing time in seconds
        @return: CompilationResult with success=True
        """
        return cls(
            success=True,
            poster_id=poster_id,
            pulse_script=pulse_script,
            processing_time=processing_time,
        )

    @classmethod
    def create_failure(
        cls,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> "CompilationResult":
        """
        Factory method for failed compilation result.

        @param poster_id: UUID of compiled poster
        @param error: Error message describing the failure
        @param processing_time: Total processing time in seconds
        @return: CompilationResult with success=False
        """
        return cls(
            success=False,
            poster_id=poster_id,
            error=error,
            processing_time=processing_time,
        )


class PulseScriptCompiler:
    """
    Compiles context documents into Pulse Script markdown.

    This is Stage 3 of the enrichment pipeline, producing the final
    human-readable event pages from enriched context documents.

    Orchestrates: PromptLoader, OutputCleaner, LLM client, and repository.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
        *,
        repository: CompilerRepository | None = None,
        llm_client: OpenRouterClient | None = None,
        prompt_loader: PromptLoader | None = None,
        output_cleaner: OutputCleaner | None = None,
    ) -> None:
        """
        Initialize Pulse Script compiler.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        @param repository: Optional compiler repository (injected for testing)
        @type repository: CompilerRepository | None
        @param llm_client: Optional LLM client (injected for testing)
        @type llm_client: OpenRouterClient | None
        @param prompt_loader: Optional prompt loader (injected for testing)
        @type prompt_loader: PromptLoader | None
        @param output_cleaner: Optional output cleaner (injected for testing)
        @type output_cleaner: OutputCleaner | None
        """
        self.db_pool = db_pool
        self.config = config

        # Use injected dependencies or create defaults
        self.repository = repository or CompilerRepository(db_pool)
        self.openrouter_client = llm_client or OpenRouterClient(
            api_key=config.openrouter_api_key,
            model=config.text_model,
        )
        self._prompt_loader = prompt_loader or PromptLoader()
        self._output_cleaner = output_cleaner or OutputCleaner()

        # Load compiler prompt
        self.system_prompt = self._prompt_loader.load()

        logger.info("🎨 Pulse Script Compiler initialized")
        logger.info(f"   Model: {config.text_model}")
        logger.info(f"   Prompt: {len(self.system_prompt)} chars")

    def _extract_headliner_spotify_url(self, context_doc: str) -> str | None:
        """Extract headliner Spotify URL from context document."""
        if not context_doc:
            return None
        match = HEADLINER_SECTION_PATTERN.search(context_doc)
        if not match:
            return None
        section = match.group(1)
        url_match = SPOTIFY_URL_PATTERN.search(section or "")
        if not url_match:
            return None
        return url_match.group(1).strip()

    def _dedupe_headliner_spotify(self, pulse_script: str, headliner_url: str | None) -> str:
        """Remove duplicate headliner Spotify URLs, preserving main event usage."""
        if not pulse_script or not headliner_url:
            return pulse_script

        variants = collect_spotify_variants(headliner_url)
        occurrence_count = sum(pulse_script.count(url) for url in variants)
        if occurrence_count > 1:
            increment_metric("duplicate_spotify_embed", occurrence_count - 1)

        if ENTITY_SEPARATOR not in pulse_script:
            main_content = insert_headliner_url(pulse_script, headliner_url)
            main_content = strip_non_headliner_spotify(main_content, variants)
            return dedupe_url_lines(main_content, variants, keep_first=True)

        main_content, entity_block = pulse_script.split(ENTITY_SEPARATOR, 1)
        if not any(url in main_content for url in variants):
            main_content = insert_headliner_url(main_content, headliner_url)

        main_content = strip_non_headliner_spotify(main_content, variants)
        main_deduped = dedupe_url_lines(main_content, variants, keep_first=True)
        entity_deduped = dedupe_url_lines(
            f"{ENTITY_SEPARATOR}{entity_block}",
            variants,
            keep_first=False,
        )

        return main_deduped + entity_deduped

    async def _maybe_use_cached_compilation(
        self,
        poster_id: str,
        *,
        force: bool,
        start_time: float,
    ) -> CompilationResult | None:
        if force:
            return None
        state = await self.repository.get_compilation_state(poster_id)
        if state.is_current():
            logger.info("   Compilation is current, skipping (use force=True to recompile)")
            return CompilationResult.create_success(
                poster_id=poster_id,
                pulse_script=state.compiled_pulse_script or "",
                processing_time=time.time() - start_time,
            )
        return None

    def _build_prompt(self, context_doc: str) -> str:
        return f"{self.system_prompt}\n\n---\n\n## CONTEXT DOCUMENT\n\n{context_doc}"

    def _build_artist_credit_prompt(self, context_doc: str) -> str:
        return f"{ARTIST_CREDIT_PROMPT}\n\n---\n\n## CONTEXT DOCUMENT\n\n{context_doc}"

    async def _call_compiler_llm(
        self,
        prompt: str,
        *,
        poster_id: str,
        run_id: str | None,
    ) -> str:
        logger.info("   Calling LLM compiler...")
        return await self.openrouter_client.generate_text_async(
            query=prompt,
            max_tokens=self.config.compiler_max_tokens,
            temperature=COMPILER_TEMPERATURE,
            poster_id=poster_id,
            run_id=run_id,
            stage="compile",
        )

    async def _call_artist_credit_llm(
        self,
        prompt: str,
        *,
        poster_id: str,
        run_id: str | None,
    ) -> str:
        logger.info("   Calling LLM for artist credits...")
        return await self.openrouter_client.generate_text_async(
            query=prompt,
            max_tokens=self.config.compiler_max_tokens,
            temperature=COMPILER_TEMPERATURE,
            poster_id=poster_id,
            run_id=run_id,
            stage="compile_artist_credits",
        )

    @staticmethod
    def _extract_json_object(value: str) -> str | None:
        start = value.find("{")
        end = value.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        return value[start : end + 1]

    @staticmethod
    def _normalize_credit_url(value: str | None) -> str | None:
        if not isinstance(value, str):
            return None
        cleaned = value.strip()
        return cleaned or None

    def _parse_artist_credit_payload(self, payload: str) -> list[dict[str, str | None]]:
        cleaned = self._output_cleaner.clean(payload) if payload else ""
        if not cleaned:
            return []

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            extracted = self._extract_json_object(cleaned)
            if not extracted:
                logger.warning("Artist credit response missing JSON object; skipping credits.")
                return []
            try:
                parsed = json.loads(extracted)
            except json.JSONDecodeError:
                logger.warning("Artist credit response invalid JSON; skipping credits.")
                return []

        if not isinstance(parsed, dict):
            logger.warning("Artist credit response is not a JSON object; skipping credits.")
            return []

        credits = parsed.get("credits")
        if not isinstance(credits, list):
            logger.warning("Artist credit response missing credits list; skipping credits.")
            return []

        normalized: list[dict[str, str | None]] = []
        for entry in credits:
            if isinstance(entry, str):
                name = entry.strip()
                role: str | None = None
                instagram_url: str | None = None
                website_url: str | None = None
            elif isinstance(entry, dict):
                name_value = entry.get("name")
                role_value = entry.get("role")
                instagram_value = entry.get("instagram_url")
                website_value = entry.get("website_url")
                if not isinstance(name_value, str):
                    continue
                name = name_value.strip()
                role = (
                    role_value.strip()
                    if isinstance(role_value, str) and role_value.strip()
                    else None
                )
                instagram_url = self._normalize_credit_url(instagram_value)
                website_url = self._normalize_credit_url(website_value)
            else:
                continue

            if not name:
                continue

            normalized.append(
                {
                    "name": name,
                    "role": role,
                    "instagram_url": instagram_url,
                    "website_url": website_url,
                }
            )

        return normalized

    @staticmethod
    def _validate_credit_url(
        context_lower: str,
        url: str | None,
        *,
        required_domain: str | None = None,
    ) -> str | None:
        if not url:
            return None
        cleaned = url.strip()
        if not cleaned:
            return None
        lowered = cleaned.lower()
        if required_domain and required_domain not in lowered:
            return None
        if lowered not in context_lower:
            return None
        return cleaned

    async def _infer_artist_credits(
        self,
        context_doc: str,
        *,
        poster_id: str,
        run_id: str | None,
    ) -> list[ArtistCredit]:
        if not context_doc:
            return []

        prompt = self._build_artist_credit_prompt(context_doc)
        try:
            response = await self._call_artist_credit_llm(
                prompt,
                poster_id=poster_id,
                run_id=run_id,
            )
        except Exception:
            logger.warning(
                "Artist credit inference failed; continuing without credits.",
                exc_info=True,
            )
            return []

        raw_credits = self._parse_artist_credit_payload(response)
        if not raw_credits:
            return []

        context_lower = context_doc.lower()
        credits: list[ArtistCredit] = []
        seen_slugs: set[str] = set()
        for entry in raw_credits:
            name = entry.get("name")
            if not name:
                continue
            if not self._is_name_in_context(context_lower, name):
                continue

            slug = create_slug(name)
            if not slug or slug in seen_slugs:
                continue

            instagram_url = self._validate_credit_url(
                context_lower,
                entry.get("instagram_url"),
                required_domain="instagram.com",
            )
            website_url = self._validate_credit_url(
                context_lower,
                entry.get("website_url"),
            )

            if website_url and "instagram.com" in website_url.lower() and not instagram_url:
                instagram_url = website_url
                website_url = None

            credits.append(
                ArtistCredit(
                    name=name,
                    slug=slug,
                    role=entry.get("role"),
                    instagram_url=instagram_url,
                    website_url=website_url,
                )
            )
            seen_slugs.add(slug)

        return credits

    @staticmethod
    def _is_name_in_context(context_lower: str, name: str) -> bool:
        if not name:
            return False
        name_lower = name.lower().strip()
        if name_lower and name_lower in context_lower:
            return True

        tokens = re.split(r"[^a-z0-9]+", name_lower)
        tokens = [token for token in tokens if token]
        if not tokens:
            return False
        return all(token in context_lower for token in tokens)

    def _finalize_pulse_script(
        self,
        pulse_script: str,
        headliner_url: str | None,
    ) -> str:
        # Clean output (remove code fences) before empty check.
        cleaned = self._output_cleaner.clean(pulse_script) if pulse_script else ""
        return self._dedupe_headliner_spotify(cleaned, headliner_url)

    async def _store_compilation(
        self,
        *,
        poster_id: str,
        pulse_script: str,
        region: str | None,
        artist_credits: list[ArtistCredit],
    ) -> None:
        search_blob = extract_search_blob(pulse_script, region=region)
        await self.repository.store_compilation_result(
            poster_id,
            pulse_script,
            search_blob,
            status="compiled",
        )
        await self.repository.store_artist_credits(poster_id, artist_credits)

    async def compile(
        self,
        poster_id: str,
        *,
        force: bool = False,
        poster_id_for_tracking: str | None = None,
        run_id: str | None = None,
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
            # Check if already compiled and context unchanged (unless force)
            cached = await self._maybe_use_cached_compilation(
                poster_id,
                force=force,
                start_time=start_time,
            )
            if cached:
                return cached

            # Load context document
            context_doc = await self.repository.load_context_document(poster_id)
            if not context_doc:
                return CompilationResult.create_failure(
                    poster_id=poster_id,
                    error="No context document found - run enrichment first",
                    processing_time=time.time() - start_time,
                )

            logger.info(f"   Context document: {len(context_doc)} chars")

            # Load region for date parsing
            region = await self.repository.load_poster_region(poster_id)

            # Build the full prompt
            full_prompt = self._build_prompt(context_doc)
            headliner_spotify_url = self._extract_headliner_spotify_url(context_doc)

            # Call LLM
            pulse_script = await self._call_compiler_llm(
                full_prompt,
                poster_id=tracking_poster_id,
                run_id=run_id,
            )
            pulse_script = self._finalize_pulse_script(
                pulse_script,
                headliner_spotify_url,
            )

            if not pulse_script or not pulse_script.strip():
                return CompilationResult.create_failure(
                    poster_id=poster_id,
                    error="LLM returned empty response (or only code fences)",
                    processing_time=time.time() - start_time,
                )

            artist_credits = await self._infer_artist_credits(
                context_doc,
                poster_id=tracking_poster_id,
                run_id=run_id,
            )

            logger.info(f"   Generated Pulse Script: {len(pulse_script)} chars")

            # Extract and store search blob + compilation metadata atomically
            await self._store_compilation(
                poster_id=poster_id,
                pulse_script=pulse_script,
                region=region,
                artist_credits=artist_credits,
            )

            processing_time = time.time() - start_time
            logger.info(f"✅ Compilation complete ({processing_time:.2f}s)")

            return CompilationResult.create_success(
                poster_id=poster_id,
                pulse_script=pulse_script,
                processing_time=processing_time,
            )

        except Exception as e:
            logger.error(f"❌ Compilation failed: {e}", exc_info=True)
            return CompilationResult.create_failure(
                poster_id=poster_id,
                error=str(e),
                processing_time=time.time() - start_time,
            )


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
