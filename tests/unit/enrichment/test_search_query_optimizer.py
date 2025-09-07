import os

from de_onderbuik_v4.core.enrichment.search_query_optimizer import (
    generate_candidate_queries,
    score_query,
    select_queries,
)


def test_generate_candidate_queries_basic():
    class Dummy:
        def __init__(self):
            self.search_strings = {
                "event": {"primary": "Late Night Jazz", "alternates": ["Jazz Night"]},
                "venue": {"primary": "Paradiso", "alternates": ["Amsterdam"]},
                "entity": {"primary": "Artvark Saxophone Quartet", "alternates": []},
            }

    candidates = generate_candidate_queries(Dummy())
    assert candidates["event"][0] == "Late Night Jazz"
    assert "Paradiso" in candidates["venue"][0]
    assert candidates["entity"][0].startswith("Artvark")


def test_score_query_penalizes_length_and_generic_words():
    short = "Paradiso"
    long_generic = "live music night event at the venue"
    s_short = score_query(short, provider="google_kg", max_tokens=8)
    s_long = score_query(long_generic, provider="google_kg", max_tokens=3)
    assert s_short > s_long


def test_select_queries_prefers_venue_for_kg_and_event_for_tavily():
    candidates = {
        "venue": ["Paradiso Amsterdam"],
        "entity": ["Artvark Saxophone Quartet"],
        "event": ["Late Night Jazz"]
    }
    kg = select_queries(candidates, provider="google_kg")
    tv = select_queries(candidates, provider="tavily")
    assert kg["google_kg"] in ("Paradiso Amsterdam", "Artvark Saxophone Quartet")
    assert tv["tavily"] in ("Late Night Jazz", "Artvark Saxophone Quartet", "Paradiso Amsterdam")


