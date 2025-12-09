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

from apps.shared.entity_types import EntityType


def build_vision_prompt(
    context_doc: str = "",
    location_hint: str = "",
    extra_context: str = ""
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
    @return: Complete vision analysis prompt
    @rtype: str
    """
    valid_types = [
        EntityType.MUSICAL_PERFORMER.value,
        EntityType.VISUAL_ARTIST.value,
        EntityType.VENUE.value,
        EntityType.ORGANIZATION.value,
        EntityType.EVENT.value
    ]
    entity_types_list = ", ".join(valid_types)
    
    # Context injection section (NEW for Stage 2)
    context_section = ""
    if context_doc or location_hint or extra_context:
        context_parts = []
        if context_doc:
            context_parts.append(f"FROM WEBSITE:\n{context_doc[:2000]}")
        if location_hint:
            context_parts.append(f"LOCATION HINT: {location_hint}")
        if extra_context:
            context_parts.append(f"EXTRA INFO: {extra_context}")
        
        context_section = f"""
ADDITIONAL CONTEXT (use to improve accuracy):
{chr(10).join(context_parts)}

"""
    
    return f"""
You are an expert poster analyst combining computer vision, OCR, and entity reasoning.
{context_section}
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
    "art_style_tags": [str]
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
      "search_query": str
    }}
  ],
  "website": {{
    "url": str,
    "source": str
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
- "schedule": Array of human-readable DATE strings ONLY (e.g., ["Tuesday, 3 February 2026"])
  * Do NOT include time information here - use "time_info" for that
  * Format: Day name, day number, month name, year
- "time_info": Array of time schedule strings (e.g., ["Doors open: 19:30", "Support act: 20:30"])
  * Include doors open times, support act times, main act times
  * Keep descriptive and human-readable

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

For venues: Set importance_score to 0.0 (they are handled separately via Google Places in Stage 2).
Score based on visual hierarchy: text size, placement, prominence, color contrast.

CRITICAL TITLE GENERATION RULES:
- The "title" field MUST be an attractive, descriptive event name that people would want to click on
- Format: "Artist/Performer at Venue" or "Event Name" (e.g., "HENGE at Tivoli Vredenburg", "Joan as Police Woman", "Illustratiemarkt")
- NEVER use generic descriptions like "Music performance with a theatrical, costumed group" or "Concert featuring..."
- ALWAYS prioritize the actual performer/artist name if visible on the poster
- If multiple performers, use the main headliner or combine them: "Artist A & Artist B at Venue"
- If no clear performer name, use the event name from the poster (e.g., "Illustratiemarkt", "Jazz Night")
- The title should be SHORT (max 60 characters) and immediately recognizable
- Generic descriptions belong in the "description" field, NOT the title

For "entity_type": Classify each entity using EXACTLY one of these types:
  * "musical_performer" - Bands, DJs, musicians, musical acts (use for ALL music performers)
  * "visual_artist" - Illustrators, designers, visual artists, non-musical performers
  * "venue" - Physical locations (clubs, theaters, galleries, pubs, cultural centers)
  * "organization" - NGOs, collectives, activist groups, sponsors, funders
  * "event" - Event series, festivals, recurring event brands (NOT album names, song titles, or individual event instances)
  
CRITICAL: Do NOT classify album names, song titles, or individual event instances as "event" entities.
  - Album names (e.g., "Medicine Show", "Dark Side of the Moon") are NOT entities - they are metadata
  - Song titles are NOT entities - they are metadata
  - Individual event instances are NOT entities - they belong in the "events" array
  - Only classify recurring event series, festival brands, or promoter names as "event" entities
  - If unsure whether something is an album/song vs event series, do NOT extract it as an entity

For "event_type": Detect the primary event category based on visual cues and content:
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
  * Extract city from poster text (addresses, venue names, "in Amsterdam", etc.)
  * For VENUES and ORGANIZATIONS: ALWAYS add city if found ("Kapitaal Utrecht")
  * For PEOPLE (artists, musicians): Add city ONLY if they're explicitly local or it helps disambiguation
  * If no city found, use country ("Netherlands") for venues/orgs, nothing for people
  
  QUERY STRATEGY BY ENTITY TYPE:
  * Venues/Organizations: "{{name}} {{city}}" (e.g., "Kapitaal Utrecht", "Vogelfrei Utrecht")
  * People with common names: "{{name}} {{type}} {{city}}" (e.g., "John Smith musician Amsterdam")
  * People with unique names: Just "{{name}}" (e.g., "Zuza Loch", "Bob Mollema")
  * Ambiguous names: "{{name}} {{type}}" (e.g., "ORTEGA musician")
  
  EXAMPLES:
  * "Kapitaal Utrecht" → finds print studio, not financial capital
  * "Zuza Loch" → unique name, no extra words needed
  * "Vogelfrei Utrecht" → venue needs city
  * "John Smith illustrator Rotterdam" → common name needs disambiguation
  
  Keep queries SHORT (2-4 words). More keywords = worse results.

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

Respond with ONLY the JSON payload, no prose.
"""
