"""
SoundCloud Enrichment Provider - Adapter implementing EnrichmentProviderProtocol

Enriches musical entities with SoundCloud metadata, embed URL, and top tracks.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from apps.pipeline.enrichment.extractors.soundcloud_errors import SoundCloudResponseError
from apps.pipeline.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor
from apps.pipeline.enrichment.protocols import EnrichmentData, EnrichmentProviderProtocol
from apps.pipeline.enrichment.services.entity_validator import EntityValidator
from apps.shared.constants import (
    SOUNDCLOUD_CANDIDATE_DETAILS_CONCURRENCY_LIMIT,
    SOUNDCLOUD_MIN_MATCH_SCORE,
)
from apps.shared.entity_types import EntityType
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

SOUNDCLOUD_ENRICHMENT_LIMIT = 3
SOUNDCLOUD_TOP_TRACKS_LIMIT = 5

URN_USER_ID_PATTERN = re.compile(r"soundcloud:users:(\d+)")


class SoundCloudEnrichmentProvider:
    """SoundCloud enrichment provider implementing EnrichmentProviderProtocol."""

    def __init__(
        self,
        soundcloud_extractor: SoundCloudExtractor,
        entity_validator: EntityValidator | None = None,
    ) -> None:
        self._extractor = soundcloud_extractor
        self._validator = entity_validator or EntityValidator()
        self._details_semaphore = asyncio.Semaphore(SOUNDCLOUD_CANDIDATE_DETAILS_CONCURRENCY_LIMIT)

    @property
    def provider_name(self) -> str:
        return "soundcloud"

    def get_extractor(self) -> SoundCloudExtractor:
        return self._extractor

    def can_enrich(self, entity_type: str) -> bool:
        normalized_type = EntityType.normalize(entity_type)
        return normalized_type.is_musical

    async def enrich(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> EnrichmentData | None:
        entity_name = self._extract_entity_name(entity)
        if not entity_name:
            return None

        user_provided = await self._try_user_provided_url(
            entity,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        if user_provided is not None:
            return user_provided

        try:
            users = await self._extractor.search_users(
                entity_name,
                limit=SOUNDCLOUD_ENRICHMENT_LIMIT,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if not users:
                return None

            async def _fetch_candidate(user: dict[str, Any]) -> dict[str, Any] | None:
                async with self._details_semaphore:
                    return await self._fetch_user_details(
                        user,
                        entity_name,
                        allow_fallback_tracks=False,
                        poster_id=poster_id,
                        run_id=run_id,
                        stage=stage,
                    )

            tasks = [asyncio.create_task(_fetch_candidate(user)) for user in users]
            candidate_payloads: list[dict[str, Any]] = []
            if tasks:
                results = await asyncio.gather(*tasks)
                candidate_payloads = [payload for payload in results if payload]

            if not candidate_payloads:
                return None

            confident_payloads = [
                payload for payload in candidate_payloads if self._is_confident_match(payload)
            ]
            if not confident_payloads:
                logger.info("     🔊 SoundCloud: no confident match for %s", entity_name)
                return None

            best_user = self._find_best_match(users, entity_name)
            best_payload = None
            if best_user:
                best_id = self._extract_user_id(best_user)
                best_payload = next(
                    (p for p in confident_payloads if p.get("user_id") == best_id), None
                )
            if best_payload is None:
                best_payload = max(
                    confident_payloads,
                    key=lambda payload: payload.get("match_score", 0.0),
                )

            best_user_id = self._extract_user_id(best_user) if best_user else None
            if (
                best_user
                and best_payload
                and best_user_id == best_payload.get("user_id")
                and not best_payload.get("top_tracks")
            ):
                enriched_best = await self._fetch_user_details(
                    best_user,
                    entity_name,
                    allow_fallback_tracks=True,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )
                if enriched_best:
                    best_payload = enriched_best

            candidate_payloads = [
                best_payload if p.get("user_id") == best_payload.get("user_id") else p
                for p in confident_payloads
            ]

            logger.info(
                "     🔊 SoundCloud: %s (candidates: %s)",
                best_payload.get("username") or entity_name,
                len(candidate_payloads),
            )
            best_payload = dict(best_payload)
            best_payload["candidates"] = candidate_payloads
            return EnrichmentData(
                description=best_payload.get("description", "") or "",
                provider_data=best_payload,
                provider_name=self.provider_name,
            )
        except SoundCloudResponseError as exc:
            logger.error("     ❌ SoundCloud response validation failed: %s", exc)
            raise
        except Exception as exc:
            logger.warning("     ⚠️  SoundCloud enrichment failed: %s", exc)
            return None

    def _extract_entity_name(self, entity: dict[str, Any]) -> str | None:
        name_value = entity.get("name", "")
        if not isinstance(name_value, str):
            return None
        entity_name = name_value.strip()
        return entity_name or None

    async def _try_user_provided_url(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> EnrichmentData | None:
        known_url = None
        known_urls = entity.get("known_urls", {})
        if isinstance(known_urls, dict):
            known_url = known_urls.get("soundcloud")

        if not known_url:
            user_urls = entity.get("user_provided_urls", [])
            if isinstance(user_urls, list):
                for url in user_urls:
                    if self._validator.is_valid_soundcloud_url(url):
                        known_url = url
                        break

        if not known_url:
            return None

        if not self._validator.is_valid_soundcloud_url(known_url):
            logger.warning("     ⚠️  Invalid SoundCloud URL rejected: %s", known_url)
            return None

        logger.info("     🔊 SoundCloud (user-provided): %s", known_url)
        resolved = await self._extractor.resolve_url(
            known_url,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        payload = await self._build_soundcloud_payload(
            resolved,
            entity.get("name", ""),
            source="user_provided",
        )
        payload = dict(payload)
        payload["candidates"] = [payload]
        return EnrichmentData(
            description=payload.get("description", "") or "",
            provider_data=payload,
            provider_name=self.provider_name,
        )

    def _find_best_match(
        self, users: list[dict[str, Any]], entity_name: str
    ) -> dict[str, Any] | None:
        if not users:
            return None

        for user in users:
            username = user.get("username") or ""
            if self._validator.is_soundcloud_name_exact_match(entity_name, username):
                return user

        for user in users:
            username = user.get("username") or ""
            full_name = user.get("full_name") or ""
            if self._validator.is_soundcloud_name_match(entity_name, username) or (
                full_name and self._validator.is_soundcloud_name_match(entity_name, full_name)
            ):
                return user

        return None

    async def _fetch_user_details(
        self,
        user: dict[str, Any],
        entity_name: str,
        *,
        allow_fallback_tracks: bool = True,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> dict[str, Any] | None:
        user_id = self._extract_user_id(user)
        top_tracks: list[dict[str, Any]] = []

        if user_id is not None:
            try:
                top_tracks = await self._extractor.get_user_tracks(
                    user_id,
                    limit=SOUNDCLOUD_TOP_TRACKS_LIMIT,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )
            except Exception as exc:
                logger.warning("SoundCloud user tracks fetch failed: %s", exc)

        if not top_tracks and allow_fallback_tracks:
            try:
                top_tracks = await self._extractor.search_tracks(
                    entity_name,
                    limit=SOUNDCLOUD_TOP_TRACKS_LIMIT,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )
            except Exception as exc:
                logger.warning("SoundCloud track search fallback failed: %s", exc)

        payload = await self._build_soundcloud_payload(
            user,
            entity_name,
            source="api",
            top_tracks=top_tracks,
        )
        return payload

    async def _build_soundcloud_payload(
        self,
        user: dict[str, Any],
        entity_name: str,
        *,
        source: str,
        top_tracks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        profile = user
        if isinstance(user.get("user"), dict):
            profile = user.get("user")  # track/playlist resolve responses embed user

        username = profile.get("username") or ""
        full_name = profile.get("full_name") or ""
        profile_name = full_name or username or entity_name

        permalink_url = (
            profile.get("permalink_url") or user.get("permalink_url") or user.get("url") or ""
        )
        if not permalink_url:
            permalink = profile.get("permalink") or user.get("permalink")
            if permalink:
                permalink_url = f"{settings.soundcloud_web_base_url}/{permalink}"

        name_confidence = self._validator.get_soundcloud_name_confidence(entity_name, profile_name)
        match_score = self._extractor.profile_scorer.compute_match_score(
            name_confidence["score"], profile
        )

        embed = {}
        if permalink_url:
            try:
                embed = await self._extractor.get_oembed(permalink_url)
            except Exception as exc:
                logger.warning("SoundCloud oEmbed fetch failed: %s", exc)

        payload = {
            "url": permalink_url,
            "permalink": profile.get("permalink"),
            "user_id": profile.get("id"),
            "user_urn": profile.get("urn"),
            "username": username,
            "full_name": full_name,
            "followers_count": profile.get("followers_count", 0),
            "track_count": profile.get("track_count", 0),
            "playlist_count": profile.get("playlist_count", 0),
            "public_favorites_count": profile.get("public_favorites_count", 0),
            "reposts_count": profile.get("reposts_count", 0),
            "description": profile.get("description"),
            "city": profile.get("city"),
            "country": profile.get("country"),
            "website": profile.get("website"),
            "avatar_url": profile.get("avatar_url"),
            "embed": embed,
            "top_tracks": (top_tracks or [])[:SOUNDCLOUD_TOP_TRACKS_LIMIT],
            "source": source,
            "match_confidence": name_confidence["label"],
            "match_score": round(match_score, 4),
        }

        return payload

    @staticmethod
    def _extract_user_id(user: dict[str, Any]) -> str | int | None:
        user_id = user.get("id")
        if user_id:
            return user_id

        urn = user.get("urn")
        if isinstance(urn, str):
            match = URN_USER_ID_PATTERN.search(urn)
            if match:
                return match.group(1)
        return None

    @staticmethod
    def _is_confident_match(payload: dict[str, Any]) -> bool:
        match_confidence = payload.get("match_confidence")
        if match_confidence in (None, "none"):
            return False
        match_score = payload.get("match_score")
        if not isinstance(match_score, (int, float)):
            return False
        return match_score >= SOUNDCLOUD_MIN_MATCH_SCORE


# Type assertion to verify protocol compliance
_: EnrichmentProviderProtocol = SoundCloudEnrichmentProvider(
    soundcloud_extractor=None,  # type: ignore[arg-type] - runtime type check only
)
