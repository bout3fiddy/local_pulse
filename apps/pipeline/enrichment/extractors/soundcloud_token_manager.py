"""SoundCloud OAuth token manager for client credentials flow."""

from __future__ import annotations

import base64
import logging
import time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.pipeline.enrichment.extractors.soundcloud_errors import (
    SoundCloudConfigurationError,
    SoundCloudRequestError,
    SoundCloudResponseError,
)
from apps.shared.http_client import async_http_client
from apps.shared.settings import settings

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
        self._access_token: str | None = None
        self._expires_at: float | None = None

    def _validate_config(self) -> None:
        if not self.client_id or not self.client_secret:
            raise SoundCloudConfigurationError(
                "SoundCloud Client ID/Secret required for OAuth token."
            )

    def _is_token_valid(self) -> bool:
        if not self._access_token:
            return False
        if not self._expires_at:
            return True
        return time.time() < (self._expires_at - TOKEN_EXPIRY_BUFFER_SECONDS)

    def _build_basic_auth_header(self) -> str:
        raw = f"{self.client_id}:{self.client_secret}".encode()
        encoded = base64.b64encode(raw).decode("ascii")
        return f"Basic {encoded}"

    async def get_token(self) -> str:
        """Return a valid access token, refreshing if needed."""
        self._validate_config()
        if self._is_token_valid():
            return self._access_token or ""

        payload = {"grant_type": "client_credentials"}
        headers = {
            "Authorization": self._build_basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }

        try:
            async with async_http_client(timeout=self.timeout) as client:
                response = await client.post(self.oauth_url, data=payload, headers=headers)
                response.raise_for_status()
                data: dict[str, Any] = response.json()
        except Exception as exc:
            logger.error("SoundCloud token request failed: %s", exc)
            raise SoundCloudRequestError(f"Failed to request SoundCloud token: {exc}") from exc

        try:
            token_payload = SoundCloudTokenPayload.model_validate(data)
        except ValidationError as exc:
            logger.error("SoundCloud token response invalid: %s", exc)
            raise SoundCloudResponseError("SoundCloud token response schema invalid") from exc

        self._access_token = token_payload.access_token
        if token_payload.expires_in:
            self._expires_at = time.time() + token_payload.expires_in
        else:
            self._expires_at = None

        return self._access_token
