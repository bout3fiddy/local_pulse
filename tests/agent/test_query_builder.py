from __future__ import annotations

from apps.agent.search.models import SearchContext
from apps.agent.search.query_builder import build_entity_queries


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
