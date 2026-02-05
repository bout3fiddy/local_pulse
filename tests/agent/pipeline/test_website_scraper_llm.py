from __future__ import annotations

import pytest

from apps.pipeline.enrichment.scrapers.website_scraper_llm import _synthesize_batch_with_llm


class StubTextClient:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def generate_text_async(
        self,
        query: str,
        max_tokens: int | None = None,
        temperature: float = 0.0,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        _ = max_tokens
        _ = temperature
        _ = poster_id
        _ = run_id
        _ = stage
        self.queries.append(query)
        return "ok"


@pytest.mark.asyncio
async def test_synthesize_batch_uses_text_client() -> None:
    client = StubTextClient()

    result = await _synthesize_batch_with_llm(
        scraped_contents=["Example content"],
        api_key=None,
        model=None,
        text_client=client,
    )

    assert result == "ok"
    assert len(client.queries) == 1
    assert "WEBSITE CONTENTS" in client.queries[0]
