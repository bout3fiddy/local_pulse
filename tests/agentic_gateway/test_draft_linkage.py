from __future__ import annotations

from apps.agentic_gateway.api.routes import _build_draft_metadata


def test_build_draft_metadata_minimal() -> None:
    payload = _build_draft_metadata(None, mode="agentic")
    assert payload["source"] == "agentic_gateway"
    assert payload["mode"] == "agentic"
    assert "instagram" not in payload


def test_build_draft_metadata_instagram_subset() -> None:
    metadata = {
        "post_url": "https://instagram.com/p/abc",
        "account_handle": "@venue",
        "account_url": "https://instagram.com/venue",
        "caption_text": "ignored",
        "location_name": "Amsterdam",
    }
    payload = _build_draft_metadata(metadata, mode="manual")
    assert payload["source"] == "agentic_gateway"
    assert payload["mode"] == "manual"
    instagram = payload.get("instagram", {})
    assert instagram["post_url"] == "https://instagram.com/p/abc"
    assert instagram["account_handle"] == "@venue"
    assert instagram["account_url"] == "https://instagram.com/venue"
    assert instagram["location_name"] == "Amsterdam"
    assert "caption_text" not in instagram
