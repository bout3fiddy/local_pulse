"""SoundCloud OAuth token manager for client credentials flow."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from local_pulse.pipeline.enrichment.extractors.oauth_token_manager import (
    OAuthTokenManagerBase,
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


class SoundCloudTokenManager(OAuthTokenManagerBase):
    """Handle SoundCloud OAuth tokens with caching and renewal."""

    def __init__(
        self,
        *,
        client_id: str | None,
        client_secret: str | None,
        oauth_url: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        super().__init__(
            client_id=client_id,
            client_secret=client_secret,
            oauth_url=oauth_url or settings.soundcloud_oauth_url,
            timeout=timeout,
            logger=logger,
            expiry_buffer_seconds=TOKEN_EXPIRY_BUFFER_SECONDS,
        )
        self._validate_config()

    @staticmethod
    def _http_client_factory(*, timeout: float):
        return async_http_client(timeout=timeout)

    def _validate_config(self) -> None:
        if not self.client_id or not self.client_secret:
            raise SoundCloudConfigurationError(
                "SoundCloud Client ID/Secret required for OAuth token."
            )

    def _build_request_headers(self) -> dict[str, str]:
        headers = super()._build_request_headers()
        headers["Accept"] = "application/json"
        return headers

    async def get_token(self) -> str:
        """Return a valid access token, refreshing if needed."""
        return await super().get_token()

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

    def _build_request_error(
        self,
        detail: str,
        *,
        status_code: int | None = None,  # noqa: ARG002 - not used by soundcloud error type
    ) -> Exception:
        return SoundCloudRequestError(f"Failed to request SoundCloud token: {detail}")
