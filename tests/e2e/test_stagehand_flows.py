"""Stagehand-based E2E flows for the Local Pulse SPA."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, AsyncGenerator

import pytest
from dotenv import load_dotenv

pytest.importorskip("stagehand")

from stagehand import Stagehand, StagehandConfig  # noqa: E402

load_dotenv()

pytestmark = [pytest.mark.stagehand]

DEFAULT_BASE_URL = "http://localhost:3000"
DEFAULT_SEARCH_QUERY = "jazz"
DEFAULT_MODEL_NAME = "openrouter/google/gemini-2.5-flash-lite"
DEFAULT_MODEL_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_DOM_SETTLE_MS = 30_000
DEFAULT_HEADLESS = True

SEARCH_RESULTS_WAIT_MS = 1_500
SEARCH_CLEAR_WAIT_MS = 750
EVENT_MODAL_WAIT_MS = 1_000
LIKE_TOGGLE_WAIT_MS = 750
UPLOAD_STEP_WAIT_MS = 1_000
PUBLISH_MODAL_WAIT_MS = 1_000
CONSENT_MODAL_WAIT_MS = 1_000
ONBOARDING_MODAL_WAIT_MS = 1_000
MODAL_TRANSITION_WAIT_MS = 750
UPLOAD_INPUT_WAIT_MS = 2_000
FOOTER_SCROLL_WAIT_MS = 500

SEARCH_EMPTY_MESSAGE = "sorry i couldnt find what you were looking for"
HERO_TITLE = "Discover your city's pulse"
CONSENT_MODAL_TITLE = "Privacy preferences"
CONSENT_ACCEPT_LABEL = "Accept all"
CONSENT_REJECT_LABEL = "Reject non-essential"
ONBOARDING_TITLE = "Tell us about you"
ONBOARDING_DISMISS_LABEL = "Not now"
LOGIN_MODAL_TITLE = "Sign In"
UPLOAD_MODAL_TITLE = "Publish Poster"
UPLOAD_NEW_LABEL = "New Upload"
FEATURED_SECTION_TITLE = "Featured Events"
ABOUT_TITLE = "About Local Pulse"
PRIVACY_TITLE = "Privacy Policy"
TERMS_TITLE = "Terms of Service"
NOT_FOUND_TITLE = "Page Not Found"
UPLOAD_AUTH_FALLBACK_TEXT = "Please sign in to upload posters."

RESULTS_HEADER_PATTERN = re.compile(
    r'Results for "(?P<query>.+)".*?(?P<count>\d+)\s+events',
    re.IGNORECASE,
)
SEARCH_INPUT_RE = re.compile(r"search events", re.IGNORECASE)
EXPLORE_BUTTON_RE = re.compile(r"^explore$", re.IGNORECASE)
CLEAR_SEARCH_RE = re.compile(r"clear search", re.IGNORECASE)
LIKE_BUTTON_RE = re.compile(r"like event|unlike event", re.IGNORECASE)
SHARE_BUTTON_RE = re.compile(r"^share$", re.IGNORECASE)
CLOSE_BUTTON_RE = re.compile(r"^close$", re.IGNORECASE)
FEATURED_NEXT_RE = re.compile(r"next featured event", re.IGNORECASE)
FEATURED_PREV_RE = re.compile(r"previous featured event", re.IGNORECASE)


def _get_env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _get_base_url() -> str:
    return (
        os.getenv("STAGEHAND_BASE_URL")
        or os.getenv("LOCAL_PULSE_BASE_URL")
        or os.getenv("SITE_URL")
        or DEFAULT_BASE_URL
    )


def _get_upload_file() -> Path | None:
    configured = os.getenv("STAGEHAND_UPLOAD_FILE")
    if configured:
        return Path(configured)

    default_file = Path("rave-ui.png")
    return default_file if default_file.exists() else None


def _build_stagehand_config() -> StagehandConfig:
    env = os.getenv("STAGEHAND_ENV", "LOCAL")
    model_name = os.getenv("STAGEHAND_MODEL_NAME", DEFAULT_MODEL_NAME)
    headless = _get_env_bool("STAGEHAND_HEADLESS", DEFAULT_HEADLESS)
    model_base_url = os.getenv("STAGEHAND_MODEL_BASE_URL")
    if not model_base_url and model_name.startswith("openrouter/"):
        model_base_url = DEFAULT_MODEL_BASE_URL
    model_client_options = {"baseURL": model_base_url} if model_base_url else None

    return StagehandConfig(
        env=env,
        api_key=os.getenv("BROWSERBASE_API_KEY"),
        project_id=os.getenv("BROWSERBASE_PROJECT_ID"),
        model_name=model_name,
        model_api_key=os.getenv("MODEL_API_KEY"),
        model_client_options=model_client_options,
        verbose=int(os.getenv("STAGEHAND_VERBOSE", "1")),
        dom_settle_timeout_ms=int(os.getenv("STAGEHAND_DOM_SETTLE_TIMEOUT_MS", DEFAULT_DOM_SETTLE_MS)),
        self_heal=True,
        headless=headless,
    )


def _require_model_api_key() -> None:
    if not os.getenv("MODEL_API_KEY"):
        pytest.skip("MODEL_API_KEY is required to run Stagehand tests.")


@pytest.fixture
async def stagehand_page() -> AsyncGenerator[Any, None]:
    _require_model_api_key()
    async with Stagehand(_build_stagehand_config()) as stagehand:
        yield stagehand.page


async def _open_home(
    page: Any,
    *,
    dismiss_consent: bool = True,
    dismiss_onboarding: bool = True,
) -> None:
    await page.goto(_get_base_url())
    await page.wait_for_load_state("networkidle")

    if dismiss_consent:
        await _dismiss_consent_modal(page)
    if dismiss_onboarding:
        await _dismiss_onboarding_modal(page)


async def _dismiss_consent_modal(page: Any) -> bool:
    heading = page.get_by_role("heading", name=re.compile(CONSENT_MODAL_TITLE, re.IGNORECASE))
    if not await heading.is_visible():
        return False

    await page.act(f"Click the '{CONSENT_ACCEPT_LABEL}' button")
    await page.wait_for_timeout(CONSENT_MODAL_WAIT_MS)
    return True


async def _dismiss_onboarding_modal(page: Any) -> bool:
    heading = page.get_by_role("heading", name=re.compile(ONBOARDING_TITLE, re.IGNORECASE))
    if not await heading.is_visible():
        return False

    await page.act(f"Click the '{ONBOARDING_DISMISS_LABEL}' button")
    await page.wait_for_timeout(ONBOARDING_MODAL_WAIT_MS)
    return True


def _parse_results_header(text: str) -> tuple[str, int] | None:
    match = RESULTS_HEADER_PATTERN.search(text)
    if not match:
        return None
    query = match.group("query").strip()
    count = int(match.group("count"))
    return query, count


async def _scroll_to_footer(page: Any) -> None:
    footer = page.locator("footer")
    if await footer.count() == 0:
        return
    await footer.scroll_into_view_if_needed()
    await page.wait_for_timeout(FOOTER_SCROLL_WAIT_MS)


async def _event_modal_open(page: Any) -> bool:
    return await page.locator(".expansion-grid").is_visible()


async def _open_grid_event_modal(page: Any) -> bool:
    cards = page.locator(".poster-card")
    if await cards.count() == 0:
        return False
    await page.act("Click the first event card in the grid")
    await page.wait_for_timeout(EVENT_MODAL_WAIT_MS)
    return await _event_modal_open(page)


async def _open_featured_event_by_index(page: Any, index: int) -> bool:
    section = page.get_by_role("heading", name=re.compile(FEATURED_SECTION_TITLE, re.IGNORECASE))
    if not await section.is_visible():
        return False

    await section.scroll_into_view_if_needed()
    cards = page.locator(".featured-carousel-card")
    if await cards.count() <= index:
        return False

    card = cards.nth(index)
    await card.scroll_into_view_if_needed()
    await page.act(f"Click the featured event card number {index + 1}")
    await page.wait_for_timeout(EVENT_MODAL_WAIT_MS)
    if await _event_modal_open(page):
        return True

    await page.act(f"Click the featured event card number {index + 1}")
    await page.wait_for_timeout(EVENT_MODAL_WAIT_MS)
    return await _event_modal_open(page)


async def _open_featured_event_modal(page: Any) -> bool:
    return await _open_featured_event_by_index(page, 0)


async def _open_any_event_modal(page: Any) -> bool:
    if await _open_grid_event_modal(page):
        return True
    return await _open_featured_event_modal(page)


async def _assert_event_modal_ready(page: Any) -> None:
    poster_image = page.locator(".expansion-grid img").first
    alt_text = await poster_image.get_attribute("alt")
    assert alt_text is not None
    assert alt_text.strip() != ""

    like_button = page.get_by_role("button", name=LIKE_BUTTON_RE)
    share_button = page.get_by_role("button", name=SHARE_BUTTON_RE)
    assert await like_button.is_visible()
    assert await share_button.is_visible()


async def _open_share_modal(page: Any) -> bool:
    share_button = page.get_by_role("button", name=SHARE_BUTTON_RE)
    if not await share_button.is_visible():
        return False
    await page.act("Click the Share button")
    await page.wait_for_timeout(MODAL_TRANSITION_WAIT_MS)

    share_heading = page.get_by_role("heading", name=re.compile("Share Event", re.IGNORECASE))
    return await share_heading.is_visible()


async def _close_event_modal(page: Any) -> None:
    close_button = page.locator(".modal-backdrop .close-btn")
    if await close_button.is_visible():
        await page.act("Click the close button")
        await page.wait_for_timeout(MODAL_TRANSITION_WAIT_MS)


async def _close_active_modal(page: Any) -> None:
    await page.keyboard.press("Escape")
    await page.wait_for_timeout(MODAL_TRANSITION_WAIT_MS)


async def _open_publish_modal(page: Any) -> None:
    await page.act("Click the Publish button")
    await page.wait_for_timeout(PUBLISH_MODAL_WAIT_MS)


async def _login_modal_visible(page: Any) -> bool:
    heading = page.get_by_role("heading", name=re.compile(LOGIN_MODAL_TITLE, re.IGNORECASE))
    return await heading.is_visible()


async def _upload_modal_visible(page: Any) -> bool:
    heading = page.get_by_role("heading", name=re.compile(UPLOAD_MODAL_TITLE, re.IGNORECASE))
    return await heading.is_visible()


async def _close_upload_modal(page: Any) -> None:
    close_button = page.get_by_role("button", name=CLOSE_BUTTON_RE)
    if await close_button.is_visible():
        await page.act("Click the Close button")
        await page.wait_for_timeout(MODAL_TRANSITION_WAIT_MS)


@pytest.mark.asyncio
async def test_stagehand_search_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    await _open_home(page)

    await page.act("Click the search input")
    await page.act(f"Type '{DEFAULT_SEARCH_QUERY}' into the search input")
    await page.act("Click the Explore button")
    await page.wait_for_load_state("networkidle")
    await page.wait_for_timeout(SEARCH_RESULTS_WAIT_MS)

    header = page.locator(".search-results-title")
    if await header.is_visible():
        header_text = (await header.text_content()) or ""
        parsed = _parse_results_header(header_text)
        assert parsed is not None
        query, count = parsed
        assert query.lower().strip() == DEFAULT_SEARCH_QUERY.lower().strip()
        assert count >= 0

        clear_button = page.get_by_role("button", name=CLEAR_SEARCH_RE)
        if await clear_button.is_visible():
            await page.act("Click the Clear search button")
            await page.wait_for_timeout(SEARCH_CLEAR_WAIT_MS)
            hero_heading = page.get_by_role("heading", name=re.compile(HERO_TITLE, re.IGNORECASE))
            assert await hero_heading.is_visible()
    else:
        empty_message = page.get_by_text(SEARCH_EMPTY_MESSAGE, exact=False)
        assert await empty_message.is_visible()


@pytest.mark.asyncio
async def test_stagehand_featured_carousel_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    await _open_home(page)

    section = page.get_by_role("heading", name=re.compile(FEATURED_SECTION_TITLE, re.IGNORECASE))
    if not await section.is_visible():
        pytest.skip("Featured events section is not visible in the current environment.")

    await section.scroll_into_view_if_needed()
    cards = page.locator(".featured-carousel-card")
    card_count = await cards.count()
    if card_count == 0:
        pytest.skip("No featured events available to open in the current environment.")

    opened_first = await _open_featured_event_by_index(page, 0)
    if not opened_first:
        pytest.skip("First featured event could not be opened.")

    await _assert_event_modal_ready(page)
    await _close_event_modal(page)

    if card_count < 2:
        pytest.skip("Only one featured event available; cannot open the next event.")

    next_button = page.get_by_role("button", name=FEATURED_NEXT_RE)
    if await next_button.is_visible():
        await page.act("Click the next featured event button")
        await page.wait_for_timeout(MODAL_TRANSITION_WAIT_MS)

    opened_next = await _open_featured_event_by_index(page, 1)
    if not opened_next:
        pytest.skip("Next featured event could not be opened.")

    await _assert_event_modal_ready(page)
    await _close_event_modal(page)


@pytest.mark.asyncio
async def test_stagehand_event_expansion_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    await _open_home(page)

    opened = await _open_any_event_modal(page)
    if not opened:
        pytest.skip("No event cards available to open in the current environment.")

    await _assert_event_modal_ready(page)
    share_opened = await _open_share_modal(page)
    if share_opened:
        await _close_active_modal(page)

    await _close_event_modal(page)


@pytest.mark.asyncio
async def test_stagehand_like_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    await _open_home(page)

    opened = await _open_any_event_modal(page)
    if not opened:
        pytest.skip("No event cards available to open in the current environment.")

    like_button = page.get_by_role("button", name=LIKE_BUTTON_RE)
    if await like_button.is_disabled():
        assert await like_button.is_disabled()
        await _close_event_modal(page)
        return

    initial_state = await like_button.get_attribute("aria-pressed")
    await page.act("Click the like button")
    await page.wait_for_timeout(LIKE_TOGGLE_WAIT_MS)
    updated_state = await like_button.get_attribute("aria-pressed")
    assert initial_state != updated_state

    await _close_event_modal(page)


@pytest.mark.asyncio
async def test_stagehand_publish_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    await _open_home(page)

    await _open_publish_modal(page)

    if await _login_modal_visible(page):
        login_heading = page.get_by_role("heading", name=re.compile(LOGIN_MODAL_TITLE, re.IGNORECASE))
        assert await login_heading.is_visible()
        await _close_active_modal(page)
        return

    if await _upload_modal_visible(page):
        upload_heading = page.get_by_role("heading", name=re.compile(UPLOAD_MODAL_TITLE, re.IGNORECASE))
        assert await upload_heading.is_visible()
        await _close_upload_modal(page)
        return

    pytest.fail("Publish flow did not show login or upload modal.")


@pytest.mark.asyncio
async def test_stagehand_upload_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    await _open_home(page)

    await _open_publish_modal(page)

    if await _login_modal_visible(page):
        pytest.skip("Upload flow requires an authenticated user.")

    if not await _upload_modal_visible(page):
        pytest.fail("Upload modal did not appear after clicking Publish.")

    auth_fallback = page.get_by_text(UPLOAD_AUTH_FALLBACK_TEXT, exact=False)
    if await auth_fallback.is_visible():
        pytest.skip("Upload flow requires an authenticated user.")

    await page.act(f"Click the '{UPLOAD_NEW_LABEL}' button")

    upload_file = _get_upload_file()
    if upload_file is None:
        pytest.skip("Upload flow requires STAGEHAND_UPLOAD_FILE or rave-ui.png in repo.")

    file_input = page.locator("input#poster-upload")
    await file_input.wait_for(state="attached", timeout=UPLOAD_INPUT_WAIT_MS)
    await file_input.set_input_files(str(upload_file))

    crop_heading = page.get_by_role("heading", name=re.compile("Crop Image", re.IGNORECASE))
    await crop_heading.wait_for(state="visible", timeout=UPLOAD_STEP_WAIT_MS)

    await _close_upload_modal(page)


@pytest.mark.asyncio
async def test_stagehand_privacy_settings_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    await _open_home(page)

    await _scroll_to_footer(page)
    privacy_settings = page.get_by_role("button", name=re.compile("Privacy settings", re.IGNORECASE))
    if not await privacy_settings.is_visible():
        pytest.skip("Privacy settings control is not available on this page.")

    await page.act("Click the privacy settings button")
    consent_heading = page.get_by_role("heading", name=re.compile(CONSENT_MODAL_TITLE, re.IGNORECASE))
    await consent_heading.wait_for(state="visible", timeout=CONSENT_MODAL_WAIT_MS)

    await page.act(f"Click the '{CONSENT_REJECT_LABEL}' button")
    await consent_heading.wait_for(state="hidden", timeout=CONSENT_MODAL_WAIT_MS)


@pytest.mark.asyncio
async def test_stagehand_legal_pages_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    base_url = _get_base_url().rstrip("/")

    await page.goto(f"{base_url}/about")
    await page.wait_for_load_state("networkidle")
    about_heading = page.get_by_role("heading", name=re.compile(ABOUT_TITLE, re.IGNORECASE))
    assert await about_heading.is_visible()

    await page.goto(f"{base_url}/privacy")
    await page.wait_for_load_state("networkidle")
    privacy_heading = page.get_by_role("heading", name=re.compile(PRIVACY_TITLE, re.IGNORECASE))
    assert await privacy_heading.is_visible()

    await page.goto(f"{base_url}/terms")
    await page.wait_for_load_state("networkidle")
    terms_heading = page.get_by_role("heading", name=re.compile(TERMS_TITLE, re.IGNORECASE))
    assert await terms_heading.is_visible()


@pytest.mark.asyncio
async def test_stagehand_not_found_flow(stagehand_page: Any) -> None:
    page = stagehand_page
    base_url = _get_base_url().rstrip("/")

    await page.goto(f"{base_url}/definitely-not-a-route")
    await page.wait_for_load_state("networkidle")
    not_found_heading = page.get_by_role("heading", name=re.compile(NOT_FOUND_TITLE, re.IGNORECASE))
    assert await not_found_heading.is_visible()
