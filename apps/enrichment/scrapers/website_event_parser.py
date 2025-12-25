"""
Website Event Parser - Extract Structured Event Data from Scraped Websites

Purpose:
    Parse scraped website content to extract structured event information
    including dates, times, location, pricing, and description.

    Bridges the gap between unstructured context_document (text) and
    structured event fields (event_datetime, schedule, pricing, etc.).

Critical Features:
    - LLM-based extraction of structured event data from website content
    - Handles various date/time formats and multilingual content
    - Extracts pricing, location, and description
    - Returns structured JSON that maps to events table schema

Navigation:
    - parse_website_for_event_data(): Main entry point
    - _build_extraction_prompt(): Creates LLM prompt for data extraction
    - _validate_and_normalize(): Validates and normalizes extracted data

Design Decisions:
    - Uses LLM for flexible parsing (handles any website format)
    - Returns data matching events table schema (title, description, schedule, etc.)
    - Graceful degradation (returns minimal data if parsing fails)
    - Combines website content with poster text for better context

Dependencies:
    - apps.enrichment.core.openrouter: LLM client for parsing
    - dateutil.parser: Date parsing for validation

Example Usage:
    from apps.enrichment.scrapers.website_event_parser import parse_website_for_event_data

    event_data = await parse_website_for_event_data(
        context_document="Event on September 28, 2025 at 11:00-17:00...",
        poster_text="ILLUSTRATIEMARKT IN VOGELFREI",
        vision_context={"overall_theme": "Art market"},
        api_key=os.getenv('OPENROUTER_API_KEY'),
        model="google/gemini-2.5-flash-lite-preview-09-2025"
    )
    # Returns: {
    #     "title": "Illustratiemarkt",
    #     "description": "...",
    #     "event_datetime": "2025-09-28T11:00:00+00:00",
    #     "location": "Vogelfrei, 6 Nijverheidsweg, Utrecht",
    #     "pricing": {"free": true},
    #     ...
    # }

Performance Notes:
    - LLM call: 1-2 seconds (300 tokens)
    - Memory: ~2-5MB per parse
    - Cost: ~$0.0001 per event (using Gemini Flash Lite)
"""

import json
import logging
from datetime import datetime
from typing import Any, Optional

from apps.enrichment.pre_enrichment import normalize_event_date_to_next_occurrence
from apps.enrichment.utils.pricing_utils import normalize_pricing
from apps.shared.constants import (
    MIN_CONTEXT_DOCUMENT_LENGTH,
    MIN_DESCRIPTION_LENGTH,
    POSTER_TEXT_TRUNCATION_LIMIT,
)

logger = logging.getLogger(__name__)


async def parse_website_for_event_data(
    context_document: str,
    poster_text: str,
    vision_context: dict[str, Any],
    api_key: str,
    model: str,
    *,
    use_poster_text_fallback: bool = True,
    user_provided_urls: Optional[list[str]] = None,
) -> Optional[dict[str, Any]]:
    """
    Parse context document into structured event data.

    Extracts dates, times, location, pricing, and description from
    unstructured context document text using LLM. Falls back to poster text
    parsing if context document is insufficient.

    @param context_document: Context document (scraped and synthesized)
    @type context_document: str
    @param poster_text: Poster text for context (also used as fallback source)
    @type poster_text: str
    @param vision_context: Vision analysis context
    @type vision_context: Dict[str, Any]
    @param api_key: OpenRouter API key
    @type api_key: str
    @param model: Model identifier
    @type model: str
    @param use_poster_text_fallback: If True, parse poster_text when context_document is insufficient
    @type use_poster_text_fallback: bool
    @param user_provided_urls: Optional list of user-provided URLs to identify event page URL
    @type user_provided_urls: Optional[List[str]]
    @return: Structured event data matching events table schema (includes event_page_url if identified)
    @rtype: Optional[Dict[str, Any]]
    """
    # Fallback to poster text if context document is insufficient
    if use_poster_text_fallback and (
        not context_document or len(context_document) < MIN_CONTEXT_DOCUMENT_LENGTH
    ):
        if poster_text and len(poster_text.strip()) > MIN_DESCRIPTION_LENGTH:
            logger.info(
                f"🌐 Insufficient context document ({len(context_document) if context_document else 0} chars), falling back to poster text parsing..."
            )
            # Use poster text as primary source
            context_document = ""  # Empty to trigger poster_text-first mode
        else:
            logger.warning("Insufficient context document and poster text for parsing")
            return None
    elif not context_document or len(context_document) < MIN_CONTEXT_DOCUMENT_LENGTH:
        logger.warning("Insufficient context document for parsing")
        return None

    try:
        from apps.enrichment.core.openrouter import OpenRouterClient

        logger.info("🔍 Parsing website content for structured event data...")

        openrouter = OpenRouterClient(api_key=api_key, model=model)

        # Determine if we're using poster_text as primary source
        use_poster_text_as_primary = (
            (not context_document or len(context_document) < MIN_CONTEXT_DOCUMENT_LENGTH)
            and poster_text
            and len(poster_text.strip()) > MIN_DESCRIPTION_LENGTH
        )

        if use_poster_text_as_primary:
            logger.info("📅 Using poster text as primary source for date parsing")
            logger.info(f"   Poster text: {poster_text[:200]}")

        prompt = _build_extraction_prompt(
            context_document=context_document,
            poster_text=poster_text,
            vision_context=vision_context,
            poster_text_first=use_poster_text_as_primary,
            user_provided_urls=user_provided_urls,
        )

        response = openrouter.generate_text(
            prompt,
            max_tokens=500,  # Increased to prevent truncation
            temperature=0.1,  # Lower temp for more deterministic JSON
        )

        # Parse JSON response
        try:
            # Extract JSON from response (handle various formats)
            json_str = response.strip()

            # Remove markdown code blocks if present
            if "```json" in json_str:
                json_str = json_str.split("```json")[1].split("```")[0].strip()
            elif "```" in json_str:
                json_str = json_str.split("```")[1].split("```")[0].strip()

            # Find JSON object boundaries (handle trailing text)
            # Look for the outermost { }
            start_idx = json_str.find("{")
            if start_idx == -1:
                logger.error("No JSON object found in response")
                logger.error(f"Response was: {response[:300]}")
                return None

            # Find matching closing brace
            brace_count = 0
            end_idx = -1
            for i, char in enumerate(json_str[start_idx:], start=start_idx):
                if char == "{":
                    brace_count += 1
                elif char == "}":
                    brace_count -= 1
                    if brace_count == 0:
                        end_idx = i + 1
                        break

            if end_idx == -1:
                logger.error("No closing brace found for JSON object")
                logger.error(f"Response was: {response[:300]}")
                return None

            json_str = json_str[start_idx:end_idx]

            event_data = json.loads(json_str)

            # Log parsed data for debugging
            logger.info("📅 Parsed event data:")
            logger.info(f"   event_datetime: {event_data.get('event_datetime')}")
            logger.info(f"   schedule: {event_data.get('schedule')}")
            logger.info(f"   location: {event_data.get('location')}")

            # Validate and normalize
            event_data = _validate_and_normalize(event_data)

            # Extract event_page_url if provided in response
            event_page_url = event_data.get("event_page_url")
            if event_page_url:
                # Clean URL - remove trailing punctuation that might have been included
                event_page_url = event_page_url.rstrip(".,;:)'\"")
                logger.info(f"   ✅ Identified event page URL: {event_page_url}")

            logger.info(
                f"✅ Parsed event data: {event_data.get('title', 'Untitled')}, {event_data.get('event_datetime', 'no datetime')}"
            )
            logger.info(
                f"   After normalization: event_datetime={event_data.get('event_datetime')}, schedule={event_data.get('schedule')}"
            )

            return event_data

        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.error(f"Full response (first 500 chars): {response[:500]}")
            logger.error(
                f"Extracted JSON string: {json_str[:500] if 'json_str' in locals() else 'N/A'}"
            )
            # Return None to let enrichment continue without website data
            return None

    except Exception as e:
        logger.error(f"Website event parsing failed: {e}", exc_info=True)
        return None


def _build_extraction_prompt(
    context_document: str,
    poster_text: str,
    vision_context: dict[str, Any],
    *,
    poster_text_first: bool = False,
    user_provided_urls: Optional[list[str]] = None,
) -> str:
    """
    Build LLM prompt for extracting structured event data.

    @param context_document: Context document text
    @type context_document: str
    @param poster_text: Poster text for context (or primary source if poster_text_first=True)
    @type poster_text: str
    @param vision_context: Vision analysis context
    @type vision_context: Dict[str, Any]
    @param poster_text_first: If True, poster_text is the primary source (context_document is empty/insufficient)
    @type poster_text_first: bool
    @param user_provided_urls: Optional list of user-provided URLs to identify event page URL
    @type user_provided_urls: Optional[List[str]]
    @return: Extraction prompt
    @rtype: str
    """
    if poster_text_first:
        return f"""Extract structured event information from the following POSTER TEXT.

CRITICAL: The poster text is the PRIMARY source of information. Extract dates, times, location, pricing, and other event details directly from the poster text below.

POSTER TEXT:
{
            poster_text[:POSTER_TEXT_TRUNCATION_LIMIT]
            if len(poster_text) > POSTER_TEXT_TRUNCATION_LIMIT
            else poster_text
        }

POSTER THEME: {vision_context.get("overall_theme", "Unknown")}

{
            f'''USER-PROVIDED URLs:
{chr(10).join([f"{i + 1}. {url}" for i, url in enumerate(user_provided_urls)])}

ADDITIONAL TASK:
Identify which URL (if any) is the event-specific page URL for THIS event.
An event-specific page is the page that contains details about THIS specific event (e.g., /agenda/12345/event-name, /events/2025/new-year-party).
NOT event-specific: homepage (/), social media pages, general info pages.
Return "event_page_url": "URL" or "event_page_url": null in the JSON output.

'''
            if user_provided_urls and len(user_provided_urls) > 0
            else ""
        }DATE/TIME PARSING RULES:
- Support multiple languages: Detect and parse dates in the language used on the poster/website
- If only date is available (no time), use 00:00:00 for event_datetime
- Use appropriate timezone based on location context (e.g., +01:00 for CET, +02:00 for CEST, +00:00 for UTC, etc.)
- **CRITICAL YEAR DETECTION**: If year is not specified:
  1. Current date is {datetime.now().strftime("%Y-%m-%d")} (today is {
            datetime.now().strftime("%A, %B %d, %Y")
        })
  2. If poster includes a day name (e.g., "ZATERDAG 13 DECEMBER", "Saturday 13 December"), you MUST validate the day of week matches:
     - Check if the date in the CURRENT year matches the stated day of week
     - If it matches → use current year
     - If it doesn't match → try NEXT year (current year + 1)
     - Example: "ZATERDAG 13 DECEMBER" - if December 13 in current year is Saturday, use current year; if it's Friday, use next year
  3. If no day name is provided:
     - Start with current year
     - **CRITICAL**: Events are ALWAYS in the future. If the resolved date (month + day in current year) is in the past, use NEXT year (current year + 1)
     - Example: If today is October 2025 and poster says "14 March", resolve to March 14, 2026 (not March 14, 2025 which is in the past)
- Users only upload future events - never resolve dates to the past

YOUR TASK:
Extract and structure the event information into JSON format.

REQUIRED FIELDS:
- title: Event title (string) - MUST be attractive and descriptive (see TITLE RULES below)
- description: Event description (string, 1-2 paragraphs)
- event_datetime: Primary event start datetime in ISO 8601 format with timezone (string, e.g., "2025-11-26T00:00:00+01:00")
- event_end_datetime: Event end datetime if available (string, ISO 8601 format)
- location: Full venue address (string)
- pricing: Pricing information as structured object:
  * {{"free": true}} for free events
  * {{"amount": 25, "currency": "EUR"}} for single price
  * {{"min": 10, "max": 20, "currency": "EUR"}} for price range
  * {{"min": 5, "max": 28.85, "currency": "EUR", "details": "U-pas tickets: €5 at box office"}} for range with details
- schedule: Array of human-readable DATE strings ONLY (e.g., ["Wednesday, November 26, 2025"])
- time_info: Array of time schedule strings (e.g., ["Doors open: 19:30", "Support act: 20:30", "Main act: 21:30"])
- event_page_url: Event-specific page URL (string or null) - Only include if user-provided URLs were given and one matches this event

CRITICAL TITLE GENERATION RULES:
- The "title" field MUST be an attractive, descriptive event name that people would want to click on
- Format: "Artist/Performer at Venue" or "Event Name" (e.g., "HENGE at Tivoli Vredenburg", "Joan as Police Woman", "Illustratiemarkt")
- NEVER use generic descriptions like "Music performance with a theatrical, costumed group" or "Concert featuring..."
- ALWAYS prioritize the actual performer/artist name if visible on the poster or website
- If multiple performers, use the main headliner or combine them: "Artist A & Artist B at Venue"
- If no clear performer name, use the event name from the poster/website (e.g., "Illustratiemarkt", "Jazz Night")
- The title should be SHORT (max 60 characters) and immediately recognizable
- Generic descriptions belong in the "description" field, NOT the title

CRITICAL JSON RULES:
1. Use ISO 8601 format for event_datetime (YYYY-MM-DDTHH:MM:SS+TZ)
2. Always include timezone (use +01:00 for CET, +02:00 for CEST)
3. Extract exact times if available, otherwise use 00:00:00 for date-only events
4. If event is free/gratis, use {{"free": true}} for pricing
5. If pricing is a range, use {{"min": 10, "max": 20, "currency": "EUR"}}
6. Schedule array is for DISPLAY only, structured datetime goes in event_datetime
7. **ESCAPE ALL QUOTES AND NEWLINES IN STRINGS** - Use \\n for newlines, \\" for quotes
8. Keep descriptions SHORT (max 200 chars) to avoid JSON truncation
9. Return ONLY valid, parseable JSON with NO markdown formatting

EXAMPLE OUTPUT (NO MARKDOWN BLOCKS):
{{
  "title": "Joan as Police Woman",
  "description": "Concert featuring Joan as Police Woman performing rock and alternative music.",
  "event_datetime": "2025-11-26T20:00:00+01:00",
  "location": "Tivoli Vredenburg",
  "pricing": {{"amount": 25, "currency": "EUR"}},
  "schedule": ["Wednesday, November 26, 2025"],
  "time_info": ["Doors open: 19:30", "Show starts: 20:00"],
  "event_page_url": "https://venue.nl/agenda/12345/joan-as-police-woman"
}}

CRITICAL: Return ONLY the raw JSON object. NO markdown code blocks, NO explanations, NO extra text."""

    return f"""Extract structured event information from the following website content.

POSTER TEXT:
{
        poster_text[:POSTER_TEXT_TRUNCATION_LIMIT]
        if len(poster_text) > POSTER_TEXT_TRUNCATION_LIMIT
        else poster_text
    }

POSTER THEME: {vision_context.get("overall_theme", "Unknown")}

CONTEXT DOCUMENT:
{context_document}

{
        f'''USER-PROVIDED URLs:
{chr(10).join([f"{i + 1}. {url}" for i, url in enumerate(user_provided_urls)])}

ADDITIONAL TASK:
Identify which URL (if any) is the event-specific page URL for THIS event.
An event-specific page is the page that contains details about THIS specific event (e.g., /agenda/12345/event-name, /events/2025/new-year-party).
NOT event-specific: homepage (/), social media pages, general info pages.
Return "event_page_url": "URL" or "event_page_url": null in the JSON output.

'''
        if user_provided_urls and len(user_provided_urls) > 0
        else ""
    }YOUR TASK:
Extract and structure the event information into JSON format.

REQUIRED FIELDS:
- title: Event title (string) - MUST be attractive and descriptive (see TITLE RULES below)
- description: Event description (string, 1-3 paragraphs)
- event_datetime: Primary event start datetime in ISO 8601 format with timezone (string, e.g., "2025-09-28T11:00:00+00:00")
- event_end_datetime: Event end datetime if available (string, ISO 8601 format)
- location: Full venue address (string)
- pricing: Pricing information as structured object:
  * {{"free": true}} for free events
  * {{"amount": 25, "currency": "EUR"}} for single price
  * {{"min": 10, "max": 20, "currency": "EUR"}} for price range
  * {{"min": 5, "max": 28.85, "currency": "EUR", "details": "U-pas tickets: €5 at box office"}} for range with details
- schedule: Array of human-readable DATE strings ONLY (e.g., ["Sunday, September 28, 2025"])
- time_info: Array of time schedule strings (e.g., ["Doors open: 11:00", "Event ends: 17:00"])
- event_page_url: Event-specific page URL (string or null) - Only include if user-provided URLs were given and one matches this event

CRITICAL TITLE GENERATION RULES:
- The "title" field MUST be an attractive, descriptive event name that people would want to click on
- Format: "Artist/Performer at Venue" or "Event Name" (e.g., "HENGE at Tivoli Vredenburg", "Joan as Police Woman", "Illustratiemarkt")
- NEVER use generic descriptions like "Music performance with a theatrical, costumed group" or "Concert featuring..."
- ALWAYS prioritize the actual performer/artist name if visible on the poster or website
- If multiple performers, use the main headliner or combine them: "Artist A & Artist B at Venue"
- If no clear performer name, use the event name from the poster/website (e.g., "Illustratiemarkt", "Jazz Night")
- The title should be SHORT (max 60 characters) and immediately recognizable
- Generic descriptions belong in the "description" field, NOT the title

DATE/TIME PARSING RULES (for multilingual content):
- Support multiple languages: Detect and parse dates in the language used on the poster/website
- Common day names: Monday/MAANDAG, Tuesday/DINSDAG, Wednesday/WOENSDAG, Thursday/DONDERDAG, Friday/VRIDAG, Saturday/ZATERDAG, Sunday/ZONDAG
- Common month names: January/JANUARI, February/FEBRUARI, March/MAART, April/APRIL, May/MEI, June/JUNI, July/JULI, August/AUGUSTUS, September/SEPTEMBER, October/OKTOBER, November/NOVEMBER, December/DECEMBER
- If only date is available (no time), use 00:00:00 for event_datetime
- Use appropriate timezone based on location context (e.g., +01:00 for CET, +02:00 for CEST, +00:00 for UTC, -05:00 for EST, etc.)
- **CRITICAL YEAR DETECTION**: If year is not specified:
  1. Current date is {datetime.now().strftime("%Y-%m-%d")} (today is {
        datetime.now().strftime("%A, %B %d, %Y")
    })
  2. If poster includes a day name (e.g., "ZATERDAG 13 DECEMBER", "Saturday 13 December"), you MUST validate the day of week matches:
     - Check if the date in the CURRENT year matches the stated day of week
     - If it matches → use current year
     - If it doesn't match → try NEXT year (current year + 1)
     - Example: "ZATERDAG 13 DECEMBER" - if December 13 in current year is Saturday, use current year; if it's Friday, use next year
  3. If no day name is provided:
     - Start with current year
     - **CRITICAL**: Events are ALWAYS in the future. If the resolved date (month + day in current year) is in the past, use NEXT year (current year + 1)
     - Example: If today is October 2025 and poster says "14 March", resolve to March 14, 2026 (not March 14, 2025 which is in the past)
- Users only upload future events - never resolve dates to the past

CRITICAL JSON RULES:
1. Use ISO 8601 format for event_datetime (YYYY-MM-DDTHH:MM:SS+TZ)
2. Always include timezone (use +00:00 for UTC, +01:00 for CET, +02:00 for CEST)
3. Extract exact times if available, otherwise use 00:00:00 for date-only events
4. If event is free/gratis, use {{"free": true}} for pricing
5. If pricing is a range, use {{"min": 10, "max": 20, "currency": "EUR"}}
6. Extract numeric values from price text (e.g., "€28.85" → amount: 28.85, currency: "EUR")
7. Put verbose pricing details (like "U-pas tickets: €5 at box office") in pricing.details field
8. Schedule array contains DATE strings ONLY (no time info - use time_info for that)
9. Structured datetime goes in event_datetime field
10. **ESCAPE ALL QUOTES AND NEWLINES IN STRINGS** - Use \\n for newlines, \\" for quotes
11. Keep descriptions SHORT (max 200 chars) to avoid JSON truncation
12. Return ONLY valid, parseable JSON with NO markdown formatting

EXAMPLE OUTPUT (NO MARKDOWN BLOCKS):
{{
  "title": "Illustratiemarkt",
  "description": "An illustration market featuring work from Dutch and Belgian illustrators. Multiple artists showcase prints, originals, and screen prints.",
  "event_datetime": "2025-09-28T11:00:00+02:00",
  "event_end_datetime": "2025-09-28T17:00:00+02:00",
  "location": "Vogelfrei, 6 Nijverheidsweg, Utrecht, 3534 AM, Netherlands",
  "pricing": {{"free": true}},
  "schedule": ["Sunday, September 28, 2025"],
  "time_info": ["Event starts: 11:00", "Event ends: 17:00"],
  "event_page_url": "https://venue.nl/agenda/12345/illustratiemarkt"
}}

CRITICAL: Return ONLY the raw JSON object. NO markdown code blocks, NO explanations, NO extra text."""


def _validate_and_normalize(event_data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate and normalize extracted event data.

    Ensures data matches events table schema and handles edge cases.

    @param event_data: Raw event data from LLM
    @type event_data: Dict[str, Any]
    @return: Validated and normalized event data
    @rtype: Dict[str, Any]
    """
    # Ensure required fields exist
    normalized = {
        "title": event_data.get("title", "Untitled Event"),
        "description": event_data.get("description", ""),
        "location": event_data.get("location", ""),
        "schedule": event_data.get("schedule", []),
        "time_info": event_data.get("time_info", []),
        "pricing": normalize_pricing(event_data.get("pricing", {})),
        "performers": event_data.get("performers", []),
    }

    # Parse and validate event_datetime
    event_datetime_str = event_data.get("event_datetime")
    if event_datetime_str:
        try:
            from dateutil import parser as dateutil_parser

            # Parse datetime string
            dt = dateutil_parser.isoparse(event_datetime_str)

            # Normalize to next occurrence - find the next time this month+day occurs
            dt = normalize_event_date_to_next_occurrence(dt)

            normalized["event_datetime"] = dt.isoformat()

            # Also store in event_datetimes array
            normalized["event_datetimes"] = [dt.isoformat()]

            # Add end datetime if available
            event_end_datetime_str = event_data.get("event_end_datetime")
            if event_end_datetime_str:
                try:
                    end_dt = dateutil_parser.isoparse(event_end_datetime_str)
                    # Normalize to next occurrence
                    end_dt = normalize_event_date_to_next_occurrence(end_dt)
                    normalized["event_datetimes"].append(end_dt.isoformat())
                except (ValueError, TypeError):
                    pass

        except (ValueError, TypeError) as e:
            logger.warning(f"Failed to parse event_datetime '{event_datetime_str}': {e}")
            normalized["event_datetime"] = None
            normalized["event_datetimes"] = []
    else:
        normalized["event_datetime"] = None
        normalized["event_datetimes"] = []

    # Ensure schedule is an array
    if isinstance(normalized["schedule"], str):
        normalized["schedule"] = [normalized["schedule"]]
    elif not isinstance(normalized["schedule"], list):
        normalized["schedule"] = []

    # Ensure time_info is an array
    if isinstance(normalized["time_info"], str):
        normalized["time_info"] = [normalized["time_info"]]
    elif not isinstance(normalized["time_info"], list):
        normalized["time_info"] = []

    # Ensure pricing is a dict and parse if needed
    pricing_raw = normalized["pricing"]
    if isinstance(pricing_raw, str):
        # Try to parse string pricing (e.g., "€28.85" or "Free")
        import re

        pricing_raw = pricing_raw.strip()
        if pricing_raw.lower() in ["free", "gratis", "gratuit"]:
            normalized["pricing"] = {"free": True}
        else:
            # Try to extract numeric value
            match = re.search(r"([€$£]?)\s*(\d+\.?\d*)", pricing_raw)
            if match:
                currency_symbol = match.group(1) or "€"
                amount = float(match.group(2))
                currency_map = {"€": "EUR", "$": "USD", "£": "GBP"}
                normalized["pricing"] = {
                    "amount": amount,
                    "currency": currency_map.get(currency_symbol, "EUR"),
                    "details": pricing_raw,
                }
            else:
                normalized["pricing"] = {"details": pricing_raw}
    elif isinstance(pricing_raw, list):
        # If LLM returns array of strings, try to parse first one
        if pricing_raw and isinstance(pricing_raw[0], str):
            import re

            prices = []
            for price_str in pricing_raw:
                match = re.search(r"([€$£]?)\s*(\d+\.?\d*)", price_str)
                if match:
                    amount = float(match.group(2))
                    prices.append(amount)

            if prices:
                currency_map = {"€": "EUR", "$": "USD", "£": "GBP"}
                currency_symbol = re.search(r"([€$£])", pricing_raw[0])
                currency = currency_map.get(
                    currency_symbol.group(1) if currency_symbol else "€", "EUR"
                )
                if len(prices) == 1:
                    normalized["pricing"] = {
                        "amount": prices[0],
                        "currency": currency,
                        "details": " | ".join(pricing_raw),
                    }
                else:
                    normalized["pricing"] = {
                        "min": min(prices),
                        "max": max(prices),
                        "currency": currency,
                        "details": " | ".join(pricing_raw),
                    }
            else:
                normalized["pricing"] = {"details": " | ".join(pricing_raw)}
        else:
            normalized["pricing"] = {}
    elif not isinstance(pricing_raw, dict):
        normalized["pricing"] = {}

    return normalized


def extract_event_page_url(scraped_content: str, base_domain: str) -> Optional[str]:
    """
    Extract event-specific page URL from scraped content.

    Looks for URLs containing event-like patterns:
    - /agenda/, /events/, /calendar/, /event/, /show/
    - Avoids homepage URLs

    @param scraped_content: Scraped website content
    @type scraped_content: str
    @param base_domain: Base domain to validate against
    @type base_domain: str
    @return: Event page URL or None
    @rtype: Optional[str]
    """
    import re
    from urllib.parse import urlparse

    # Event URL patterns
    event_patterns = [
        r'https?://[^\s<>"]+/agenda/[^\s<>"]+',
        r'https?://[^\s<>"]+/events/[^\s<>"]+',
        r'https?://[^\s<>"]+/event/[^\s<>"]+',
        r'https?://[^\s<>"]+/calendar/[^\s<>"]+',
        r'https?://[^\s<>"]+/show/[^\s<>"]+',
        r'https?://[^\s<>"]+/evenement/[^\s<>"]+',
    ]

    for pattern in event_patterns:
        matches = re.findall(pattern, scraped_content, re.IGNORECASE)
        for url in matches:
            # Validate it's from same domain
            parsed = urlparse(url)
            if base_domain.lower() in parsed.netloc.lower():
                return url.rstrip(".,;")  # Clean trailing punctuation

    return None
