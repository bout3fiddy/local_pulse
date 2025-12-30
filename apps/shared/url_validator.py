"""
URL Validator - SSRF Protection Module

Purpose:
    Provides centralized URL validation to prevent Server-Side Request Forgery (SSRF)
    attacks. All server-side HTTP requests to user-influenced URLs should use the
    safe_fetch() function or validate URLs with validate_url_safe() before making requests.

Security Features:
    - Scheme allowlist (http/https only)
    - DNS resolution to get actual IPs before connecting
    - Blocks private/loopback/link-local IP ranges
    - Blocks cloud metadata endpoints (AWS, GCP, Azure, Alibaba)
    - Disables automatic redirects, validates each redirect hop
    - Configurable redirect limit (default: 3)

Usage:
    from apps.shared.url_validator import safe_fetch, validate_url_safe, URLValidationError

    # Option 1: Use safe_fetch for complete protection
    try:
        response = safe_fetch(url, timeout=10, max_redirects=3)
    except URLValidationError as e:
        logger.warning(f"URL blocked: {e}")

    # Option 2: Validate URL before using your own HTTP client
    try:
        safe_url = validate_url_safe(url)
        # Now safe to use with requests.get(safe_url, allow_redirects=False)
    except URLValidationError as e:
        logger.warning(f"URL blocked: {e}")

Future Enhancement:
    For production hardening, consider network-level isolation:
    - Run scraping in separate Cloud Run service on isolated VPC
    - Configure egress firewall rules to block private IPs at network level
    - Use Cloud NAT with restricted egress
"""

import ipaddress
import logging
import os
import socket
from collections.abc import Mapping
from urllib.parse import urlparse

import httpx
import requests

from apps.shared.environment import is_cloud_run
from apps.shared.http_client import async_http_client

logger = logging.getLogger(__name__)


def _is_local_urls_allowed() -> bool:
    """
    Check if localhost URLs should be allowed.

    SECURITY: This is ONLY allowed when BOTH conditions are met:
    1. ALLOW_LOCAL_URLS environment variable is explicitly set to true
    2. NOT running in Cloud Run (production)

    This defense-in-depth approach ensures that even if ALLOW_LOCAL_URLS is
    accidentally set in production, the flag is ignored in Cloud Run.

    @return: True if localhost URLs should be allowed (local dev only)
    """
    env_allows_local = os.environ.get("ALLOW_LOCAL_URLS", "").lower() in ("true", "1", "yes")

    # CRITICAL: Never allow localhost in production (Cloud Run)
    if is_cloud_run():
        if env_allows_local:
            logger.warning(
                "SECURITY: ALLOW_LOCAL_URLS is set but ignored in Cloud Run. "
                "Localhost URLs are ALWAYS blocked in production."
            )
        return False

    return env_allows_local


# Evaluate once at module load (cached by is_cloud_run)
ALLOW_LOCAL_URLS = _is_local_urls_allowed()

# Blocked IP networks (RFC 1918 private, loopback, link-local, cloud metadata)
BLOCKED_IP_NETWORKS = [
    # IPv4 Private Networks (RFC 1918)
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    # IPv4 Loopback
    ipaddress.ip_network("127.0.0.0/8"),
    # IPv4 Link-Local (includes cloud metadata range)
    ipaddress.ip_network("169.254.0.0/16"),
    # IPv4 Carrier-Grade NAT
    ipaddress.ip_network("100.64.0.0/10"),
    # IPv6 Loopback
    ipaddress.ip_network("::1/128"),
    # IPv6 Link-Local
    ipaddress.ip_network("fe80::/10"),
    # IPv6 Unique Local Address (ULA)
    ipaddress.ip_network("fc00::/7"),
    # IPv4-mapped IPv6
    ipaddress.ip_network("::ffff:0:0/96"),
]

# Specific blocked hostnames (cloud metadata endpoints)
BLOCKED_HOSTNAMES = {
    # AWS EC2 metadata
    "169.254.169.254",
    # AWS ECS metadata
    "169.254.170.2",
    # GCP metadata
    "metadata.google.internal",
    "metadata.goog",
    # Azure metadata
    # Alibaba Cloud metadata
    "100.100.100.200",
    # Kubernetes
    "kubernetes.default",
    "kubernetes.default.svc",
}

# Allowed URL schemes
ALLOWED_SCHEMES = {"http", "https"}

# Default settings
DEFAULT_TIMEOUT = 10
DEFAULT_MAX_REDIRECTS = 3
DEFAULT_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


class URLValidationError(Exception):
    """
    Raised when URL validation fails.

    Contains a user-safe error message that doesn't leak internal network details.
    """

    pass


def extract_url_domain(url: str) -> str:
    """
    Extract domain from a URL.

    @param url: URL to parse
    @return: Domain portion or path root when no netloc
    """
    parsed = urlparse(url)
    return parsed.netloc or parsed.path.split("/")[0]


def extract_url_path_segments(url: str) -> list[str]:
    """
    Extract path segments from a URL.

    @param url: URL to parse
    @return: List of path segments (may include empty string for root path)
    """
    parsed = urlparse(url)
    return parsed.path.strip("/").split("/")


def extract_id_from_url_prefix(url: str, prefix: str) -> str:
    """
    Extract an ID from a URL prefix.

    Assumes the URL starts with the prefix.

    @param url: URL containing the ID
    @param prefix: Prefix to strip before extracting the ID
    @return: Extracted ID (without query params or trailing path segments)
    """
    return url[len(prefix) :].split("?", 1)[0].split("/", 1)[0]


def extract_spotify_id_and_type_from_url(
    web_url: str,
    entity_tokens: Mapping[str, str],
    default_entity_type: str,
) -> tuple[str, str]:
    """
    Extract a Spotify ID and entity type from a Spotify web URL.

    @param web_url: Spotify web URL
    @param entity_tokens: Mapping of entity type to URL token
    @param default_entity_type: Fallback entity type when not found
    @return: Tuple of (spotify_id, entity_type)
    """
    for entity_type, token in entity_tokens.items():
        if token in web_url:
            spotify_id = web_url.split(token, 1)[1].split("?", 1)[0]
            return spotify_id, entity_type

    return "", default_entity_type


def _is_ip_blocked(ip_str: str) -> bool:
    """
    Check if an IP address is in a blocked range.

    @param ip_str: IP address as string
    @return: True if blocked, False if safe
    """
    try:
        ip = ipaddress.ip_address(ip_str)
        return any(ip in network for network in BLOCKED_IP_NETWORKS)
    except ValueError:
        # Invalid IP format - treat as blocked for safety
        return True


def _resolve_hostname(hostname: str) -> list:
    """
    Resolve hostname to IP addresses.

    @param hostname: Hostname to resolve
    @return: List of resolved IP addresses
    @raises URLValidationError: If resolution fails
    """
    try:
        # Get all address info (IPv4 and IPv6)
        addr_info = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        ips = list({info[4][0] for info in addr_info})
        return ips
    except socket.gaierror as e:
        raise URLValidationError(f"Failed to resolve hostname: {hostname}") from e


def validate_url_safe(url: str) -> str:
    """
    Validate that a URL is safe for server-side requests.

    Performs comprehensive validation:
    1. Validates URL scheme (http/https only)
    2. Checks hostname against blocklist
    3. Resolves DNS and validates all resolved IPs
    4. Blocks private, loopback, and metadata IP ranges

    @param url: URL to validate
    @return: The validated URL (unchanged if safe)
    @raises URLValidationError: If URL is unsafe for server-side requests
    """
    if not url or not isinstance(url, str):
        raise URLValidationError("URL must be a non-empty string")

    url = url.strip()

    # Parse URL
    try:
        parsed = urlparse(url)
    except Exception as e:
        raise URLValidationError("Invalid URL format") from e

    # Validate scheme
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise URLValidationError(
            f"URL scheme '{parsed.scheme}' not allowed. Only http/https permitted."
        )

    # Validate hostname exists
    hostname = parsed.hostname
    if not hostname:
        raise URLValidationError("URL must have a valid hostname")

    # Check hostname against blocklist
    hostname_lower = hostname.lower()
    if hostname_lower in BLOCKED_HOSTNAMES:
        logger.warning(f"Blocked hostname in URL: {hostname}")
        raise URLValidationError("URL hostname is not allowed")

    # Check if hostname is already an IP address
    try:
        ip = ipaddress.ip_address(hostname)
        if _is_ip_blocked(str(ip)):
            # Allow localhost in local development mode
            if ALLOW_LOCAL_URLS and str(ip).startswith("127."):
                logger.debug(f"Allowing localhost URL in dev mode: {hostname}")
                return url
            logger.warning(f"Blocked IP address in URL: {hostname}")
            raise URLValidationError("URL points to a restricted IP address")
        return url
    except ValueError:
        # Not an IP address, it's a hostname - resolve it
        pass

    # Resolve hostname and validate all IPs
    try:
        resolved_ips = _resolve_hostname(hostname)
    except URLValidationError:
        raise

    if not resolved_ips:
        raise URLValidationError(f"Could not resolve hostname: {hostname}")

    # Check all resolved IPs
    for ip in resolved_ips:
        if _is_ip_blocked(ip):
            # Allow localhost in local development mode
            if ALLOW_LOCAL_URLS and ip.startswith("127."):
                logger.debug(f"Allowing localhost resolution in dev mode: {hostname} -> {ip}")
                continue
            logger.warning(f"Hostname {hostname} resolves to blocked IP: {ip}")
            raise URLValidationError("URL resolves to a restricted IP address")

    logger.debug(f"URL validated as safe: {url[:100]}")
    return url


def safe_fetch(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    headers: dict | None = None,
) -> requests.Response:
    """
    Fetch URL with comprehensive SSRF protection.

    Features:
    - Validates URL before request
    - Disables automatic redirects
    - Manually follows redirects up to max_redirects
    - Re-validates URL after each redirect
    - Uses timeout for all requests

    @param url: URL to fetch
    @param timeout: Request timeout in seconds (default: 10)
    @param max_redirects: Maximum redirect hops to follow (default: 3)
    @param headers: Optional additional headers
    @return: Final Response object
    @raises URLValidationError: If URL is unsafe
    @raises requests.RequestException: If request fails
    """
    # Build headers
    request_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        request_headers.update(headers)

    current_url = url
    redirect_count = 0

    while True:
        # Validate current URL
        validate_url_safe(current_url)

        logger.debug(f"Fetching URL (redirect {redirect_count}): {current_url[:100]}")

        # Make request with redirects disabled
        response = requests.get(
            current_url,
            timeout=timeout,
            allow_redirects=False,
            headers=request_headers,
        )

        # Check for redirect
        if response.is_redirect or response.is_permanent_redirect:
            redirect_count += 1

            if redirect_count > max_redirects:
                raise URLValidationError(
                    f"Too many redirects (max {max_redirects}). Possible redirect loop."
                )

            # Get redirect location
            redirect_url = response.headers.get("Location")
            if not redirect_url:
                raise URLValidationError("Redirect response missing Location header")

            # Handle relative redirects
            if redirect_url.startswith("/"):
                parsed = urlparse(current_url)
                redirect_url = f"{parsed.scheme}://{parsed.netloc}{redirect_url}"

            logger.info(
                f"Following redirect {redirect_count}/{max_redirects}: {redirect_url[:100]}"
            )
            current_url = redirect_url
            continue

        # Not a redirect - return the response
        return response


async def async_safe_fetch(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    headers: dict | None = None,
) -> httpx.Response:
    """
    Async version of safe_fetch using httpx.AsyncClient.

    Fetch URL with comprehensive SSRF protection using async I/O.

    Features:
    - Validates URL before request
    - Disables automatic redirects
    - Manually follows redirects up to max_redirects
    - Re-validates URL after each redirect
    - Uses timeout for all requests

    @param url: URL to fetch
    @param timeout: Request timeout in seconds (default: 10)
    @param max_redirects: Maximum redirect hops to follow (default: 3)
    @param headers: Optional additional headers
    @return: Final httpx.Response object
    @raises URLValidationError: If URL is unsafe
    @raises httpx.HTTPError: If request fails
    """
    # Build headers
    request_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        request_headers.update(headers)

    current_url = url
    redirect_count = 0

    async with async_http_client(timeout=timeout, follow_redirects=False) as client:
        while True:
            # Validate current URL
            validate_url_safe(current_url)

            logger.debug(f"Async fetching URL (redirect {redirect_count}): {current_url[:100]}")

            # Make request with redirects disabled
            response = await client.get(current_url, headers=request_headers)

            # Check for redirect
            if response.is_redirect:
                redirect_count += 1

                if redirect_count > max_redirects:
                    raise URLValidationError(
                        f"Too many redirects (max {max_redirects}). Possible redirect loop."
                    )

                # Get redirect location
                redirect_url = response.headers.get("Location")
                if not redirect_url:
                    raise URLValidationError("Redirect response missing Location header")

                # Handle relative redirects
                if redirect_url.startswith("/"):
                    parsed = urlparse(current_url)
                    redirect_url = f"{parsed.scheme}://{parsed.netloc}{redirect_url}"

                logger.info(
                    f"Following redirect {redirect_count}/{max_redirects}: {redirect_url[:100]}"
                )
                current_url = redirect_url
                continue

            # Not a redirect - return the response
            return response
