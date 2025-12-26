"""
Vision Analysis Prompt - Proven Prompt from Previous Implementation

Purpose:
    Builds the comprehensive vision analysis prompt used in Stage 2 Pre-Enrichment.
    This prompt is battle-tested from git commit a41e6bb and extracts:
    - poster_text (OCR)
    - events (title, datetime, location, pricing, performers)
    - entities (name, entity_type, confidence, insights, search_query)
    - vision_context (event_type, genre_hints, atmosphere_tags, etc.)
    - website (QR code detection)

Enhancement for Stage 2:
    - Adds Context Doc injection (from website scraping)
    - Adds location_hint and extra_context support
    - Maintains all proven rules and patterns

Source:
    Based on apps/ingestion/core/combined_processor.py:_build_vision_prompt() (commit a41e6bb)
"""

from datetime import datetime

from apps.shared.entity_types import EntityType


def build_vision_prompt(
    context_doc: str = "",
    location_hint: str = "",
    extra_context: str = "",
    current_date: str = "",
    existing_event_types: list[str] = None,
) -> str:
    """
    Build vision analysis prompt with optional Context Doc enhancement.

    Reuses proven prompt from combined_processor.py (commit a41e6bb).
    Enhanced with Context Doc injection for Stage 2 Pre-Enrichment.

    @param context_doc: Synthesized website content from scraping
    @type context_doc: str
    @param location_hint: User-provided location hint
    @type location_hint: str
    @param extra_context: Additional user-provided context
    @type extra_context: str
    @param current_date: Current date string for date inference (e.g., "Wednesday, December 10, 2025")
    @type current_date: str
    @param existing_event_types: List of existing event types to prefer reusing
    @type existing_event_types: Optional[List[str]]
    @return: Complete vision analysis prompt
    @rtype: str
    """
    valid_types = [
        EntityType.MUSICAL_PERFORMER.value,
        EntityType.VISUAL_ARTIST.value,
        EntityType.VENUE.value,
        EntityType.ORGANIZATION.value,
        EntityType.EVENT.value,
    ]
    entity_types_list = ", ".join(valid_types)

    # Get current date if not provided
    if not current_date:
        current_date = datetime.now().strftime("%A, %B %d, %Y")

    # Prepare existing event types for prompt injection
    if existing_event_types is None:
        existing_event_types = []

    # Default types if none exist yet
    if not existing_event_types:
        existing_types_str = "music, art, activism, educational, general"
    else:
        existing_types_str = ", ".join(sorted(existing_event_types))

    # Context injection section (NEW for Stage 2)
    context_parts = []
    if context_doc:
        context_parts.append(f"FROM WEBSITE:\n{context_doc[:2000]}")
    if location_hint:
        context_parts.append(f"LOCATION HINT: {location_hint}")
    if extra_context:
        context_parts.append(f"EXTRA INFO: {extra_context}")

    context_section = ""
    if context_parts:
        context_section = f"""
ADDITIONAL CONTEXT (use to improve accuracy):
{chr(10).join(context_parts)}

"""

    return f"""
You are an expert poster analyst combining computer vision, OCR, and entity reasoning.
{context_section}
CURRENT DATE: {current_date}

Focus STRICTLY on the main poster content and produce a rich, structured JSON object with the following keys:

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
      "is_series": bool,  # true if event is part of a recurring series where each instance has DIFFERENT content/artists
      "series_name": str,  # name of the series if is_series is true (e.g., "Jazz Op Tilt Jam Sessions")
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
      "entity_type": str,  # MUST be one of: {entity_types_list}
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
- NEVER include text from outside the main poster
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
  1. Today's date: {current_date}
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

SERIES EVENT DETECTION (different from recurring):
- A "series" is a recurring event concept where each instance has DIFFERENT content/artists
- Examples: "Jazz Op Tilt Jam Sessions", "Open Mic Night", "Weekly DJ Night", "Jam Sessions"
- If poster shows patterns like "every Sunday", "weekly", "elke zondag", "wekelijks", but with SPECIFIC artists for THIS instance -> is_series: true
- Set series_name to the event series name (e.g., "Jazz Op Tilt", "Open Mic Night")
- This is DIFFERENT from is_recurring which means "show this exact event every week"
- Series events: each poster is a unique instance with specific artists/date, linked by series_name
- If event title contains "Jam Sessions", "Open Mic", "Weekly", etc., consider it a series
- Key distinction: is_recurring = same content repeats; is_series = recurring concept but different content each time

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
- The one DIRECTLY UNDER the event title (highest priority)

VENUE ENTITY EXTRACTION:
- Extract ALL potential venue entities from the poster
- Assign importance_score based on visual prominence (text size, position relative to title)
- Venues directly under the event title should have importance_score >= 0.7
- Venues mentioned only in body text should have importance_score <= 0.3
- The venue with highest importance_score will be used for Google Places lookup
- If that fails, next highest will be tried

EXAMPLE - CORRECT VENUE EXTRACTION:
Poster text shows:
  "TAALCAFE" (large title)
  "DE SERING" (medium text, directly under title)
  "...get free dinner at the Volkskeuken..." (small body text)

CORRECT extraction:
  entities: [
    {{"name": "De Sering", "entity_type": "venue", "importance_score": 0.9, "insights": "Appears directly under event title in large text"}},
    {{"name": "Volkskeuken", "entity_type": "venue", "importance_score": 0.2, "insights": "Mentioned in body text about food - NOT the event venue"}}
  ]
  Primary venue: "De Sering" (highest importance_score, prominent position)

WRONG extraction:
  Primary venue: "Volkskeuken" (only mentioned in body text context - this is INCORRECT)

For "entity_type": Classify each entity using EXACTLY one of these types:
  * "musical_performer" - Bands, DJs, musicians, musical acts (use for ALL music performers)
  * "visual_artist" - Illustrators, designers, visual artists, non-musical performers
  * "venue" - Physical locations (clubs, theaters, galleries, pubs, cultural centers)
  * "organization" - NGOs, collectives, activist groups, sponsors, funders
  * "event" - Event series, festivals, recurring event brands (NOT album names, song titles, or individual event instances)

CRITICAL: Do NOT extract these as "event" entities:
- The event TITLE itself (e.g., if poster is for "Taalcafe", don't extract "Taalcafe" as entity)
- Generic activity names (e.g., "Dutch Practice", "Language Exchange", "Open Mic")
- Album names (e.g., "Medicine Show", "Dark Side of the Moon") are NOT entities - they are metadata
- Song titles are NOT entities - they are metadata
- Individual event instances are NOT entities - they belong in the "events" array

Only extract as "event" entity if it's:
- A recurring event SERIES with a distinct brand/identity (e.g., "Dekmantel", "De Parade")
- A festival name
- A promoter brand that appears on multiple posters
- If unsure whether something is an album/song vs event series, do NOT extract it as an entity

For "event_type": Classify using an EXISTING type if appropriate, or create a new one:

EXISTING TYPES (prefer these): {existing_types_str}

Guidelines:
- Use an existing type if the event fits well (e.g., if "music" exists and event is a concert, use "music")
- Create a new type ONLY if none of the above fit (e.g., "sports", "film", "food", "market", "comedy")
- Keep types lowercase, single-word or hyphenated (e.g., "live-music", "street-art")
- NEVER use: "illegal_activity", "violence", "extremist_political", "hate_speech", "dangerous", "explicit_content" (these are moderation categories, not event types)

Common event types if creating new:
  * "music" - Concerts, festivals, band names, music venues, musical instruments
  * "activism" - Protests, demonstrations, political messaging, QR codes, activist organizations
  * "art" - Exhibitions, galleries, artist names, illustration markets, art fairs, visual art, design markets
  * "educational" - Workshops, seminars, talks, classes, lectures
  * "general" - If unclear or doesn't fit above categories

IMPORTANT: Illustration markets, art fairs, and design markets are ALWAYS "art" (not "market")

For "genre_hints": Only populate for MUSIC events (punk, metal, jazz, electronic, etc.)
For "movement_tags": Only populate for ACTIVISM events (environmental, social justice, etc.)
For "art_style_tags": Only populate for ART events (illustration, contemporary, abstract, etc.)

For "search_query" (per entity): Create SMART, context-aware search queries:

  CRITICAL LOCATION RULES:
  * Extract city from poster text (addresses, venue names, "in [City]", etc.)
  * For VENUES and ORGANIZATIONS: ALWAYS add city if found (e.g., "Berghain Berlin")
  * For PEOPLE (artists, musicians): Add city ONLY if they're explicitly local or it helps disambiguation
  * If no city found, use location_hint if provided

  QUERY STRATEGY BY ENTITY TYPE:
  * Venues/Organizations: "{{name}} {{city}}" (e.g., "Berghain Berlin", "Fabric London")
  * People with common names: "{{name}} {{type}} {{city}}" (e.g., "John Smith musician Berlin")
  * People with unique names: Just "{{name}}" (e.g., "Amelie Lens", "Nina Kraviz")
  * Ambiguous names: "{{name}} {{type}}" (e.g., "ORTEGA musician")

  EXAMPLES:
  * "Berghain Berlin" → finds nightclub, not generic results
  * "Amelie Lens" → unique name, no extra words needed
  * "Warehouse Project Manchester" → venue needs city
  * "John Smith illustrator London" → common name needs disambiguation

  Keep queries SHORT (2-4 words). More keywords = worse results.

KNOWN URLS EXTRACTION (known_urls field):
Extract URLs from ADDITIONAL CONTEXT (EXTRA INFO section) and associate with entities.

When EXTRA INFO contains structured entity information with URLs, extract them:
- Look for patterns like "Spotify: https://open.spotify.com/artist/..."
- Look for patterns like "Bandcamp: https://....bandcamp.com"
- Look for patterns like "Instagram: https://instagram.com/..." or "@handle"
- Look for patterns like "Website: https://..."

Match URLs to entities by name proximity in the context:
- If context shows "1. STRANDED\nSpotify: https://..." → associate URL with entity "STRANDED"
- If context shows "Artist Name\nBandcamp: https://..." → associate URL with that entity

For each entity, populate known_urls with any URLs found in EXTRA INFO:
- spotify: Full Spotify artist URL (e.g., "https://open.spotify.com/artist/0u70yEmZECVD04feDc6WHc")
- bandcamp: Full Bandcamp URL
- instagram: Full Instagram URL or just the handle prefixed with @
- website: Artist/entity website URL

If no URL found for a field, use null or empty string.
IMPORTANT: Only extract URLs from ADDITIONAL CONTEXT, not from the poster image itself.

CRITICAL: DO NOT extract these as entities (metadata only):
- Dates, times, schedules
- Addresses, street names
- Prices, costs
- Website URLs, emails, phone numbers

QR CODE AND WEBSITE DETECTION:
- Look carefully for QR code patterns (black and white square grids, typically in corners or bottom of poster)
- If QR code is visible, READ and DECODE it to extract the full URL
- If explicit URL found in poster text (without QR), extract it directly
- Return the URL in website.url field
- Set source to "qr_code" if from QR code, "poster_text" if from visible text
- If no QR code and no URL visible, leave both url and source as empty strings

CONTENT MODERATION (CRITICAL):
Evaluate if this poster promotes content that should be rejected:
- Illegal activities (drug dealing, weapons sales, illegal services)
- Violence or terrorism (promotes violence, hate crimes, terrorism)
- Extreme political ideologies (far-left/far-right extremism, fascism, communism propaganda)
- Hate speech or discrimination (racism, discrimination, targeting communities)
- Dangerous activities (activities that could harm people, self-harm promotion)
- Explicit content (pornographic or sexually explicit material)

Set moderation.is_safe to false and provide rejection_reason + rejection_details if ANY of these are detected.
Rejection categories: "illegal_activity", "violence", "extremist_political", "hate_speech", "dangerous", "explicit_content"

If content is safe, set moderation.is_safe to true and leave rejection_reason and rejection_details as empty strings.

Respond with ONLY the JSON payload, no prose.
"""
