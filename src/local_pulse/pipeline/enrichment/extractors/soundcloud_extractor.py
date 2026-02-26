"""SoundCloud API extractor facade for enrichment workflows."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from local_pulse.integrations.extractors.base import BaseAPIExtractor, TrackedOperationSpec
from local_pulse.pipeline.enrichment.extractors.soundcloud_errors import (
    SoundCloudAPIError,
    SoundCloudConfigurationError,
    SoundCloudRequestError,
    SoundCloudResponseError,
)
from local_pulse.pipeline.enrichment.extractors.soundcloud_result_parser import (
    SoundCloudResultParser,
)
from local_pulse.pipeline.enrichment.extractors.soundcloud_services import (
    SoundCloudClient,
    SoundCloudProfileScorer,
    SoundCloudQueryService,
)
from local_pulse.pipeline.enrichment.extractors.soundcloud_token_manager import (
    SoundCloudTokenManager,
)
from local_pulse.pipeline.metrics.cost_calculator import APIProvider
from local_pulse.shared.constants import (
    SOUNDCLOUD_API_TIMEOUT_SECONDS,
    SOUNDCLOUD_DEFAULT_SEARCH_LIMIT,
    SOUNDCLOUD_MAX_SEARCH_LIMIT,
)
from local_pulse.shared.http_client import async_http_client
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

SOUNDCLOUD_SEARCH_USERS_OPERATION = TrackedOperationSpec(operation="search_users", api_calls=1)
SOUNDCLOUD_SEARCH_TRACKS_OPERATION = TrackedOperationSpec(operation="search_tracks", api_calls=1)
SOUNDCLOUD_RESOLVE_URL_OPERATION = TrackedOperationSpec(operation="resolve_url", api_calls=1)
SOUNDCLOUD_USER_TRACKS_OPERATION = TrackedOperationSpec(operation="user_tracks", api_calls=1)


class SoundCloudOEmbedPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    html: str | None = None
    height: int | None = None
    width: str | None = None
    title: str | None = None
    provider_name: str | None = None


class SoundCloudExtractor(BaseAPIExtractor):
    """Facade for SoundCloud API operations and enrichment helpers."""

    _parser: SoundCloudResultParser = SoundCloudResultParser()
    _profile_scorer: SoundCloudProfileScorer = SoundCloudProfileScorer()

    def __init__(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        timeout: float = SOUNDCLOUD_API_TIMEOUT_SECONDS,
        oembed_url: str | None = None,
    ) -> None:
        super().__init__(provider=APIProvider.SOUNDCLOUD, timeout=timeout)
        self.client_id = client_id or settings.soundcloud_client_id
        self.client_secret = client_secret or settings.soundcloud_client_secret
        self.oembed_url = oembed_url or settings.soundcloud_oembed_url
        self._validate_config()

        token_manager = SoundCloudTokenManager(
            client_id=self.client_id,
            client_secret=self.client_secret,
            timeout=timeout,
            oauth_url=settings.soundcloud_oauth_url,
        )
        self.client = SoundCloudClient(token_manager=token_manager, timeout=timeout)
        self._parser = SoundCloudResultParser()
        self._profile_scorer = SoundCloudProfileScorer()
        self._query_service = SoundCloudQueryService(self.client, self._parser)

        logger.info("SoundCloud extractor initialized")

    def _validate_config(self) -> None:
        if not self.client_id:
            raise SoundCloudConfigurationError(
                "SoundCloud Client ID is required. Set SOUNDCLOUD_CLIENT_ID."
            )
        if not self.client_secret:
            raise SoundCloudConfigurationError(
                "SoundCloud Client Secret is required. Set SOUNDCLOUD_CLIENT_SECRET."
            )
        if not self.oembed_url:
            raise SoundCloudConfigurationError("SoundCloud oEmbed URL is required.")

    async def search_users(
        self,
        query: str,
        limit: int = SOUNDCLOUD_DEFAULT_SEARCH_LIMIT,
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> list[dict[str, Any]]:
        if not query or not query.strip():
            raise SoundCloudAPIError("Search query cannot be empty")
        if not (1 <= limit <= SOUNDCLOUD_MAX_SEARCH_LIMIT):
            raise SoundCloudAPIError("Search limit must be between 1 and 200")

        async def _operation() -> list[dict[str, Any]]:
            return await self._query_service.search_users(query=query, limit=limit)

        users, _response_time = await self._run_tracked_operation(
            spec=SOUNDCLOUD_SEARCH_USERS_OPERATION,
            cost_calculator=self.cost_tracker.calculate_soundcloud_cost,
            operation=_operation,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        return users

    async def search_tracks(
        self,
        query: str,
        limit: int = SOUNDCLOUD_DEFAULT_SEARCH_LIMIT,
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> list[dict[str, Any]]:
        if not query or not query.strip():
            raise SoundCloudAPIError("Search query cannot be empty")
        if not (1 <= limit <= SOUNDCLOUD_MAX_SEARCH_LIMIT):
            raise SoundCloudAPIError("Search limit must be between 1 and 200")

        async def _operation() -> list[dict[str, Any]]:
            return await self._query_service.search_tracks(query=query, limit=limit)

        tracks, _response_time = await self._run_tracked_operation(
            spec=SOUNDCLOUD_SEARCH_TRACKS_OPERATION,
            cost_calculator=self.cost_tracker.calculate_soundcloud_cost,
            operation=_operation,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        return tracks

    async def resolve_url(
        self,
        url: str,
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> dict[str, Any]:
        if not url or not url.strip():
            raise SoundCloudAPIError("Resolve URL cannot be empty")

        async def _operation() -> dict[str, Any]:
            return await self._query_service.resolve_url(url)

        resolved, _response_time = await self._run_tracked_operation(
            spec=SOUNDCLOUD_RESOLVE_URL_OPERATION,
            cost_calculator=self.cost_tracker.calculate_soundcloud_cost,
            operation=_operation,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        return resolved

    async def get_user_tracks(
        self,
        user_id: str | int,
        *,
        limit: int = 5,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> list[dict[str, Any]]:
        async def _operation() -> list[dict[str, Any]]:
            return await self._query_service.get_user_tracks(user_id=user_id, limit=limit)

        tracks, _response_time = await self._run_tracked_operation(
            spec=SOUNDCLOUD_USER_TRACKS_OPERATION,
            cost_calculator=self.cost_tracker.calculate_soundcloud_cost,
            operation=_operation,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        return tracks

    async def get_oembed(
        self,
        url: str,
        *,
        maxwidth: str | None = None,
        maxheight: int | None = None,
    ) -> dict[str, Any]:
        if not url:
            raise SoundCloudRequestError("oEmbed URL cannot be empty")

        params: dict[str, Any] = {"url": url, "format": "json"}
        if maxwidth:
            params["maxwidth"] = maxwidth
        if maxheight:
            params["maxheight"] = maxheight

        try:
            async with async_http_client(timeout=self.timeout) as client:
                response = await client.get(self.oembed_url, params=params)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            logger.error("SoundCloud oEmbed request failed: %s", exc)
            raise SoundCloudRequestError(f"SoundCloud oEmbed request failed: {exc}") from exc

        try:
            payload = SoundCloudOEmbedPayload.model_validate(data)
        except ValidationError as exc:
            raise SoundCloudResponseError("SoundCloud oEmbed response schema invalid") from exc

        return self._parser.parse_oembed(payload.model_dump())

    @property
    def profile_scorer(self) -> SoundCloudProfileScorer:
        return self._profile_scorer
