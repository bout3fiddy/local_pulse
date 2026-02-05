from __future__ import annotations

from apps.agent.pipeline.context_builder import build_search_context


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
    assert context.mentions == ["paradiso"]
    assert context.instagram_post_url == "https://instagram.com/p/abc"


def test_build_search_context_merges_caption_and_vision() -> None:
    context = build_search_context(
        {
            "caption_text": "Lineup @dj_one @dj.two #garage https://example.com",
            "location_name": "Amsterdam, Netherlands",
        },
        {
            "events": [
                {
                    "title": "Garage Night",
                    "datetime": "2026-02-13T00:00:00+01:00",
                    "location": "Parallel, Amsterdam, Netherlands",
                    "performers": ["DJ One", "DJ Two"],
                }
            ],
            "entities": [
                {"name": "Parallel", "entity_type": "venue"},
                {"name": "DJ Three", "entity_type": "musical_performer"},
            ],
        },
    )

    assert context.event_name == "Garage Night"
    assert context.event_date == "2026-02-13"
    assert context.venue_name == "Parallel"
    assert context.city == "Amsterdam"
    assert context.country == "Netherlands"
    assert "dj_one" in context.mentions
    assert "dj.two" in context.mentions
    assert "DJ One" in context.artists
    assert "DJ Two" in context.artists
    assert "DJ Three" in context.artists
