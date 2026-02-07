from __future__ import annotations

from apps.agent.search.models import SearchContext
from apps.agent.search.query_builder import build_entity_queries, build_ticketing_queries


def test_build_entity_queries_includes_mentions_and_tags() -> None:
    context = SearchContext(
        artists=["SLIM"],
        mentions=["dj_one"],
        tagged_accounts=["dj.two"],
        city="Amsterdam",
    )

    queries = build_entity_queries(context)

    assert any("SLIM" in query for query in queries)
    assert any("dj_one" in query for query in queries)
    assert any("dj.two" in query or "dj two" in query for query in queries)


def test_build_ticketing_queries_includes_platform_hint_when_caption_mentions_it() -> None:
    context = SearchContext(
        event_name="Walk & Talk",
        venue_name="TivoliVredenburg",
        city="Utrecht",
        instagram_caption="Tickets via TicketPlatformX - Link in Bio!",
    )
    queries = build_ticketing_queries(context)
    assert any("TicketPlatformX" in query for query in queries)
