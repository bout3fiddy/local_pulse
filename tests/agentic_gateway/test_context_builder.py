from __future__ import annotations

from apps.agentic_gateway.gateway.context_builder import build_search_context


def test_build_search_context_maps_fields() -> None:
    context = build_search_context(
        {
            "event_name": "Dance Night",
            "venue_name": "Paradiso",
            "city": "Amsterdam",
            "caption_text": "Join us",
            "hashtags": ["#dance"],
            "mentions": ["@paradiso"],
            "post_url": "https://instagram.com/p/abc",
        }
    )

    assert context.event_name == "Dance Night"
    assert context.venue_name == "Paradiso"
    assert context.city == "Amsterdam"
    assert context.instagram_caption == "Join us"
    assert context.hashtags == ["#dance"]
    assert context.mentions == ["@paradiso"]
    assert context.instagram_post_url == "https://instagram.com/p/abc"
