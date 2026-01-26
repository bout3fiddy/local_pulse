from __future__ import annotations

from apps.agentic_gateway.api.models import InstagramMetadata


def test_instagram_metadata_normalization() -> None:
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
