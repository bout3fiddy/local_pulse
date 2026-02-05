from __future__ import annotations

from urllib.parse import urlparse

SOCIAL_DOMAINS = {
    "instagram.com",
    "facebook.com",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "threads.net",
}


def _domain_from_url(url: str) -> str:
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    host = (parsed.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def is_social_url(url: str) -> bool:
    domain = _domain_from_url(url)
    if not domain:
        return False
    if domain in SOCIAL_DOMAINS:
        return True
    return any(domain.endswith(f".{social}") for social in SOCIAL_DOMAINS)


__all__ = ["SOCIAL_DOMAINS", "is_social_url"]
