from __future__ import annotations

import asyncio
from typing import Any

from apps.agent.pipeline.pi_text_client import PiTextClient
from apps.pipeline.enrichment.compiler.pulse_compiler import (
    ENTITY_SEPARATOR,
    HEADLINER_SECTION_PATTERN,
    SPOTIFY_URL_PATTERN,
    OutputCleaner,
    PromptLoader,
)
from apps.pipeline.enrichment.compiler.spotify_dedupe import (
    collect_spotify_variants,
    dedupe_url_lines,
    insert_headliner_url,
    strip_non_headliner_spotify,
)
from apps.pipeline.enrichment.config import COMPILER_TEMPERATURE, load_config


def _build_compiler_prompt(
    *,
    system_prompt: str,
    context_doc: str,
    verifier_guidance: str | None,
) -> str:
    prompt = f"{system_prompt}\n\n---\n\n## CONTEXT DOCUMENT\n\n{context_doc}"
    if verifier_guidance:
        prompt = (
            f"{prompt}\n\n---\n\n## VERIFIER ISSUES\n{verifier_guidance}\n"
            "\nPlease fix the script to address the issues above while following the prompt rules."
        )
    return prompt


def _extract_headliner_spotify_url(context_doc: str) -> str | None:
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


def _apply_spotify_dedupe(cleaned_script: str, headliner_spotify_url: str | None) -> str:
    if not headliner_spotify_url:
        return cleaned_script
    variants = collect_spotify_variants(headliner_spotify_url)
    if ENTITY_SEPARATOR not in cleaned_script:
        main_content = insert_headliner_url(cleaned_script, headliner_spotify_url)
        main_content = strip_non_headliner_spotify(main_content, variants)
        return dedupe_url_lines(main_content, variants, keep_first=True)
    main_content, entity_block = cleaned_script.split(ENTITY_SEPARATOR, 1)
    if not any(url in main_content for url in variants):
        main_content = insert_headliner_url(main_content, headliner_spotify_url)
    main_content = strip_non_headliner_spotify(main_content, variants)
    main_deduped = dedupe_url_lines(main_content, variants, keep_first=True)
    entity_deduped = dedupe_url_lines(
        f"{ENTITY_SEPARATOR}{entity_block}",
        variants,
        keep_first=False,
    )
    return main_deduped + entity_deduped


async def compile_pulse(
    *,
    context_document: str,
    verifier_guidance: str | None = None,
    run_id: str | None = None,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    if not context_document:
        raise ValueError("context_document is required")

    config = load_config()
    prompt_loader = PromptLoader()
    output_cleaner = OutputCleaner()
    system_prompt = await asyncio.to_thread(prompt_loader.load)

    full_prompt = _build_compiler_prompt(
        system_prompt=system_prompt,
        context_doc=context_document,
        verifier_guidance=verifier_guidance,
    )

    text_client = PiTextClient()
    raw_script = await text_client.generate_text_async(
        query=full_prompt,
        max_tokens=max_tokens or config.compiler_max_tokens,
        temperature=COMPILER_TEMPERATURE,
        poster_id=None,
        run_id=run_id,
        stage="compile",
    )
    cleaned_script = output_cleaner.clean(raw_script or "")
    if not cleaned_script:
        raise ValueError("Compiler returned empty response")

    headliner_spotify_url = _extract_headliner_spotify_url(context_document)
    cleaned_script = _apply_spotify_dedupe(cleaned_script, headliner_spotify_url)

    return {
        "compiled_script": cleaned_script,
        "raw_script": raw_script,
        "headliner_spotify_url": headliner_spotify_url,
    }


__all__ = ["compile_pulse"]
