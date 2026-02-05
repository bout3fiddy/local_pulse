from __future__ import annotations

from typing import Any

from apps.agent.util.url_normalization import split_valid_invalid_urls


def validate_urls(urls: list[str]) -> dict[str, Any]:
    valid, invalid = split_valid_invalid_urls(urls, allow_local_urls=False)
    return {"valid_urls": valid, "invalid_urls": invalid}


__all__ = ["validate_urls"]
