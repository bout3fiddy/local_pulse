"""Unit tests for enrichment validation scoring and pruning."""

from de_onderbuik_v4.core.enrichment.validation import (
    build_validation_context,
    score_enrichment,
    prune_enrichment,
    validate_enrichment,
    compile_final_event_metadata,
)


def test_score_enrichment_basic_match():
    extraction = {
        "title": "Elektron at Vogelfrei",
        "venue_name": "Vogelfrei",
        "city": "Utrecht",
        "date": "2025-10-31",
    }
    item = {
        "name": "Vogelfrei",
        "types": ["place", "venue"],
        "description": "Event space in Utrecht",
        "website": "https://www.vogelfrei.nl"
    }

    ctx = build_validation_context(extraction, item)
    score, reasons = score_enrichment(ctx)

    assert 0.6 <= score <= 1.0
    assert any("name_overlap" in r for r in reasons)
    assert "location_match" in reasons


def test_prune_enrichment_fields():
    item = {
        "name": "Paradiso",
        "types": ["place", "venue"],
        "description": "Historic venue",
        "website": "https://www.paradiso.nl",
        "wikipedia_url": "https://en.wikipedia.org/wiki/Paradiso",
        "formatted_address": "Amsterdam",
        "rating": 4.6,
        "user_ratings_total": 1200,
        "price_level": 3,
        "formatted_phone_number": "+31 20 123 4567",
        "extraneous": "drop me"
    }
    pruned = prune_enrichment(item, {})
    assert "extraneous" not in pruned
    assert pruned["name"] == "Paradiso"
    assert pruned["rating"] == 4.6


def test_validate_and_compile_final_metadata_keeps_relevant():
    extraction = {
        "title": "Jazz Night at Paradiso",
        "venue_name": "Paradiso",
        "city": "Amsterdam",
        "date": "2025-02-01",
    }
    enrichment_results = {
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

    validation = validate_enrichment(extraction, enrichment_results, {"min_relevance": 0.6})
    meta = compile_final_event_metadata(extraction, validation)

    assert meta.get("enriched") is True
    assert "google_places" in meta.get("enrichment_sources", [])
    assert meta.get("venue_rating") == 4.6
    assert meta.get("venue_reviews_count") == 1250

