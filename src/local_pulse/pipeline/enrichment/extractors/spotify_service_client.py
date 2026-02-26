"""Async Spotify Web API client wrapper."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from local_pulse.pipeline.enrichment.extractors.spotify_errors import SpotifyRequestError
from local_pulse.pipeline.enrichment.extractors.spotify_token_manager import SpotifyTokenManager
from local_pulse.shared.constants import HTTP_UNAUTHORIZED
from local_pulse.shared.http_client import async_http_client


@dataclass(frozen=True)
class SpotifyClient:
    """Async HTTP client for Spotify Web API calls."""

    token_manager: SpotifyTokenManager
    api_base_url: str
    timeout: float

    async def search_artists(
        self,
        *,
        query: str,
        limit: int,
        market: str,
        include_external: bool,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "q": query,
            "type": "artist",
            "limit": limit,
            "market": market,
        }
        if include_external:
            params["include_external"] = "audio"
        return await self._request("GET", "/search", params=params)

    async def get_artist(self, artist_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/artists/{artist_id}")

    async def get_artists(self, artist_ids: Sequence[str]) -> dict[str, Any]:
        params = {"ids": ",".join(artist_ids)}
        return await self._request("GET", "/artists", params=params)

    async def get_artist_albums(
        self,
        *,
        artist_id: str,
        album_type: str,
        market: str,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        params = {
            "include_groups": album_type,
            "market": market,
            "limit": limit,
            "offset": offset,
        }
        return await self._request("GET", f"/artists/{artist_id}/albums", params=params)

    async def get_artist_top_tracks(self, *, artist_id: str, market: str) -> dict[str, Any]:
        params = {"market": market}
        return await self._request("GET", f"/artists/{artist_id}/top-tracks", params=params)

    async def get_recommendations(self, *, artist_id: str, limit: int) -> dict[str, Any]:
        params = {"seed_artists": artist_id, "limit": limit}
        return await self._request("GET", "/recommendations", params=params)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.api_base_url.rstrip('/')}/{path.lstrip('/')}"
        try:
            return await self._execute_request(
                method=method,
                url=url,
                params=params,
                force_refresh=False,
            )
        except SpotifyRequestError as exc:
            if exc.status_code != HTTP_UNAUTHORIZED:
                raise
            return await self._execute_request(
                method=method,
                url=url,
                params=params,
                force_refresh=True,
            )

    async def _execute_request(
        self,
        *,
        method: str,
        url: str,
        params: dict[str, Any] | None,
        force_refresh: bool,
    ) -> dict[str, Any]:
        response = await self._send_request(
            method=method,
            url=url,
            params=params,
            force_refresh=force_refresh,
        )
        return self._parse_response(response)

    async def _send_request(
        self,
        *,
        method: str,
        url: str,
        params: dict[str, Any] | None,
        force_refresh: bool,
    ) -> httpx.Response:
        headers = await self._auth_headers(force_refresh=force_refresh)
        try:
            async with async_http_client(timeout=self.timeout) as client:
                return await client.request(method, url, params=params, headers=headers)
        except httpx.RequestError as exc:
            raise SpotifyRequestError(f"Spotify request failed: {exc}") from exc

    @staticmethod
    def _parse_response(response: httpx.Response) -> dict[str, Any]:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            raise SpotifyRequestError(
                f"Spotify request failed: HTTP {status_code}",
                status_code=status_code,
            ) from exc
        return response.json()

    async def _auth_headers(self, *, force_refresh: bool) -> dict[str, str]:
        token = await self.token_manager.get_access_token(force_refresh=force_refresh)
        return {"Authorization": f"Bearer {token}"}
