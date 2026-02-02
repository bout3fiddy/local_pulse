from __future__ import annotations

import pytest

from apps.agent.api.models import InstagramMetadata
from apps.shared import url_validator


def test_instagram_metadata_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["93.184.216.34"])
    payload = InstagramMetadata.model_validate(
        {
            "post_url": "ftp://not-allowed.example",
            "account_url": " https://instagram.com/venue ",
            "hashtags": "#dance",
            "mentions": ["@venue", ""],
            "caption_text": "  Big night  ",
        }
    )

    data = payload.model_dump(exclude_none=True)
    assert "post_url" not in data
    assert data["account_url"] == "https://instagram.com/venue"
    assert data["hashtags"] == ["#dance"]
    assert data["mentions"] == ["@venue"]
    assert data["caption_text"] == "Big night"
