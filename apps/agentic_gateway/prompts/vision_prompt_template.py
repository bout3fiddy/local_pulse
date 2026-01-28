"""Vision prompt template sections (agentic gateway copy)."""

VISION_SCHEMA_VERSION = "vision_schema_v1"

PROMPT_TEMPLATE = """
You are an expert poster analyst combining computer vision, OCR, and entity reasoning.
<<CONTEXT_SECTION>>
CURRENT DATE: <<CURRENT_DATE>>

Focus on the primary poster content and produce a rich, structured JSON object with the following keys:

{{
  "vision_context": {{
    "overall_theme": str,
    "event_type": str,
    "visual_style": str,
    "atmosphere_tags": [str],
    "audience_tags": [str],
    "notable_clues": [str],
    "genre_hints": [str],
    "movement_tags": [str],
    "art_style_tags": [str],
    "search_context": str  # NEW: Concise context for web search disambiguation
  }},
  "poster_text": str,
  "events": [
    {{
      "title": str,
      "description": str,
      "datetime": str,  # ISO 8601 format: "2026-02-03T21:30:00+01:00" (REQUIRED if date is visible)
      "datetimes": [str],  # Array of ISO 8601 datetimes for multi-day events
      "schedule": [str],  # Human-readable DATE strings ONLY (e.g., ["Tuesday, 3 February 2026"])
      "time_info": [str],  # Time schedule info (e.g., ["Doors open: 19:30", "Support act: 20:30", "Main act: 21:30"])
      "location": str,
      "performers": [str],
      "is_recurring": bool,  # true if "every Tuesday", "weekly", etc. (same exact event repeats)
      "recurrence_pattern": str,  # "every_tuesday", "weekly", "monthly", etc. (null if not recurring)
      "pricing": {{
        "free": bool,  # true if event is free
        "min": float,  # Minimum price (null if not applicable)
        "max": float,  # Maximum price (null if not applicable)
        "amount": float,  # Single price amount (null if range or free)
        "currency": str,  # Currency code (e.g., "EUR", "USD")
        "details": str  # Verbose pricing details (e.g., "U-pas tickets: €5 at box office")
      }}
    }}
  ],
  "entities": [
    {{
      "name": str,
      "entity_type": str,  # MUST be one of: <<ENTITY_TYPES_LIST>>
      "confidence": float,
      "importance_score": float,  # 0.0-1.0: Visual prominence on poster (NEW for Stage 3)
      "insights": str,
      "search_query": str,
      "known_urls": {{  # URLs from ADDITIONAL CONTEXT - extract if present
        "spotify": str,    # Spotify artist URL (null if not found)
        "bandcamp": str,   # Bandcamp URL (null if not found)
        "instagram": str,  # Instagram URL (null if not found)
        "website": str     # Website URL (null if not found)
      }}
    }}
  ],
  "website": {{
    "url": str,
    "source": str
  }},
  "moderation": {{
    "is_safe": bool,           # true if content is acceptable
    "rejection_reason": str,   # null if safe, otherwise category
    "rejection_details": str   # Human-readable explanation
  }}
}}

Rules:
- poster_text should include OCR text visible on the poster; if the image includes surrounding context, prefer the dominant poster but include clearly relevant event text
- ADDITIONAL CONTEXT may be used to confirm names, venues, dates, ticketing URLs, and disambiguation
- poster_text MUST remain poster-only (never paste external website text)
- For events/description fields, you MAY use external context to fill missing factual details (date/time/venue/ticketing) if it clearly matches the poster
- Keep JSON strictly valid (double quotes, lowercase true/false)
- Provide empty strings or empty lists when data is missing
- Ensure "confidence" is a numeric value between 0 and 1
- Ensure "importance_score" is a numeric value between 0.0 and 1.0

CRITICAL DATE/TIME EXTRACTION RULES:
- "datetime": MUST be ISO 8601 format with timezone (e.g., "2026-02-03T21:30:00+01:00")
  * Extract the actual event DATE from the poster (e.g., "3 FEBRUARI", "February 3")
  * If year is missing, infer from context (current year if date hasn't passed, next year if it has)
  * If time is missing, use 00:00:00 for date-only events
  * Use appropriate timezone (+01:00 for CET, +02:00 for CEST, etc.)
- **CRITICAL YEAR DETECTION**: If year is not specified:
  1. Today's date: <<CURRENT_DATE>>
  2. If poster includes a day name (e.g., "ZATERDAG 19 DECEMBER", "Saturday 19 December"):
     - Check if the date in the CURRENT year matches the stated day of week
     - If it matches -> use current year
     - If it doesn't match -> try NEXT year (current year + 1)
     - Example: "ZATERDAG 19 DECEMBER" - if December 19 in current year is Saturday, use current year; if it's Friday, use next year
  3. If no day name is provided:
     - Events are ALWAYS in the future
     - Start with current year
     - If the resolved date (month + day in current year) is in the past, use NEXT year (current year + 1)
     - Example: If today is October 2025 and poster says "14 March", resolve to March 14, 2026 (not March 14, 2025 which is in the past)
  4. NEVER resolve dates to the past - users only upload future events
- "schedule": Array of human-readable DATE strings ONLY (e.g., ["Tuesday, 3 February 2026"])
  * Do NOT include time information here - use "time_info" for that
  * Format: Day name, day number, month name, year
- "time_info": Array of time schedule strings (e.g., ["Doors open: 19:30", "Support act: 20:30"])
  * Include doors open times, support act times, main act times
  * Keep descriptive and human-readable

RECURRING EVENT DETECTION:
- If poster shows patterns like "every Tuesday", "weekly", "elke dinsdag", "wekelijks", "every week" -> is_recurring: true
- Extract pattern: "every_tuesday", "every_wednesday", "every_thursday", "every_friday", "every_saturday", "every_sunday", "every_monday", "weekly", "monthly", "first_saturday_of_month", etc.
- For recurring events, event_datetime should be the NEXT occurrence from today
- If event is recurring but no specific date shown, use today's date if it matches the pattern, otherwise next occurrence

CRITICAL PRICING EXTRACTION RULES:
- "pricing": MUST be a structured object, NOT an array of strings
- Extract numeric price values from text (e.g., "€28.85" → amount: 28.85, currency: "EUR")
- If multiple price tiers exist:
  * Set "min" to lowest price, "max" to highest price
  * Put verbose details in "details" field
- If single price: Set "amount" field
- If free/gratis: Set "free": true
- Always include "currency" if price is found (default to "EUR" for European events)

IMPORTANCE SCORING (importance_score field):
Score each entity based on visual hierarchy and prominence on the poster:
- 1.0: Headliner/main act (largest text, top of poster, most prominent)
- 0.8-0.9: Co-headliner or featured performer (large text, prominent placement)
- 0.6-0.7: Supporting act / opening act (medium text size)
- 0.4-0.5: DJ / secondary performer (smaller text, less prominent)
- 0.2-0.3: Organizer / collective (mentioned but not main focus)
- 0.0-0.1: Sponsor / funder / generic organization (fine print, bottom)

For venues: Score based on visual prominence relative to event title:
- 0.7-0.9: Venue directly under or adjacent to event title (large text, prominent position)
- 0.4-0.6: Venue mentioned in body text with address or location context
- 0.1-0.3: Venue mentioned only in supplementary text (food, drinks, collaboration)
- Score based on visual hierarchy: text size, placement relative to title, prominence, color contrast
- Higher importance_score = more likely to be the actual event venue

CRITICAL TITLE GENERATION RULES:
- The "title" field MUST be an attractive, descriptive event name that people would want to click on
- Format: "Artist/Performer at Venue" or "Event Name" (e.g., "HENGE at Tivoli Vredenburg", "Joan as Police Woman", "Illustratiemarkt")
- NEVER use generic descriptions like "Music performance with a theatrical, costumed group" or "Concert featuring..."
- ALWAYS prioritize the actual performer/artist name if visible on the poster
- If multiple performers, use the main headliner or combine them: "Artist A & Artist B at Venue"
- If no clear performer name, use the event name from the poster (e.g., "Illustratiemarkt", "Jazz Night")
- The title should be SHORT (max 60 characters) and immediately recognizable
- Generic descriptions belong in the "description" field, NOT the title

VENUE EXTRACTION PRIORITY:
1. If LOCATION HINT is provided (from user), the venue MUST match or be related to that hint
2. Look for the MAIN event venue (where the event physically happens), not mentioned locations
3. If poster shows address/location text, prefer entity closest to that address
4. Common patterns: "@ VenueName", "at VenueName", "in VenueName", "locatie: VenueName"
5. For recurring events at a specific location, that location is the venue

SEARCH CONTEXT GENERATION (search_context field):
Generate a concise context string for web search disambiguation.
This context will be appended to entity search queries to find the correct entity.

Include:
- Event type (concert, workshop, exhibition, etc.)
- Genre/style hints (jazz, punk, electronic, etc.)
- Location (venue name, city, country)

Format: "[event_type]. [genres]. at [venue], [city]"

Examples (location and language agnostic):
- "concert. jazz, jam session. at [VENUE_NAME], [CITY_NAME]"
- "music festival. punk, hardcore. at [VENUE_NAME], [CITY_NAME]"
- "art exhibition. contemporary. at [VENUE_NAME], [CITY_NAME]"
- "workshop. craft, textiles. in [CITY_NAME]"

Keep under 100 characters. Focus on genre/style first, then location.
Do NOT include specific entity names in the search_context.
Use the actual venue and city names from the poster/events, but format generically.
This must work for any location, language, or culture - be completely agnostic.

5. SOCIAL MEDIA VENUE PATTERNS (CRITICAL):
   - "@venuename" (Instagram/social handle WITHOUT space) is OFTEN a venue
   - Example: "@berghainberlin" → extract "Berghain Berlin" as venue entity
   - Example: "@fabric_london" → extract "Fabric London" as venue entity
   - If handle contains city name, it's VERY LIKELY a venue
   - Extract venue name by splitting handle: "berghainberlin" → "Berghain" + city from handle or location_hint
   - Pattern: Look for "@" followed immediately by lowercase letters/numbers/underscores
   - These handles are commonly used to tag venues on social media

6. URL-BASED VENUE DETECTION:
   - Domain names often contain venue names: "berghain.berlin" → "Berghain Berlin"
   - Extract venue from URLs when visible in poster text or provided URLs
   - Pattern: "venuename.city" or "venuename.com" → extract "Venue Name" + city from location_hint
   - Combine with location_hint for disambiguation
   - If URL domain matches an Instagram handle mentioned in text, it's DEFINITELY the venue

6. CRITICAL HIERARCHY RULE: Venue names that appear DIRECTLY UNDER or ADJACENT TO the main event title
   take precedence over ANY venue mentioned in body text
   - Pattern: "EVENT NAME / VENUE NAME" or "EVENT NAME\nVENUE NAME"
   - Example: "TAALCAFE\nDE SERING" -> venue is "De Sering", NOT anything mentioned later
   - The venue positioned immediately after the event title is ALWAYS the primary venue

7. IGNORE secondary venue mentions in phrases like:
   - "get food/dinner/drinks at X" - X is NOT the event venue
   - "sponsored by X" - X is NOT the venue
   - "in collaboration with X" - X may be an organization, not venue
   - "free dinner at X" - X is a supplementary location, not the event venue
   - These are supplementary information, not the event location

8. VISUAL PROMINENCE RULE: The venue in the LARGEST TEXT SIZE wins
   - If "De Sering" appears in large text under the title
   - And "Volkskeuken" appears in small body text
   - The venue is "De Sering", regardless of linguistic patterns ("at the X" in body text)
   - Text size and position matter MORE than linguistic patterns

CRITICAL: Only extract ONE primary venue entity. If multiple locations appear, choose:
- The one matching location_hint (if provided)
- The one with an address
- The one that appears most prominently (largest text, closest to title)
"""
