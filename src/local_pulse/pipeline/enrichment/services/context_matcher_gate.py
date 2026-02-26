"""LLM gate to validate which provider candidates match the context."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from local_pulse.integrations.openrouter.client import OpenRouterClient

logger = logging.getLogger(__name__)

SELECTOR_TEMPERATURE = 0.1
SELECTOR_MAX_TOKENS = 64


class ContextMatchResult(BaseModel):
    matches: list[int] = Field(default_factory=list)


CandidateSummary = dict[str, Any]
ProviderSummarizer = Callable[[dict[str, Any]], CandidateSummary]


@dataclass(frozen=True)
class ContextMatcherGate:
    """Use an LLM to decide which candidates match the context."""

    client: OpenRouterClient

    def _dedupe_candidates(
        self, candidates: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[int]]:
        summaries: list[dict[str, Any]] = []
        index_map: list[int] = []
        seen: set[str] = set()
        for original_index, candidate in enumerate(candidates):
            summary = self._summarize_candidate(candidate)
            if not summary:
                continue
            has_tracks = bool(summary.get("top_tracks"))
            if not has_tracks:
                continue
            signature = json.dumps(summary, sort_keys=True, ensure_ascii=False)
            if signature in seen:
                continue
            seen.add(signature)
            summaries.append(summary)
            index_map.append(original_index)
        return summaries, index_map

    def _provider_summarizer_registry(self) -> dict[str, ProviderSummarizer]:
        return {
            "spotify": self._summarize_spotify,
            "soundcloud": self._summarize_soundcloud,
        }

    def _summarize_spotify(self, data: dict[str, Any]) -> dict[str, Any]:
        top_tracks = data.get("top_tracks", []) or []
        top_albums = data.get("albums", []) or []
        return {
            "name": data.get("name"),
            "location": None,
            "description": None,
            "genres": data.get("genres", []),
            "top_tracks": [track.get("name") for track in top_tracks if track.get("name")][:5],
            "top_albums": [album.get("name") for album in top_albums if album.get("name")][:5],
        }

    def _summarize_soundcloud(self, data: dict[str, Any]) -> dict[str, Any]:
        top_tracks = data.get("top_tracks", []) or []
        genres = [
            track.get("genre")
            for track in top_tracks
            if isinstance(track.get("genre"), str) and track.get("genre")
        ]
        location_parts = [data.get("city"), data.get("country")]
        location = ", ".join([part for part in location_parts if part]) or None
        return {
            "name": data.get("full_name") or data.get("username"),
            "location": location,
            "description": data.get("description"),
            "genres": list(dict.fromkeys(genres))[:5],
            "top_tracks": [track.get("title") for track in top_tracks if track.get("title")][:5],
            "top_albums": [],
        }

    def _summarize_candidate(self, candidate: dict[str, Any]) -> dict[str, Any]:
        provider = candidate.get("provider")
        payload = candidate.get("payload", {})
        summarizer = self._provider_summarizer_registry().get(provider)
        if summarizer is None:
            return {}
        if not isinstance(payload, dict):
            return {}
        return summarizer(payload)

    def _build_prompt_entity_header(self, *, entity_name: str, entity_type: str) -> str:
        return f"Entity Name: {entity_name}\nEntity Type: {entity_type}\n\n"

    def _build_prompt_context_block(self, context_document: str) -> str:
        return f"Context Document:\n<<<CONTEXT>>>\n{context_document}\n<<<END CONTEXT>>>\n\n"

    def _build_prompt_candidates_block(
        self,
        summarized_candidates: list[dict[str, Any]],
    ) -> str:
        return f"Candidates:\n{json.dumps(summarized_candidates, ensure_ascii=False)}\n\n"

    def _build_prompt_instructions(self) -> str:
        return (
            "You are a strict context matcher. First infer the overarching context type "
            "(e.g., music artist, venue, organization, event host) from the context document. "
            "Then decide which candidates match the entity and the inferred context. "
            "Use only the provided context and candidate fields; do not guess missing facts. "
            "Prioritize name similarity, then alignment between candidate details and context themes, "
            "then location if present. Return all matching indexes; if none match, return an empty list. "
            "Respond with JSON only.\n\n"
        )

    def _build_output_schema_hint(self) -> str:
        return 'Output JSON:\n{"matches":[0,1]}'

    def _build_summarized_candidates(self, summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"index": idx, "data": summary} for idx, summary in enumerate(summaries)]

    def _compose_prompt(
        self,
        *,
        entity_name: str,
        entity_type: str,
        context_document: str,
        summarized_candidates: list[dict[str, Any]],
    ) -> str:
        return (
            self._build_prompt_instructions()
            + self._build_prompt_entity_header(entity_name=entity_name, entity_type=entity_type)
            + self._build_prompt_context_block(context_document)
            + self._build_prompt_candidates_block(summarized_candidates)
            + self._build_output_schema_hint()
        )

    def _map_response_matches(
        self,
        *,
        matches: list[int],
        index_map: list[int],
    ) -> list[int]:
        return [
            index_map[idx] for idx in matches if isinstance(idx, int) and 0 <= idx < len(index_map)
        ]

    def build_prompt(
        self,
        *,
        context_document: str,
        entity: dict[str, Any],
        candidates: list[dict[str, Any]],
    ) -> tuple[str, list[int]]:
        entity_name = entity.get("name", "Unknown")
        entity_type = entity.get("entity_type", "unknown")
        summaries, index_map = self._dedupe_candidates(candidates)
        summarized = self._build_summarized_candidates(summaries)

        prompt = self._compose_prompt(
            entity_name=entity_name,
            entity_type=entity_type,
            context_document=context_document,
            summarized_candidates=summarized,
        )
        return prompt, index_map

    def _parse_response(self, text: str) -> ContextMatchResult:
        if not text:
            raise ValueError("Empty selector response")
        stripped = text.strip()
        match = re.search(r"\{.*\}", stripped, re.DOTALL)
        payload_text = match.group(0) if match else stripped
        try:
            payload = json.loads(payload_text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Selector response is not valid JSON: {payload_text}") from exc
        matches = payload.get("matches")
        if not isinstance(matches, list):
            raise ValueError(f"Matcher response missing matches: {payload}")
        filtered = [idx for idx in matches if isinstance(idx, int) and idx >= 0]
        return ContextMatchResult(matches=filtered)

    async def match_candidates(
        self,
        *,
        context_document: str,
        entity: dict[str, Any],
        candidates: list[dict[str, Any]],
        poster_id: str | None = None,
    ) -> list[int]:
        """Return list of candidate indexes that match the context."""
        prompt, index_map = self.build_prompt(
            context_document=context_document,
            entity=entity,
            candidates=candidates,
        )
        response = await self.client.generate_text_async(
            prompt,
            max_tokens=SELECTOR_MAX_TOKENS,
            temperature=SELECTOR_TEMPERATURE,
            poster_id=poster_id,
            stage="context_matcher",
        )
        result = self._parse_response(response)
        mapped = self._map_response_matches(matches=result.matches, index_map=index_map)
        logger.info("Context matcher allowed candidate indexes: %s", mapped)
        return mapped
