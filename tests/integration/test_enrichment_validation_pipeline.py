"""Integration test: validation + compilation + ChromaDB update path."""

import asyncio

from de_onderbuik_v4.core.enrichment.validation import validate_enrichment, compile_final_event_metadata


async def _dummy_orchestrator_flow():
    # Simulated stored event metadata
    event_meta = {
        "id": "evt_test123",
        "title": "Jazz Night at Paradiso",
        "venue": "Paradiso",
        "venue_name": "Paradiso",
        "city": "Amsterdam",
        "date": "2025-02-01",
    }
    # Simulated enrichment aggregation
    enrichment = {
        "venue_details": {
            "name": "Paradiso",
            "types": ["place", "venue"],
            "description": "Famous music venue in Amsterdam",
            "website": "https://www.paradiso.nl",
            "rating": 4.6,
            "user_ratings_total": 1250,
            "formatted_address": "Weteringschans 6-8, Amsterdam",
            "source": "google_places"
        },
        "artist_details": []
    }

    validation = validate_enrichment(event_meta, enrichment, {"min_relevance": 0.6})
    final_meta = compile_final_event_metadata(event_meta, validation)
    # Return metadata that would be written to ChromaDB
    return final_meta


def test_validation_pipeline_compiles_and_updates_metadata():
    loop = asyncio.new_event_loop()
    try:
        final_meta = loop.run_until_complete(_dummy_orchestrator_flow())
    finally:
        loop.close()

    assert final_meta.get("enriched") is True
    assert final_meta.get("venue_rating") == 4.6
    assert final_meta.get("validation_items_kept", 0) >= 1

