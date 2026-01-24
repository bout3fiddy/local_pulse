from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from apps.pipeline.enrichment.context.appenders import (
    append_soundcloud_section,
    append_spotify_section,
)
from apps.pipeline.enrichment.context.context_document import build_context_document
from apps.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate
from apps.shared.entity_types import EntityType
from apps.shared.settings import settings

HEADLINER_SECTION_PATTERN = re.compile(r"\n\n=== HEADLINER ===.*?(?=\n\n===|\Z)", re.DOTALL)
SPOTIFY_SECTION_PATTERN = re.compile(r"\n\n=== SPOTIFY: .*?(?=\n\n===|\Z)", re.DOTALL)
SOUNDCLOUD_SECTION_PATTERN = re.compile(r"\n\n=== SOUNDCLOUD: .*?(?=\n\n===|\Z)", re.DOTALL)


@dataclass
class ContextUpdateState:
    updated: str
    headliner_name: str | None
    headliner_spotify_url: str | None = None


def build_context_doc_from_inputs(
    *,
    poster_text: str = "",
    vision_context: dict[str, Any] | None = None,
    events: list[dict[str, Any]] | None = None,
    entities: list[dict[str, Any]] | None = None,
    scraped_content: str = "",
    user_provided_urls: list[str] | None = None,
    location_hint: str | None = None,
    extra_context: str | None = None,
    enriched_entities: list[dict[str, Any]] | None = None,
    website_url: str | None = None,
    ticketing_url: str | None = None,
    event_page_content: str = "",
) -> str:
    """Thin wrapper so the agentic runner can build the exact same context doc format."""
    return build_context_document(
        poster_text=poster_text,
        vision_context=vision_context,
        events=events,
        entities=entities,
        scraped_content=scraped_content,
        user_provided_urls=user_provided_urls,
        location_hint=location_hint,
        extra_context=extra_context,
        enriched_entities=enriched_entities,
        website_url=website_url,
        ticketing_url=ticketing_url,
        event_page_content=event_page_content,
    )


def update_context_doc_with_enrichment(
    context_document: str,
    enriched_entities: list[dict[str, Any]],
) -> str:
    """Append Spotify/SoundCloud enrichment sections and headliner to a context doc."""
    state = _init_context_update_state(context_document, enriched_entities)
    for entity in enriched_entities:
        _apply_entity_sections(state, entity, use_candidates=False)
    return _finalize_context_update(state)


async def update_context_doc_with_enrichment_async(
    context_document: str,
    enriched_entities: list[dict[str, Any]],
    *,
    poster_id: str | None = None,
    use_matcher: bool = True,
) -> str:
    """Append enrichment sections with optional matcher-gate filtering."""
    if not use_matcher:
        return update_context_doc_with_enrichment(context_document, enriched_entities)

    matcher_gate = _build_matcher_gate()
    if matcher_gate is None:
        return update_context_doc_with_enrichment(context_document, enriched_entities)

    state = _init_context_update_state(context_document, enriched_entities)
    for entity in enriched_entities:
        spotify_candidates = (
            entity.get("spotify_candidates", [])
            if isinstance(entity.get("spotify_candidates"), list)
            else []
        )
        soundcloud_candidates = (
            entity.get("soundcloud_candidates", [])
            if isinstance(entity.get("soundcloud_candidates"), list)
            else []
        )

        allowed_indexes: list[int] | None = None
        if spotify_candidates and soundcloud_candidates:
            try:
                candidate_bundle = [
                    {"provider": "spotify", "payload": c} for c in spotify_candidates
                ] + [{"provider": "soundcloud", "payload": c} for c in soundcloud_candidates]
                allowed_indexes = await matcher_gate.match_candidates(
                    context_document=state.updated,
                    entity=entity,
                    candidates=candidate_bundle,
                    poster_id=poster_id,
                )
            except Exception:
                allowed_indexes = []

        use_candidates = allowed_indexes is not None
        allowed_spotify: list[dict[str, Any]] = []
        allowed_soundcloud: list[dict[str, Any]] = []
        if use_candidates:
            for idx in allowed_indexes or []:
                if idx < 0:
                    continue
                if idx < len(spotify_candidates):
                    candidate = spotify_candidates[idx]
                    if isinstance(candidate, dict):
                        allowed_spotify.append(candidate)
                else:
                    sc_index = idx - len(spotify_candidates)
                    if 0 <= sc_index < len(soundcloud_candidates):
                        candidate = soundcloud_candidates[sc_index]
                        if isinstance(candidate, dict):
                            allowed_soundcloud.append(candidate)

        _apply_entity_sections(
            state,
            entity,
            use_candidates=use_candidates,
            spotify_candidates=allowed_spotify,
            soundcloud_candidates=allowed_soundcloud,
        )

    return _finalize_context_update(state)


def _select_headliner_entity(entities: list[dict[str, Any]]) -> dict[str, Any] | None:
    musical_entities = [
        entity
        for entity in entities
        if EntityType.normalize(str(entity.get("entity_type", ""))).is_musical
    ]
    if not musical_entities:
        return None
    return max(
        musical_entities,
        key=lambda e: float(e.get("importance_score", 0.0) or 0.0),
    )


def _clean_context_document(context_document: str) -> str:
    cleaned = HEADLINER_SECTION_PATTERN.sub("", context_document or "")
    cleaned = SPOTIFY_SECTION_PATTERN.sub("", cleaned)
    cleaned = SOUNDCLOUD_SECTION_PATTERN.sub("", cleaned)
    return cleaned.strip()


def _init_context_update_state(
    context_document: str,
    enriched_entities: list[dict[str, Any]],
) -> ContextUpdateState:
    cleaned = _clean_context_document(context_document)
    headliner = _select_headliner_entity(enriched_entities)
    headliner_name = headliner.get("name") if headliner else None
    return ContextUpdateState(updated=cleaned, headliner_name=headliner_name)


def _finalize_context_update(state: ContextUpdateState) -> str:
    if state.headliner_name and state.headliner_spotify_url:
        headliner_section = f"\n\n=== HEADLINER ===\nName: {state.headliner_name}\nSpotify URL: {state.headliner_spotify_url}"
        return state.updated + headliner_section
    return state.updated


def _entity_name(entity: dict[str, Any]) -> str:
    name = entity.get("name")
    return str(name).strip() if name else "Unknown"


def _is_headliner(entity: dict[str, Any], headliner_name: str | None) -> bool:
    if not headliner_name:
        return False
    if not entity.get("name"):
        return False
    return str(entity.get("name")).strip().lower() == str(headliner_name).strip().lower()


def _extract_spotify_url(spotify_data: dict[str, Any]) -> str | None:
    return spotify_data.get("url") or spotify_data.get("external_urls", {}).get("spotify")


def _apply_entity_sections(
    state: ContextUpdateState,
    entity: dict[str, Any],
    *,
    use_candidates: bool,
    spotify_candidates: list[dict[str, Any]] | None = None,
    soundcloud_candidates: list[dict[str, Any]] | None = None,
) -> None:
    name = _entity_name(entity)
    spotify_data = entity.get("spotify", {}) if isinstance(entity.get("spotify"), dict) else {}
    soundcloud_data = (
        entity.get("soundcloud", {}) if isinstance(entity.get("soundcloud"), dict) else {}
    )
    is_headliner = _is_headliner(entity, state.headliner_name)

    if use_candidates:
        for candidate in spotify_candidates or []:
            state.updated = append_spotify_section(state.updated, name, candidate)
        for candidate in soundcloud_candidates or []:
            state.updated = append_soundcloud_section(state.updated, name, candidate)
        if is_headliner:
            for candidate in spotify_candidates or []:
                url = candidate.get("url")
                if url:
                    state.headliner_spotify_url = url
                    break
        return

    if spotify_data:
        state.updated = append_spotify_section(state.updated, name, spotify_data)
    if soundcloud_data:
        state.updated = append_soundcloud_section(state.updated, name, soundcloud_data)
    if is_headliner:
        spotify_url = _extract_spotify_url(spotify_data) if spotify_data else None
        if spotify_url:
            state.headliner_spotify_url = spotify_url


def _build_matcher_gate() -> ContextMatcherGate | None:
    if not settings.openrouter_api_key or not settings.matcher_model:
        return None
    from apps.integrations.openrouter.client import OpenRouterClient

    matcher_client = OpenRouterClient(
        api_key=settings.openrouter_api_key,
        model=settings.matcher_model,
    )
    return ContextMatcherGate(matcher_client)
