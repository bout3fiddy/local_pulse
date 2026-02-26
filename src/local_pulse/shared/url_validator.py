"""SSRF-safe URL validation and fetching utilities."""

from __future__ import annotations

import ipaddress
import logging
import socket
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from urllib.parse import ParseResult, urlparse

import httpx
import requests

from local_pulse.shared.environment import is_cloud_run
from local_pulse.shared.http_client import async_http_client
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

ALLOWED_SCHEMES = {"http", "https"}
DEFAULT_TIMEOUT = 10
DEFAULT_MAX_REDIRECTS = 3
DEFAULT_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

BLOCKED_IP_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("::ffff:0:0/96"),
]

BLOCKED_HOSTNAMES = {
    "169.254.169.254",
    "169.254.170.2",
    "metadata.google.internal",
    "metadata.goog",
    "100.100.100.200",
    "kubernetes.default",
    "kubernetes.default.svc",
}


class URLValidationError(Exception):
    """Raised when URL validation fails."""


def _is_local_urls_allowed(*, allow_local_override: bool | None = None) -> bool:
    if allow_local_override is not None:
        if is_cloud_run() and allow_local_override:
            logger.warning(
                "SECURITY: allow_local_urls override ignored in Cloud Run. "
                "Localhost URLs are ALWAYS blocked in production."
            )
            return False
        return allow_local_override
    if is_cloud_run():
        if settings.allow_local_urls:
            logger.warning(
                "SECURITY: ALLOW_LOCAL_URLS is set but ignored in Cloud Run. "
                "Localhost URLs are ALWAYS blocked in production."
            )
        return False
    return settings.allow_local_urls


def extract_url_domain(url: str) -> str:
    parsed = urlparse(url)
    return parsed.netloc or parsed.path.split("/")[0]


def extract_url_path_segments(url: str) -> list[str]:
    parsed = urlparse(url)
    return parsed.path.strip("/").split("/")


def extract_id_from_url_prefix(url: str, prefix: str) -> str:
    return url[len(prefix) :].split("?", 1)[0].split("/", 1)[0]


def extract_spotify_id_and_type_from_url(
    web_url: str,
    entity_tokens: Mapping[str, str],
    default_entity_type: str,
) -> tuple[str, str]:
    for entity_type, token in entity_tokens.items():
        if token in web_url:
            spotify_id = web_url.split(token, 1)[1].split("?", 1)[0]
            return spotify_id, entity_type
    return "", default_entity_type


def _parse_url(url: str) -> ParseResult:
    try:
        return urlparse(url)
    except Exception as exc:
        raise URLValidationError("Invalid URL format") from exc


def _is_ip_blocked(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
        return any(ip in network for network in BLOCKED_IP_NETWORKS)
    except ValueError:
        # Invalid IP format - treat as blocked for safety.
        return True


def _resolve_hostname(hostname: str) -> list[str]:
    try:
        addr_info = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        return list({info[4][0] for info in addr_info})
    except socket.gaierror as exc:
        raise URLValidationError(f"Failed to resolve hostname: {hostname}") from exc


def _validate_scheme(parsed: ParseResult) -> None:
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise URLValidationError(
            f"URL scheme '{parsed.scheme}' not allowed. Only http/https permitted."
        )


def _validate_hostname(hostname: str) -> None:
    if hostname.lower() in BLOCKED_HOSTNAMES:
        logger.warning("Blocked hostname in URL: %s", hostname)
        raise URLValidationError("URL hostname is not allowed")


def _allow_localhost_ip(ip_str: str, *, allow_local_urls: bool) -> bool:
    return allow_local_urls and ip_str.startswith("127.")


def _validate_ip_address(ip_str: str, *, allow_local_urls: bool) -> None:
    if not _is_ip_blocked(ip_str):
        return
    if _allow_localhost_ip(ip_str, allow_local_urls=allow_local_urls):
        logger.debug("Allowing localhost IP in dev mode: %s", ip_str)
        return
    logger.warning("Blocked IP address in URL: %s", ip_str)
    raise URLValidationError("URL points to a restricted IP address")


def _validate_resolved_ips(
    hostname: str, resolved_ips: list[str], *, allow_local_urls: bool
) -> None:
    if not resolved_ips:
        raise URLValidationError(f"Could not resolve hostname: {hostname}")

    for ip in resolved_ips:
        if not _is_ip_blocked(ip):
            continue
        if _allow_localhost_ip(ip, allow_local_urls=allow_local_urls):
            logger.debug("Allowing localhost resolution in dev mode: %s -> %s", hostname, ip)
            continue
        logger.warning("Hostname %s resolves to blocked IP: %s", hostname, ip)
        raise URLValidationError("URL resolves to a restricted IP address")


def validate_url_safe(url: str, *, allow_local_urls: bool | None = None) -> str:
    if not url or not isinstance(url, str):
        raise URLValidationError("URL must be a non-empty string")

    url = url.strip()
    parsed = _parse_url(url)
    _validate_scheme(parsed)

    hostname = parsed.hostname
    if not hostname:
        raise URLValidationError("URL must have a valid hostname")

    _validate_hostname(hostname)
    allow_local = _is_local_urls_allowed(allow_local_override=allow_local_urls)

    try:
        ipaddress.ip_address(hostname)
        _validate_ip_address(hostname, allow_local_urls=allow_local)
        return url
    except ValueError:
        pass

    resolved_ips = _resolve_hostname(hostname)
    _validate_resolved_ips(hostname, resolved_ips, allow_local_urls=allow_local)
    logger.debug("URL validated as safe: %s", url[:100])
    return url


def _build_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    request_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        request_headers.update(headers)
    return request_headers


def _resolve_redirect_url(current_url: str, redirect_url: str) -> str:
    if redirect_url.startswith("/"):
        parsed = urlparse(current_url)
        return f"{parsed.scheme}://{parsed.netloc}{redirect_url}"
    return redirect_url


def _next_redirect_url(
    *,
    current_url: str,
    redirect_url: str | None,
    redirect_count: int,
    max_redirects: int,
) -> str:
    if redirect_count > max_redirects:
        raise URLValidationError(
            f"Too many redirects (max {max_redirects}). Possible redirect loop."
        )
    if not redirect_url:
        raise URLValidationError("Redirect response missing Location header")
    return _resolve_redirect_url(current_url, redirect_url)


@dataclass
class RedirectState:
    current_url: str
    redirect_count: int
    max_redirects: int

    def advance(self, redirect_url: str | None) -> None:
        self.redirect_count += 1
        self.current_url = _next_redirect_url(
            current_url=self.current_url,
            redirect_url=redirect_url,
            redirect_count=self.redirect_count,
            max_redirects=self.max_redirects,
        )


class RedirectTraversalEngine:
    """Shared redirect traversal engine with sync and async fetch adapters."""

    def __init__(
        self,
        *,
        validator: Callable[[str], str],
        request_headers: dict[str, str],
    ) -> None:
        self._validator = validator
        self._request_headers = request_headers

    def _before_fetch(self, state: RedirectState) -> None:
        self._validator(state.current_url)
        logger.debug(
            "Fetching URL (redirect %s): %s", state.redirect_count, state.current_url[:100]
        )

    @staticmethod
    def _is_redirect_response(response: requests.Response | httpx.Response) -> bool:
        return bool(response.is_redirect or response.is_permanent_redirect)

    @staticmethod
    def _maybe_advance_redirect(
        state: RedirectState,
        *,
        response: requests.Response | httpx.Response,
    ) -> bool:
        if not RedirectTraversalEngine._is_redirect_response(response):
            return False

        state.advance(response.headers.get("Location"))
        logger.info(
            "Following redirect %s/%s: %s",
            state.redirect_count,
            state.max_redirects,
            state.current_url[:100],
        )
        return True

    def run_sync(
        self,
        state: RedirectState,
        *,
        fetch: Callable[[str, dict[str, str]], requests.Response],
    ) -> requests.Response:
        while True:
            self._before_fetch(state)
            response = fetch(state.current_url, self._request_headers)
            if self._maybe_advance_redirect(state, response=response):
                continue
            return response

    async def run_async(
        self,
        state: RedirectState,
        *,
        fetch: Callable[[str, dict[str, str]], Awaitable[httpx.Response]],
    ) -> httpx.Response:
        while True:
            self._before_fetch(state)
            response = await fetch(state.current_url, self._request_headers)
            if self._maybe_advance_redirect(state, response=response):
                continue
            return response


def _follow_redirects_sync(
    state: RedirectState,
    *,
    validator: Callable[[str], str],
    request_headers: dict[str, str],
    timeout: int,
) -> requests.Response:
    engine = RedirectTraversalEngine(validator=validator, request_headers=request_headers)

    def _fetch(current_url: str, headers: dict[str, str]) -> requests.Response:
        return requests.get(
            current_url,
            timeout=timeout,
            allow_redirects=False,
            headers=headers,
        )

    return engine.run_sync(
        state,
        fetch=_fetch,
    )


async def _follow_redirects_async(
    state: RedirectState,
    *,
    validator: Callable[[str], str],
    request_headers: dict[str, str],
    timeout: int,
) -> httpx.Response:
    engine = RedirectTraversalEngine(validator=validator, request_headers=request_headers)

    async with async_http_client(timeout=timeout, follow_redirects=False) as client:

        async def _fetch(current_url: str, headers: dict[str, str]) -> httpx.Response:
            return await client.get(current_url, headers=headers)

        return await engine.run_async(
            state,
            fetch=_fetch,
        )


def safe_fetch(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    headers: Mapping[str, str] | None = None,
    validator: Callable[[str], str] = validate_url_safe,
) -> requests.Response:
    request_headers = _build_headers(headers)
    state = RedirectState(current_url=url, redirect_count=0, max_redirects=max_redirects)
    return _follow_redirects_sync(
        state,
        validator=validator,
        request_headers=request_headers,
        timeout=timeout,
    )


async def async_safe_fetch(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    headers: Mapping[str, str] | None = None,
    validator: Callable[[str], str] = validate_url_safe,
) -> httpx.Response:
    request_headers = _build_headers(headers)
    state = RedirectState(current_url=url, redirect_count=0, max_redirects=max_redirects)
    return await _follow_redirects_async(
        state,
        validator=validator,
        request_headers=request_headers,
        timeout=timeout,
    )
