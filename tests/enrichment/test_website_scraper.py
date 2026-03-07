"""
Tests for Website Scraper Module Functions

Test Coverage:
    - scrape_and_synthesize_websites: Single URL, multiple URLs, empty URLs
    - _try_fallback_urls: URL shortener fallback, domain hint extraction
    - _extract_and_clean_html: HTML parsing, nav/footer/header removal, char truncation

Design Principles:
    - Tests behavior: inputs → expected outputs
    - Tests edge cases: empty, None, boundary values
    - Tests error paths: invalid input, expected exceptions
    - Uses fixtures for reusable test data (DRY)
    - Single responsibility per test method (SRP)
    - Mocks external dependencies (HTTP clients, LLM clients)
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from local_pulse.pipeline.enrichment.constants import WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS
from local_pulse.pipeline.enrichment.scrapers.website_scraper import (
    _build_structured_excerpt,
    _extract_and_clean_html,
    _try_fallback_urls,
    scrape_and_synthesize_websites,
)
from local_pulse.pipeline.enrichment.scrapers.website_scraper_fallback import (
    _build_fallback_candidates,
    _extract_domain_hint,
)
from local_pulse.shared.url_validator import URLValidationError

# =============================================================================
# Test Constants
# =============================================================================

SAMPLE_URL = "https://example.com/event/123"
SAMPLE_URL_2 = "https://artist.com/about"
SAMPLE_API_KEY = "test-api-key"
SAMPLE_MODEL = "google/gemini-3-flash-preview"
SAMPLE_POSTER_ID = "poster-123"
SAMPLE_RUN_ID = "run-456"
SAMPLE_STAGE = "enrichment"

HTML_CHAR_LIMIT = WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS
EXPECTED_URL_COUNT_FOR_MULTIPLE = 2


# =============================================================================
# Fixtures - Reusable Test Data (DRY Principle)
# =============================================================================


@pytest.fixture
def sample_html_content() -> bytes:
    """Sample HTML content with various elements."""
    return b"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Test Event</title>
        <script>console.log('test');</script>
        <style>.hidden { display: none; }</style>
    </head>
    <body>
        <header>Site Header Navigation</header>
        <nav>Menu Item 1 | Menu Item 2</nav>
        <main>
            <h1>Amazing Event Title</h1>
            <p>This is the main event description with important details.</p>
            <p>Event features live music, food, and entertainment.</p>
        </main>
        <footer>Copyright 2024 Example Corp</footer>
    </body>
    </html>
    """


@pytest.fixture
def long_html_content() -> bytes:
    """HTML content that exceeds 3000 character limit."""
    long_text = "A" * 4000
    return f"""
    <!DOCTYPE html>
    <html>
    <body>
        <main>{long_text}</main>
    </body>
    </html>
    """.encode()


@pytest.fixture
def empty_html_content() -> bytes:
    """Empty HTML content."""
    return b"""
    <!DOCTYPE html>
    <html>
    <body></body>
    </html>
    """


@pytest.fixture
def structured_html_content() -> bytes:
    """HTML content with JSON-LD event and ticket link."""
    return b"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Sample Event</title>
        <meta name="description" content="A great local event." />
        <script type="application/ld+json">
        {"@type": "Event", "name": "Sample Event", "startDate": "2026-02-03T20:00:00+01:00",
         "location": {"name": "Venue Name", "address": {"streetAddress": "Main St 1"}},
         "offers": {"price": "15", "priceCurrency": "EUR", "url": "https://tickets.example.com"}}
        </script>
    </head>
    <body>
        <main>
            <p>This event includes a live set and visuals.</p>
            <a href="https://tickets.example.com">Buy Tickets</a>
        </main>
    </body>
    </html>
    """


@pytest.fixture
def mock_httpx_response() -> MagicMock:
    """Mock httpx.Response with sample content."""
    response = MagicMock(spec=httpx.Response)
    response.content = (
        b"<html><body><p>Event details here with enough length to be meaningful "
        b"for scraping.</p></body></html>"
    )
    response.raise_for_status = MagicMock()
    response.url = "https://example.com/event/123"
    return response


# =============================================================================
# Tests: _extract_and_clean_html
# =============================================================================


class TestExtractAndCleanHtml:
    """Tests for HTML extraction and cleaning function."""

    def test_extract_and_clean_html_removes_nav(self, sample_html_content: bytes) -> None:
        """Verify that nav, footer, and header elements are removed."""
        result = _extract_and_clean_html(sample_html_content)

        # Nav, footer, header content should be removed
        assert "Site Header Navigation" not in result
        assert "Menu Item 1" not in result
        assert "Copyright 2024" not in result

        # Paragraph content should remain
        assert "main event description" in result

    def test_extract_and_clean_html_removes_script_and_style(
        self, sample_html_content: bytes
    ) -> None:
        """Verify that script and style elements are removed."""
        result = _extract_and_clean_html(sample_html_content)

        # Script and style content should be removed
        assert "console.log" not in result
        assert ".hidden" not in result
        assert "display: none" not in result

    def test_extract_and_clean_html_limits_chars(self, long_html_content: bytes) -> None:
        """Verify that output is truncated to 3000 characters."""
        result = _extract_and_clean_html(long_html_content)

        assert len(result) <= HTML_CHAR_LIMIT

    def test_extract_and_clean_html_preserves_main_content(
        self, sample_html_content: bytes
    ) -> None:
        """Verify that main content text is preserved."""
        result = _extract_and_clean_html(sample_html_content)

        assert "Event features live music" in result
        assert "food" in result
        assert "entertainment" in result

    def test_extract_and_clean_html_empty_content(self, empty_html_content: bytes) -> None:
        """Verify handling of empty HTML content."""
        result = _extract_and_clean_html(empty_html_content)

        assert result == "" or result.strip() == ""

    def test_extract_and_clean_html_normalizes_whitespace(self, sample_html_content: bytes) -> None:
        """Verify that whitespace is normalized (multiple spaces → single space)."""
        result = _extract_and_clean_html(sample_html_content)

        # No double spaces should remain after cleanup
        assert "  " not in result


class TestBuildStructuredExcerpt:
    """Tests for structured excerpt extraction."""

    def test_structured_excerpt_includes_event_json_ld(
        self, structured_html_content: bytes
    ) -> None:
        """JSON-LD event data should be included in structured excerpt."""
        result = _build_structured_excerpt(SAMPLE_URL, structured_html_content)

        assert "JSON-LD Events" in result
        assert "Sample Event" in result
        assert "tickets.example.com" in result

    def test_structured_excerpt_includes_ticket_urls(
        self, structured_html_content: bytes
    ) -> None:
        """Ticket URLs should be extracted into the excerpt."""
        result = _build_structured_excerpt(SAMPLE_URL, structured_html_content)

        assert "Ticket URLs" in result
        assert "https://tickets.example.com" in result


# =============================================================================
# Tests: _try_fallback_urls
# =============================================================================


class TestTryFallbackUrls:
    """Tests for URL shortener fallback functionality."""

    def test_extract_domain_hint_uses_path_token_present_in_poster_text(self) -> None:
        hint = _extract_domain_hint(
            "https://qr.link/e/Vogelfrei",
            "Lineup at VOGELFREI this weekend",
        )
        assert hint == "vogelfrei"

    def test_build_fallback_candidates_uses_registry_order(self) -> None:
        candidates = _build_fallback_candidates("vogelfrei")
        assert [candidate.url for candidate in candidates] == [
            "https://www.vogelfrei.com",
            "https://www.vogelfrei.org",
            "https://www.vogelfrei.net",
            "https://www.vogelfrei.io",
            "https://www.vogelfrei.co",
        ]

    @pytest.mark.asyncio
    async def test_try_fallback_urls_no_domain_hint(self) -> None:
        """Verify that None is returned when no domain hint is found."""
        # URL path doesn't match poster text
        url = "https://qr.link/e/xyz"
        poster_text = "Event at The Venue"

        result = await _try_fallback_urls(url, poster_text)

        assert result is None

    @pytest.mark.asyncio
    async def test_try_fallback_urls_finds_alternative(self) -> None:
        """Verify that fallback URL is tried when domain hint matches poster text."""
        url = "https://qr.link/e/Vogelfrei"
        poster_text = "VOGELFREI presents live music"

        # Mock async_safe_fetch to return a successful response
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.raise_for_status = MagicMock()
        mock_response.url = "https://www.vogelfrei.com"

        with patch(
            "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
            new_callable=AsyncMock,
            return_value=mock_response,
        ):
            result = await _try_fallback_urls(url, poster_text)

            assert result is not None
            assert result == mock_response

    @pytest.mark.asyncio
    async def test_try_fallback_urls_all_tlds_fail(self) -> None:
        """Verify that None is returned when all fallback TLDs fail."""
        url = "https://qr.link/e/TestVenue"
        poster_text = "TestVenue music event"

        # Mock async_safe_fetch to raise connection errors
        with patch(
            "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
            new_callable=AsyncMock,
            side_effect=httpx.ConnectError("Connection failed"),
        ):
            result = await _try_fallback_urls(url, poster_text)

            assert result is None

    @pytest.mark.asyncio
    async def test_try_fallback_urls_url_validation_error(self) -> None:
        """Verify that URLValidationError is handled gracefully."""
        url = "https://qr.link/e/TestEvent"
        poster_text = "TestEvent presents..."

        with patch(
            "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
            new_callable=AsyncMock,
            side_effect=URLValidationError("Blocked by security policy"),
        ):
            result = await _try_fallback_urls(url, poster_text)

            assert result is None

    @pytest.mark.asyncio
    async def test_try_fallback_urls_short_path_part_ignored(self) -> None:
        """Verify that short path parts (<=3 chars) are not used as domain hints."""
        url = "https://qr.link/e/ab"  # "ab" is too short
        poster_text = "ab music night"

        result = await _try_fallback_urls(url, poster_text)

        assert result is None


# =============================================================================
# Tests: scrape_and_synthesize_websites
# =============================================================================


class TestScrapeAndSynthesizeWebsites:
    """Tests for the main website scraping and synthesis function."""

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_empty_urls(self) -> None:
        """Verify that empty string is returned for empty URL list."""
        result = await scrape_and_synthesize_websites(
            urls=[],
            api_key=SAMPLE_API_KEY,
            model=SAMPLE_MODEL,
        )

        assert result.summary == ""
        assert result.structured_content == ""
        assert result.used_llm is False

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_none_and_empty_strings(
        self,
    ) -> None:
        """Verify that None and empty string URLs are filtered out."""
        result = await scrape_and_synthesize_websites(
            urls=["", "   ", None],  # type: ignore[list-item]
            api_key=SAMPLE_API_KEY,
            model=SAMPLE_MODEL,
        )

        assert result.summary == ""
        assert result.structured_content == ""
        assert result.used_llm is False

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_single_url(
        self, mock_httpx_response: MagicMock
    ) -> None:
        """Verify successful scraping and synthesis of a single URL."""
        # Mock async_safe_fetch
        with (
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
                new_callable=AsyncMock,
                return_value=mock_httpx_response,
            ),
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper._synthesize_batch_with_llm",
                new_callable=AsyncMock,
                return_value="Synthesized event content from website.",
            ) as mock_synthesize,
        ):
            result = await scrape_and_synthesize_websites(
                urls=[SAMPLE_URL],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
                poster_id=SAMPLE_POSTER_ID,
            )

            assert result.summary == "Synthesized event content from website."
            assert result.used_llm is True
            mock_synthesize.assert_called_once()

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_multiple_urls(
        self, mock_httpx_response: MagicMock
    ) -> None:
        """Verify successful batching of multiple URLs into single LLM call."""
        with (
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
                new_callable=AsyncMock,
                return_value=mock_httpx_response,
            ),
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper._synthesize_batch_with_llm",
                new_callable=AsyncMock,
                return_value="Combined synthesis of both websites.",
            ) as mock_synthesize,
        ):
            result = await scrape_and_synthesize_websites(
                urls=[SAMPLE_URL, SAMPLE_URL_2],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
            )

            assert result.summary == "Combined synthesis of both websites."
            assert result.used_llm is True
            # Verify synthesis was called once with both URLs' content
            mock_synthesize.assert_called_once()
            call_args = mock_synthesize.call_args
            scraped_contents = call_args.kwargs.get("scraped_contents") or call_args.args[0]
            assert len(scraped_contents) == EXPECTED_URL_COUNT_FOR_MULTIPLE

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_skips_llm_when_structured_data(
        self, structured_html_content: bytes
    ) -> None:
        """Structured JSON-LD should produce summary without LLM."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.content = structured_html_content
        mock_response.raise_for_status = MagicMock()
        mock_response.url = SAMPLE_URL

        with (
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
                new_callable=AsyncMock,
                return_value=mock_response,
            ),
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper._synthesize_batch_with_llm",
                new_callable=AsyncMock,
            ) as mock_synthesize,
        ):
            result = await scrape_and_synthesize_websites(
                urls=[SAMPLE_URL],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
            )

            assert result.used_llm is False
            assert "Sample Event" in result.summary
            mock_synthesize.assert_not_called()

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_deduplicates_urls(
        self, mock_httpx_response: MagicMock
    ) -> None:
        """Verify that duplicate URLs are deduplicated."""
        with (
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
                new_callable=AsyncMock,
                return_value=mock_httpx_response,
            ) as mock_fetch,
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper._synthesize_batch_with_llm",
                new_callable=AsyncMock,
                return_value="Deduplicated content.",
            ),
        ):
            result = await scrape_and_synthesize_websites(
                urls=[SAMPLE_URL, SAMPLE_URL, SAMPLE_URL.upper()],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
            )

            # Should only fetch once due to deduplication
            assert mock_fetch.call_count == 1
            assert result.summary == "Deduplicated content."
            assert result.used_llm is True

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_handles_fetch_failure(
        self,
    ) -> None:
        """Verify graceful handling when fetch fails."""
        with patch(
            "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
            new_callable=AsyncMock,
            side_effect=URLValidationError("Blocked URL"),
        ):
            result = await scrape_and_synthesize_websites(
                urls=[SAMPLE_URL],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
            )

            # Should return empty string when all URLs fail
            assert result.summary == ""
            assert result.used_llm is False

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_tries_fallback_on_connection_error(
        self, mock_httpx_response: MagicMock
    ) -> None:
        """Verify that fallback URLs are tried when connection fails."""
        # First call fails with ConnectError, but _try_fallback_urls will be called
        with (
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
                new_callable=AsyncMock,
                side_effect=httpx.ConnectError("Connection refused"),
            ),
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper._try_fallback_urls",
                new_callable=AsyncMock,
                return_value=mock_httpx_response,
            ) as mock_fallback,
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper._synthesize_batch_with_llm",
                new_callable=AsyncMock,
                return_value="Content from fallback URL.",
            ),
        ):
            result = await scrape_and_synthesize_websites(
                urls=["https://qr.link/e/TestVenue"],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
                poster_text="TestVenue presents live music",
            )

            # Fallback should have been called
            mock_fallback.assert_called_once()
            assert result.summary == "Content from fallback URL."
            assert result.used_llm is True

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_empty_content_not_added(
        self,
    ) -> None:
        """Verify that URLs returning empty content are not added to batch."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.content = b"<html><body></body></html>"
        mock_response.raise_for_status = MagicMock()

        with patch(
            "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
            new_callable=AsyncMock,
            return_value=mock_response,
        ):
            result = await scrape_and_synthesize_websites(
                urls=[SAMPLE_URL],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
            )

            # Empty content means no synthesis, return empty
            assert result.summary == ""
            assert result.used_llm is False

    @pytest.mark.asyncio
    async def test_scrape_and_synthesize_websites_passes_tracking_params(
        self, mock_httpx_response: MagicMock
    ) -> None:
        """Verify that poster_id, run_id, and stage are passed to synthesis."""
        with (
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper.async_safe_fetch",
                new_callable=AsyncMock,
                return_value=mock_httpx_response,
            ),
            patch(
                "local_pulse.pipeline.enrichment.scrapers.website_scraper._synthesize_batch_with_llm",
                new_callable=AsyncMock,
                return_value="Tracked content.",
            ) as mock_synthesize,
        ):
            await scrape_and_synthesize_websites(
                urls=[SAMPLE_URL],
                api_key=SAMPLE_API_KEY,
                model=SAMPLE_MODEL,
                max_tokens=321,
                poster_id=SAMPLE_POSTER_ID,
                run_id=SAMPLE_RUN_ID,
                stage=SAMPLE_STAGE,
            )

            # Verify tracking params were passed
            call_kwargs = mock_synthesize.call_args.kwargs
            assert call_kwargs.get("poster_id") == SAMPLE_POSTER_ID
            assert call_kwargs.get("run_id") == SAMPLE_RUN_ID
            assert call_kwargs.get("stage") == SAMPLE_STAGE
            assert call_kwargs.get("max_tokens") == 321
