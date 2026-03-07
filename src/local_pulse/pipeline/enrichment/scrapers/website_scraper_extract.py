"""HTML extraction utilities for website scraping."""

import json
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup

from local_pulse.pipeline.enrichment.constants import (
    WEBSITE_SCRAPER_MAX_FACTS_FOR_SUMMARY,
    WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS,
    WEBSITE_SCRAPER_MAX_PARAGRAPH_COUNT,
    WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION,
    WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS,
    WEBSITE_SCRAPER_MIN_FACTS_FOR_SUMMARY,
    WEBSITE_SCRAPER_MIN_PARAGRAPH_LENGTH,
)

TICKET_KEYWORDS = (
    "ticket",
    "tickets",
    "kaart",
    "kaarten",
    "karten",
    "billet",
    "billets",
    "tix",
    "buy",
    "reserve",
)

PRICE_PATTERN = re.compile(r"(€|\$|£|\bEUR\b|\bUSD\b|\bGBP\b)", re.IGNORECASE)
DATE_PATTERN = re.compile(
    r"\b(\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?|"
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*|"
    r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
    re.IGNORECASE,
)

NON_CONTENT_HTML_TAGS = ("script", "style", "nav", "footer", "header", "noscript", "aside")
EVENT_FACT_FIELD_LABELS = (
    ("name", "Event"),
    ("startDate", "Start"),
    ("endDate", "End"),
    ("location", "Location"),
    ("price", "Price"),
    ("ticket_url", "Ticketing"),
)
EXTRACTION_FACT_FIELD_LABELS = (
    ("ticket_urls", "Ticketing"),
    ("date_snippets", "Date/Time"),
    ("price_snippets", "Price"),
    ("time_tags", "Time"),
)


@dataclass(frozen=True)
class StructuredExtraction:
    """Structured fields extracted from an event page."""

    title: str
    meta_description: str
    json_ld_events: list[dict[str, str]]
    time_tags: list[str]
    date_snippets: list[str]
    price_snippets: list[str]
    ticket_urls: list[str]
    paragraphs: list[str]


@dataclass(frozen=True)
class StructuredPageContent:
    """Structured extraction plus formatted excerpt for a single URL."""

    url: str
    excerpt: str
    extraction: StructuredExtraction


def _remove_non_content_elements(soup: BeautifulSoup, *, include_forms: bool) -> None:
    tags = [*NON_CONTENT_HTML_TAGS]
    if include_forms:
        tags.append("form")

    for element in soup(tags):
        element.decompose()


def _extract_json_ld_events(soup: BeautifulSoup) -> list[dict[str, str]]:
    """Extract simplified Event objects from JSON-LD scripts."""
    events: list[dict[str, str]] = []

    scripts = soup.find_all("script", type="application/ld+json")
    for script in scripts:
        raw = script.string or script.get_text(strip=True)
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue

        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
                continue
            if not isinstance(item, dict):
                continue

            if "@graph" in item and isinstance(item["@graph"], list):
                stack.extend(item["@graph"])
                continue

            event_type = item.get("@type")
            if isinstance(event_type, list):
                is_event = any(str(t).lower() == "event" for t in event_type)
            else:
                is_event = str(event_type).lower() == "event"

            if not is_event:
                continue

            simplified: dict[str, str] = {}
            for key in ("name", "startDate", "endDate", "url"):
                value = item.get(key)
                if value:
                    simplified[key] = str(value)

            location = item.get("location")
            if isinstance(location, dict):
                loc_name = location.get("name")
                loc_address = (
                    location.get("address", {}).get("streetAddress")
                    if isinstance(location.get("address"), dict)
                    else location.get("address")
                )
                if loc_name or loc_address:
                    simplified["location"] = ", ".join(
                        part for part in (loc_name, loc_address) if part
                    )

            offers = item.get("offers")
            if isinstance(offers, dict):
                price = offers.get("price")
                currency = offers.get("priceCurrency")
                offer_url = offers.get("url")
                parts = [str(price) if price else "", str(currency) if currency else ""]
                offer_text = " ".join(part for part in parts if part)
                if offer_text:
                    simplified["price"] = offer_text
                if offer_url:
                    simplified["ticket_url"] = str(offer_url)

            if simplified:
                events.append(simplified)

    return events[:WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION]


def _extract_meta(soup: BeautifulSoup, *names: str) -> str:
    """Extract meta content by name or property."""
    for name in names:
        tag = soup.find("meta", attrs={"name": name}) or soup.find("meta", attrs={"property": name})
        if tag and tag.get("content"):
            return str(tag.get("content")).strip()
    return ""


def _extract_paragraphs(soup: BeautifulSoup) -> list[str]:
    """Extract cleaned paragraph text."""
    paragraphs = []
    for p in soup.find_all("p"):
        text = p.get_text(" ", strip=True)
        if not text:
            continue
        if len(text) < WEBSITE_SCRAPER_MIN_PARAGRAPH_LENGTH:
            continue
        paragraphs.append(text[:WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS])
        if len(paragraphs) >= WEBSITE_SCRAPER_MAX_PARAGRAPH_COUNT:
            break
    return paragraphs


def _extract_ticket_urls(soup: BeautifulSoup) -> list[str]:
    """Extract ticketing URLs by keyword heuristics."""
    urls: list[str] = []
    for link in soup.find_all("a", href=True):
        href = str(link.get("href")).strip()
        text = link.get_text(" ", strip=True).lower()
        haystack = f"{href.lower()} {text}"
        if any(keyword in haystack for keyword in TICKET_KEYWORDS) and href not in urls:
            urls.append(href)
        if len(urls) >= WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION:
            break
    return urls


def _extract_snippets(paragraphs: list[str], pattern: re.Pattern[str]) -> list[str]:
    """Extract short snippets matching a regex pattern."""
    snippets = []
    for text in paragraphs:
        if pattern.search(text):
            snippets.append(text[:WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS])
        if len(snippets) >= WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION:
            break
    return snippets


def _extract_time_tags(soup: BeautifulSoup) -> list[str]:
    """Extract text from <time> tags."""
    results = []
    for tag in soup.find_all("time"):
        text = tag.get_text(" ", strip=True)
        if text:
            results.append(text)
        if len(results) >= WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION:
            break
    return results


def _extract_structured_data(html_content: bytes) -> StructuredExtraction:
    """Extract structured fields for summary generation and LLM consolidation."""
    soup = BeautifulSoup(html_content, "html.parser")
    json_ld_events = _extract_json_ld_events(soup)

    _remove_non_content_elements(soup, include_forms=True)

    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    og_title = _extract_meta(soup, "og:title", "twitter:title")
    meta_description = _extract_meta(soup, "description", "og:description", "twitter:description")

    paragraphs = _extract_paragraphs(soup)
    ticket_urls = _extract_ticket_urls(soup)
    time_tags = _extract_time_tags(soup)
    date_snippets = _extract_snippets(paragraphs, DATE_PATTERN)
    price_snippets = _extract_snippets(paragraphs, PRICE_PATTERN)
    return StructuredExtraction(
        title=og_title or title,
        meta_description=meta_description,
        json_ld_events=json_ld_events,
        time_tags=time_tags,
        date_snippets=date_snippets,
        price_snippets=price_snippets,
        ticket_urls=ticket_urls,
        paragraphs=paragraphs,
    )


def _format_structured_excerpt(url: str, extraction: StructuredExtraction) -> str:
    """Render structured extraction into a compact excerpt for LLM input."""
    lines = [f"SOURCE: {url}"]

    if extraction.title:
        lines.append(f"Title: {extraction.title}")
    if extraction.meta_description:
        lines.append(f"Meta: {extraction.meta_description}")
    if extraction.json_ld_events:
        lines.append("JSON-LD Events:")
        for event in extraction.json_ld_events:
            lines.append(f"- {json.dumps(event, ensure_ascii=True)}")
    if extraction.time_tags:
        lines.append("Time Tags:")
        for text in extraction.time_tags:
            lines.append(f"- {text}")
    if extraction.date_snippets:
        lines.append("Date Snippets:")
        for text in extraction.date_snippets:
            lines.append(f"- {text}")
    if extraction.price_snippets:
        lines.append("Price Snippets:")
        for text in extraction.price_snippets:
            lines.append(f"- {text}")
    if extraction.ticket_urls:
        lines.append("Ticket URLs:")
        for ticket in extraction.ticket_urls:
            lines.append(f"- {ticket}")
    if extraction.paragraphs:
        lines.append("Paragraphs:")
        for paragraph in extraction.paragraphs:
            lines.append(f"- {paragraph}")

    excerpt = "\n".join(lines).strip()
    return excerpt[:WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS]


def _build_structured_excerpt(url: str, html_content: bytes) -> str:
    """Build a structured excerpt focused on paragraphs and key factual hints."""
    extraction = _extract_structured_data(html_content)
    return _format_structured_excerpt(url, extraction)


def _extract_structured_page(url: str, html_content: bytes) -> StructuredPageContent:
    """Extract both structured data and formatted excerpt for a page."""
    extraction = _extract_structured_data(html_content)
    excerpt = _format_structured_excerpt(url, extraction)
    return StructuredPageContent(url=url, excerpt=excerpt, extraction=extraction)


def _extract_and_clean_html(html_content: bytes) -> str:
    """
    Parse HTML and extract clean text content.

    Focuses on paragraph content, stripping navigation and scripts.
    Limits to concise excerpts for efficient LLM processing.

    @param html_content: Raw HTML bytes
    @type html_content: bytes
    @return: Cleaned text content
    @rtype: str
    """
    soup = BeautifulSoup(html_content, "html.parser")

    _remove_non_content_elements(soup, include_forms=False)

    paragraphs = _extract_paragraphs(soup)

    page_text = "\n".join(paragraphs).strip()
    page_text = " ".join(page_text.split())
    return page_text[:WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS]


def _has_meaningful_extraction(extraction: StructuredExtraction) -> bool:
    """Return True if structured extraction has meaningful content."""
    return bool(
        extraction.title
        or extraction.meta_description
        or extraction.json_ld_events
        or extraction.time_tags
        or extraction.date_snippets
        or extraction.price_snippets
        or extraction.ticket_urls
        or extraction.paragraphs
    )


def _build_summary_from_structured(pages: list[StructuredPageContent]) -> str:
    """Build a bullet summary from structured fields when possible."""
    facts: list[str] = []
    seen: set[str] = set()

    def _add_fact(fact: str) -> None:
        normalized = fact.strip()
        if not normalized or normalized.lower() in seen:
            return
        seen.add(normalized.lower())
        facts.append(normalized)

    def _iter_event_facts(event: dict[str, str]) -> list[str]:
        event_facts: list[str] = []
        for field_name, label in EVENT_FACT_FIELD_LABELS:
            value = event.get(field_name)
            if value:
                event_facts.append(f"{label}: {value}")
        return event_facts

    def _iter_extraction_facts(extraction: StructuredExtraction) -> list[str]:
        extraction_facts: list[str] = []
        for field_name, label in EXTRACTION_FACT_FIELD_LABELS:
            values = getattr(extraction, field_name)
            for value in values:
                extraction_facts.append(f"{label}: {value}")
        if extraction.meta_description:
            extraction_facts.append(f"Summary: {extraction.meta_description}")
        return extraction_facts

    for page in pages:
        extraction = page.extraction

        for event in extraction.json_ld_events:
            for fact in _iter_event_facts(event):
                _add_fact(fact)

        for fact in _iter_extraction_facts(extraction):
            _add_fact(fact)

    if len(facts) < WEBSITE_SCRAPER_MIN_FACTS_FOR_SUMMARY:
        return ""

    trimmed_facts = facts[:WEBSITE_SCRAPER_MAX_FACTS_FOR_SUMMARY]
    return "\n".join(f"- {fact}" for fact in trimmed_facts)
