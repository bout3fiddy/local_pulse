"""SoundCloud client services for API calls and profile evaluation."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.pipeline.enrichment.extractors.soundcloud_errors import (
    SoundCloudAPIError,
    SoundCloudResponseError,
)
from apps.pipeline.enrichment.extractors.soundcloud_result_parser import SoundCloudResultParser
from apps.pipeline.enrichment.extractors.soundcloud_token_manager import SoundCloudTokenManager
from apps.shared.constants import (
    SOUNDCLOUD_FAVORITES_SCALE,
    SOUNDCLOUD_FOLLOWERS_SCALE,
    SOUNDCLOUD_PLAYLISTS_SCALE,
    SOUNDCLOUD_REPOSTS_SCALE,
    SOUNDCLOUD_SCORE_WEIGHT_ENGAGEMENT,
    SOUNDCLOUD_SCORE_WEIGHT_NAME,
    SOUNDCLOUD_TRACKS_SCALE,
)
from apps.shared.http_client import async_http_client
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)


class SoundCloudCollectionResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    collection: list[dict[str, Any]] = Field(default_factory=list)
    next_href: str | None = Field(default=None, validation_alias="next_href")


class SoundCloudUserPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: int | None = None
    urn: str | None = None
    username: str | None = None
    full_name: str | None = None
    permalink: str | None = None
    permalink_url: str | None = None
    followers_count: int = 0
    track_count: int = 0
    playlist_count: int = 0
    public_favorites_count: int = 0
    reposts_count: int = 0
    description: str | None = None
    city: str | None = None
    country: str | None = None
    website: str | None = None
    avatar_url: str | None = None


class SoundCloudTrackPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: int | None = None
    urn: str | None = None
    title: str | None = None
    genre: str | None = None
    tag_list: str | None = None
    duration: int | None = None
    playback_count: int | None = None
    likes_count: int | None = None
    favoritings_count: int | None = None
    reposts_count: int | None = None
    permalink_url: str | None = None
    artwork_url: str | None = None
    user: dict[str, Any] | None = None


@dataclass(frozen=True)
class SoundCloudClient:
    """Thin wrapper around SoundCloud HTTP calls."""

    token_manager: SoundCloudTokenManager
    base_url: str = settings.soundcloud_api_base_url
    timeout: float = 15.0

    async def get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        token = await self.token_manager.get_token()
        headers = {"Authorization": f"OAuth {token}"}
        url = f"{self.base_url}{path}"
        async with async_http_client(timeout=self.timeout) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()

    async def resolve(self, url: str) -> dict[str, Any]:
        token = await self.token_manager.get_token()
        headers = {"Authorization": f"OAuth {token}"}
        params = {"url": url}
        api_url = f"{self.base_url}/resolve"
        async with async_http_client(timeout=self.timeout) as client:
            response = await client.get(api_url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()


@dataclass
class SoundCloudProfileScorer:
    """Evaluate match confidence and compute match score for SoundCloud profiles."""

    def _normalize_value(self, value: int | None, scale: int) -> float:
        if not value or value <= 0:
            return 0.0
        return min(value / scale, 1.0)

    def compute_engagement_score(self, profile: dict[str, Any]) -> float:
        followers = self._normalize_value(
            profile.get("followers_count"), SOUNDCLOUD_FOLLOWERS_SCALE
        )
        tracks = self._normalize_value(profile.get("track_count"), SOUNDCLOUD_TRACKS_SCALE)
        playlists = self._normalize_value(profile.get("playlist_count"), SOUNDCLOUD_PLAYLISTS_SCALE)
        favorites = self._normalize_value(
            profile.get("public_favorites_count"), SOUNDCLOUD_FAVORITES_SCALE
        )
        reposts = self._normalize_value(profile.get("reposts_count"), SOUNDCLOUD_REPOSTS_SCALE)

        components = [followers, tracks, playlists, favorites, reposts]
        return sum(components) / len(components)

    def compute_match_score(self, name_score: float, profile: dict[str, Any]) -> float:
        if name_score <= 0:
            return 0.0
        engagement_score = self.compute_engagement_score(profile)
        return (name_score * SOUNDCLOUD_SCORE_WEIGHT_NAME) + (
            engagement_score * SOUNDCLOUD_SCORE_WEIGHT_ENGAGEMENT
        )


@dataclass
class SoundCloudQueryService:
    """Query SoundCloud API and transform responses."""

    client: SoundCloudClient
    parser: SoundCloudResultParser

    def _validate_response(
        self, model: type[TModel], payload: dict[str, Any], *, context: str
    ) -> TModel:
        try:
            return model.model_validate(payload)
        except ValidationError as exc:
            logger.error("SoundCloud response validation failed for %s: %s", context, exc)
            raise SoundCloudResponseError(
                f"SoundCloud response schema is invalid for {context}"
            ) from exc

    async def search_users(
        self,
        *,
        query: str,
        limit: int,
        linked_partitioning: bool = True,
    ) -> list[dict[str, Any]]:
        try:
            payload = await self.client.get(
                "/users",
                params={
                    "q": query,
                    "limit": limit,
                    "linked_partitioning": str(linked_partitioning).lower(),
                },
            )
            parsed = self._validate_response(
                SoundCloudCollectionResponse, payload, context="user search"
            )
            results: list[dict[str, Any]] = []
            for item in parsed.collection:
                user = SoundCloudUserPayload.model_validate(item).model_dump()
                results.append(self.parser.process_user_data(user))
            return results
        except SoundCloudResponseError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error during SoundCloud user search: %s", exc)
            raise SoundCloudAPIError(f"SoundCloud user search failed: {exc}") from exc

    async def search_tracks(
        self,
        *,
        query: str,
        limit: int,
        access: str = "playable",
        linked_partitioning: bool = True,
    ) -> list[dict[str, Any]]:
        try:
            payload = await self.client.get(
                "/tracks",
                params={
                    "q": query,
                    "limit": limit,
                    "linked_partitioning": str(linked_partitioning).lower(),
                    "access": access,
                },
            )
            parsed = self._validate_response(
                SoundCloudCollectionResponse, payload, context="track search"
            )
            results: list[dict[str, Any]] = []
            for item in parsed.collection:
                track = SoundCloudTrackPayload.model_validate(item).model_dump()
                results.append(self.parser.process_track_data(track))
            return results
        except SoundCloudResponseError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error during SoundCloud track search: %s", exc)
            raise SoundCloudAPIError(f"SoundCloud track search failed: {exc}") from exc

    async def resolve_url(self, url: str) -> dict[str, Any]:
        try:
            payload = await self.client.resolve(url)
            if not isinstance(payload, dict):
                raise SoundCloudResponseError("SoundCloud resolve response invalid")
            return payload
        except SoundCloudResponseError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error during SoundCloud resolve: %s", exc)
            raise SoundCloudAPIError(f"SoundCloud resolve failed: {exc}") from exc

    async def get_user_tracks(
        self,
        *,
        user_id: str | int,
        limit: int,
        access: str = "playable",
        linked_partitioning: bool = True,
    ) -> list[dict[str, Any]]:
        try:
            payload = await self.client.get(
                f"/users/{user_id}/tracks",
                params={
                    "limit": limit,
                    "linked_partitioning": str(linked_partitioning).lower(),
                    "access": access,
                },
            )
            parsed = self._validate_response(
                SoundCloudCollectionResponse, payload, context="user tracks"
            )
            results: list[dict[str, Any]] = []
            for item in parsed.collection:
                track = SoundCloudTrackPayload.model_validate(item).model_dump()
                results.append(self.parser.process_track_data(track))
            return results
        except SoundCloudResponseError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error during SoundCloud user tracks: %s", exc)
            raise SoundCloudAPIError(f"SoundCloud user tracks failed: {exc}") from exc
