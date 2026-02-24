"""Shared OAuth token manager primitives for provider extractors."""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class OAuthTokenRecord:
    """Normalized token payload returned by provider adapters."""

    access_token: str
    expires_in: int | None = None


class OAuthTokenManagerBase(ABC):
    """Shared cache, lock, and refresh orchestration for OAuth token managers."""

    def __init__(
        self,
        *,
        client_id: str | None,
        client_secret: str | None,
        oauth_url: str,
        timeout: float,
        logger: logging.Logger,
        expiry_buffer_seconds: int,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.oauth_url = oauth_url
        self.timeout = timeout
        self._logger = logger
        self._expiry_buffer_seconds = max(expiry_buffer_seconds, 0)
        self._access_token: str | None = None
        self._expires_at: float | None = None
        self._lock = asyncio.Lock()

    @staticmethod
    @abstractmethod
    def _http_client_factory(*, timeout: float) -> AbstractAsyncContextManager[httpx.AsyncClient]:
        """Build HTTP client context manager."""

    @abstractmethod
    def _validate_config(self) -> None:
        """Validate provider credentials before token retrieval."""

    @abstractmethod
    def _parse_token_response(self, payload: dict[str, Any]) -> OAuthTokenRecord:
        """Parse provider-specific token payload."""

    @abstractmethod
    def _build_request_error(
        self,
        detail: str,
        *,
        status_code: int | None = None,
    ) -> Exception:
        """Build provider-specific request error."""

    def _build_request_payload(self) -> dict[str, str]:
        return {"grant_type": "client_credentials"}

    def _build_request_headers(self) -> dict[str, str]:
        return {
            "Authorization": self._build_basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        }

    def _build_basic_auth_header(self) -> str:
        raw = f"{self.client_id}:{self.client_secret}".encode()
        encoded = base64.b64encode(raw).decode("ascii")
        return f"Basic {encoded}"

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
        """
        Return a valid OAuth token.

        Shared behavior:
        - lock-guarded refresh to avoid duplicate token requests
        - cache reuse while token remains valid
        """
        self._validate_config()
        if not force_refresh and self._is_token_valid():
            return self._access_token or ""

        async with self._lock:
            if not force_refresh and self._is_token_valid():
                return self._access_token or ""
            token_record = await self._fetch_token_record()
            self._set_token(token_record)
            return self._access_token or ""

    async def _fetch_token_record(self) -> OAuthTokenRecord:
        try:
            async with self._http_client_factory(timeout=self.timeout) as client:
                response = await client.post(
                    self.oauth_url,
                    data=self._build_request_payload(),
                    headers=self._build_request_headers(),
                )
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            self._logger.error("OAuth token request failed: %s", exc)
            raise self._build_request_error(f"HTTP {status_code}", status_code=status_code) from exc
        except httpx.RequestError as exc:
            self._logger.error("OAuth token request failed: %s", exc)
            raise self._build_request_error(str(exc)) from exc
        except (TypeError, ValueError) as exc:
            self._logger.error("OAuth token response was invalid JSON: %s", exc)
            raise self._build_request_error("Invalid token response payload") from exc

        try:
            return self._parse_token_response(payload)
        except (KeyError, TypeError, ValueError) as exc:
            self._logger.error("OAuth token response parsing failed: %s", exc)
            raise self._build_request_error("Invalid token response payload") from exc
