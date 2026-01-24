from __future__ import annotations

import asyncio


def test_update_context_appends_sections() -> None:
    from apps.agentic_gateway.gateway.context_doc import (
        update_context_doc_with_enrichment_async,
    )

    context_doc = "BASE CONTEXT"
    enriched_entities = [
        {
            "name": "Headliner",
            "entity_type": "musical_performer",
            "importance_score": 0.9,
            "spotify": {
                "url": "https://open.spotify.com/artist/abc123",
                "genres": ["rock"],
                "top_tracks": [{"name": "Track A"}],
            },
            "soundcloud": {
                "url": "https://soundcloud.com/headliner",
                "top_tracks": [{"title": "SC Track"}],
            },
        }
    ]

    updated = asyncio.run(
        update_context_doc_with_enrichment_async(context_doc, enriched_entities)
    )

    assert "=== SPOTIFY: Headliner ===" in updated
    assert "=== SOUNDCLOUD: Headliner ===" in updated
    assert "=== HEADLINER ===" in updated
    assert "Spotify URL: https://open.spotify.com/artist/abc123" in updated
