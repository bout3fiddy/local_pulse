"""SoundCloud OAuth token manager for client credentials flow."""

import asyncio
import base64
import logging
import time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from local_pulse.pipeline.enrichment.extractors.oauth_token_manager import (
    OAuthTokenRecord,
)
from local_pulse.pipeline.enrichment.extractors.soundcloud_errors import (
    SoundCloudConfigurationError,
    SoundCloudRequestError,
    SoundCloudResponseError,
)
from local_pulse.shared.http_client import async_http_client
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

TOKEN_EXPIRY_BUFFER_SECONDS = 60


class SoundCloudTokenPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    access_token: str = Field(..., validation_alias="access_token")
    token_type: str | None = Field(default=None, validation_alias="token_type")
    expires_in: int | None = Field(default=None, validation_alias="expires_in")


class SoundCloudTokenManager:
    """Handle SoundCloud OAuth tokens with caching and renewal."""

    def __init__(
        self,
        *,
        client_id: str | None,
        client_secret: str | None,
        oauth_url: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.oauth_url = oauth_url or settings.soundcloud_oauth_url
        self.timeout = timeout
        self._expiry_buffer_seconds = max(TOKEN_EXPIRY_BUFFER_SECONDS, 0)
        self._access_token: str | None = None
        self._expires_at: float | None = None
        self._lock = asyncio.Lock()
        self._validate_config()

    def _validate_config(self) -> None:
        if not self.client_id or not self.client_secret:
            raise SoundCloudConfigurationError(
                "SoundCloud Client ID/Secret required for OAuth token."
            )

    def _is_token_valid(self) -> bool:
        if not self._access_token:
            return False
        if self._expires_at is None:
            return True
        return time.monotonic() < self._expires_at

    def _set_token(self, token_record: OAuthTokenRecord) -> None:
        self._access_token = token_record.access_token
        if token_record.expires_in is None:
            self._expires_at = None
            return
        ttl_seconds = max(token_record.expires_in - self._expiry_buffer_seconds, 0)
        self._expires_at = time.monotonic() + ttl_seconds

    async def get_token(self, *, force_refresh: bool = False) -> str:
        """Return a valid access token, refreshing if needed."""
        self._validate_config()
        if not force_refresh and self._is_token_valid():
            return self._access_token or ""

        async with self._lock:
            if not force_refresh and self._is_token_valid():
                return self._access_token or ""
            token_record = await self._fetch_token_record()
            self._set_token(token_record)
            return self._access_token or ""

    def _build_basic_auth_header(self) -> str:
        raw = f"{self.client_id}:{self.client_secret}".encode()
        encoded = base64.b64encode(raw).decode("ascii")
        return f"Basic {encoded}"

    def _build_request_headers(self) -> dict[str, str]:
        return {
            "Authorization": self._build_basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }

    async def _fetch_token_record(self) -> OAuthTokenRecord:
        headers = self._build_request_headers()
        data = {"grant_type": "client_credentials"}

        try:
            async with async_http_client(timeout=self.timeout) as client:
                response = await client.post(
                    self.oauth_url,
                    data=data,
                    headers=headers,
                )
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
        except Exception as exc:
            logger.error("OAuth token request failed: %s", exc)
            raise SoundCloudRequestError(
                f"Failed to request SoundCloud token: {exc}"
            ) from exc

        return self._parse_token_response(payload)

    def _parse_token_response(self, payload: dict[str, Any]) -> OAuthTokenRecord:
        try:
            token_payload = SoundCloudTokenPayload.model_validate(payload)
        except ValidationError as exc:
            logger.error("SoundCloud token response invalid: %s", exc)
            raise SoundCloudResponseError("SoundCloud token response schema invalid") from exc

        return OAuthTokenRecord(
            access_token=token_payload.access_token,
            expires_in=token_payload.expires_in,
        )
