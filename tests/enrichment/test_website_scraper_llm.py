"""Unit tests for website scraper LLM synthesis helper."""

from unittest.mock import AsyncMock

import pytest

from local_pulse.pipeline.enrichment.scrapers import website_scraper_llm


@pytest.mark.asyncio
async def test_synthesize_batch_with_llm_requires_api_key_and_model_without_client() -> None:
    with pytest.raises(ValueError, match="api_key and model are required"):
        await website_scraper_llm._synthesize_batch_with_llm(
            scraped_contents=["A"],
            api_key=None,
            model=None,
        )


@pytest.mark.asyncio
async def test_synthesize_batch_with_llm_uses_injected_text_client() -> None:
    text_client = AsyncMock()
    text_client.generate_text_async = AsyncMock(return_value="  - line one\n- line two  ")

    result = await website_scraper_llm._synthesize_batch_with_llm(
        scraped_contents=["first source", "second source"],
        api_key=None,
        model=None,
        max_tokens=600,
        poster_id="poster-1",
        run_id="run-1",
        stage="enrichment",
        text_client=text_client,
    )

    assert result == "- line one\n- line two"
    call = text_client.generate_text_async.await_args
    assert "first source\n\nsecond source" in call.args[0]
    assert call.kwargs["max_tokens"] == 600
    assert call.kwargs["poster_id"] == "poster-1"
    assert call.kwargs["run_id"] == "run-1"
    assert call.kwargs["stage"] == "enrichment"


@pytest.mark.asyncio
async def test_synthesize_batch_with_llm_builds_openrouter_client_when_needed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_client = AsyncMock()
    fake_client.generate_text_async = AsyncMock(return_value="summary")

    openrouter_calls: list[tuple[str, str]] = []

    class _FakeOpenRouterClient:
        def __init__(self, *, api_key: str, model: str) -> None:
            openrouter_calls.append((api_key, model))

        async def generate_text_async(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            return await fake_client.generate_text_async(*args, **kwargs)

    monkeypatch.setattr(website_scraper_llm, "create_llm_client", lambda **kwargs: _FakeOpenRouterClient(api_key=kwargs.get("api_key", ""), model=kwargs.get("model", "")))

    result = await website_scraper_llm._synthesize_batch_with_llm(
        scraped_contents=["facts"],
        api_key="key-123",
        model="model-abc",
        max_tokens=200,
    )

    assert result == "summary"
    assert openrouter_calls == [("key-123", "model-abc")]
