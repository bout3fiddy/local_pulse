from __future__ import annotations

from apps.agentic_gateway.api.routes import _redact_metadata_for_artifacts


def test_redact_metadata_for_artifacts_minimal() -> None:
    assert _redact_metadata_for_artifacts(None) is None


def test_redact_metadata_for_artifacts_counts() -> None:
    payload = {
        "post_url": "https://instagram.com/p/abc",
        "caption_text": "Sensitive caption",
        "hashtags": ["#dance", "#amsterdam", ""],
        "mentions": ["@venue", None],
        "account_handle": "@venue",
        "location_name": "Amsterdam",
    }
    redacted = _redact_metadata_for_artifacts(payload)
    assert redacted is not None
    assert redacted["post_url"] == "https://instagram.com/p/abc"
    assert redacted["account_handle"] == "@venue"
    assert redacted["location_name"] == "Amsterdam"
    assert redacted["hashtags_count"] == 2
    assert redacted["mentions_count"] == 1
    assert "caption_text" not in redacted
