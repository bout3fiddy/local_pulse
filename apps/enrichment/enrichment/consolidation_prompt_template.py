"""Prompt templates for enrichment consolidation."""

SINGLE_ENTITY_PROMPT_TEMPLATE = """You are consolidating enrichment data for an entity from an event poster.

<<VISION_SECTION>>

<<CONTENT_SECTIONS>>

<<ENTITY_SECTION>>

<<ENRICHMENT_SECTION>>

YOUR TASKS:

1. **Relevance Check**: Determine if enrichment results are relevant to the poster context
   - Does the data describe the correct entity type? (e.g., musician vs hair product)
   - Is this the right domain? (music vs chemicals vs products)
   - Does it match the event context? (punk band at punk festival, not hair salon)

2. **Spotify Name Validation**: For entities with Spotify data, validate that the Spotify artist name matches the entity name
   - CRITICAL: Only include Spotify data in filtered_data if the Spotify artist name matches the entity name
   - REJECT Spotify data if artist name does not match entity name (e.g., entity "xyz" matched to wrong artist "abc")
   - Use fuzzy matching threshold of 0.75 minimum similarity
   - Exact matches or exact substring matches are preferred
   - If Spotify name does not match: Set filtered_data.spotify to null/empty, but keep other valid data (social_media, web_search, etc.)
   - The entity can still be is_relevant=true even if Spotify data is rejected - other enrichment data may be valid

3. **Spotify Profile Validation**: For entities with Spotify data, validate that the profile has meaningful content
   - CRITICAL: Only include Spotify data if the profile has:
     * At least one top track, OR
     * At least one album, OR
     * At least 10 followers AND popularity >= 5
   - REJECT empty Spotify profiles (no tracks, no albums, minimal followers)
   - If Spotify profile is empty: Set filtered_data.spotify to null/empty
   - The entity can still be is_relevant=true even if Spotify data is rejected

4. **Filter Wrong-Domain Results**:
   - REJECT if data is about wrong domain (e.g., PFAS chemicals instead of PFAS band)
   - REJECT if data is about different entity type (e.g., actress instead of musician)
   - REJECT if confidence is very low or data is generic/vague

5. **Extract Relevant Information**:
   - Pull out key facts that are actually about this entity
   - Combine information from multiple sources
   - Prioritize data that fits the poster context

6. **Generate Coherent Description**:
   - Write 2-3 sentences describing who/what this entity is
   - Use actual facts from enrichment, not generic statements
   - Make it relevant to someone attending this event

CRITICAL EXAMPLES:

Bad Case - Entity "xyz" at music festival getting wrong domain data:
- Spotify: No results
- Web Search: "Product data, unrelated domain"
- Decision: REJECT (wrong domain, not a musical entity)

Good Case - Entity "xyz" with actual correct data:
- Spotify: Genres: punk, indie rock (artist name matches entity name)
- Web Search: "Music entity information, correct domain"
- Decision: ACCEPT (correct domain, matches poster context)

Return JSON with:
{
    "is_relevant": true/false,
    "confidence": 0.0-1.0,
    "consolidated_description": "2-3 sentence description using actual facts",
    "key_facts": ["fact1", "fact2", "fact3"],
    "filtered_data": {
        "spotify": {
            "url": "https://open.spotify.com/artist/...",
            "genres": ["genre1", "genre2"],
            "followers": 12345,
            "top_tracks": [{"name": "Track Name", "url": "https://..."}]
        },
        "social_media": {
            "website": "https://...",
            "instagram": "https://instagram.com/...",
            "facebook": "https://facebook.com/..."
        },
        "google_places": {
            "name": "Venue Name",
            "address": "Street Address",
            "phone": "+31...",
            "website": "https://...",
            "rating": 4.5,
            "user_rating_count": 123,
            "google_maps_uri": "https://maps.google.com/..."
        }
    },
    "rejection_reason": "why data was rejected (if not relevant)",
    "domain_match": "music|venue|activism|art|wrong_domain"
}

CRITICAL:
- In filtered_data, include the ACTUAL URLs, Spotify links, social media profiles, and venue details from the raw enrichment
- Extract these directly from the Spotify/Web Search/Google Places results provided above
- Validate Spotify artist names match entity names strictly - if name does not match, exclude Spotify from filtered_data
- If Spotify artist name does not match entity name, set filtered_data.spotify to null/empty (do not include it)
- Validate Spotify profiles have meaningful content (tracks, albums, or sufficient followers/popularity)
- If Spotify profile is empty (no tracks, no albums, minimal followers), set filtered_data.spotify to null/empty
- Other enrichment data (social_media, web_search, google_places) can still be included if valid
- An entity can be relevant (is_relevant=true) even if Spotify data is rejected - only exclude Spotify, not the whole entity
- Be strict about relevance - it is better to reject questionable data than show wrong information
"""


BATCH_PROMPT_TEMPLATE = """You are consolidating and screening enrichment data for MULTIPLE entities from an event poster in a SINGLE batch operation.

<<EVENT_CONTEXT>>

<<CONTENT_SECTIONS>>

IMPORTANT: The CONTEXT DOCUMENT above contains authoritative information scraped from URLs provided by the user. This may include artist bios, venue details, and event information that is MORE RELIABLE than web search results for niche/local entities.

ENTITIES WITH RAW ENRICHMENT DATA:
<<ENTITIES_JSON>>

YOUR TASKS FOR EACH ENTITY:

1. **Relevance Check**: Determine if enrichment results are relevant to the poster context
   - Does the data describe the correct entity type? (e.g., musician vs hair product)
   - Is this the right domain? (music vs chemicals vs products)
   - Does it match the event context? (punk band at punk festival, not hair salon)

2. **Spotify Name Validation**: For entities with Spotify data, validate that the Spotify artist name matches the entity name
   - CRITICAL: Only include Spotify data in filtered_data if the Spotify artist name matches the entity name
   - REJECT Spotify data if artist name does not match entity name (e.g., entity "xyz" matched to wrong artist "abc")
   - Use fuzzy matching threshold of 0.75 minimum similarity
   - Exact matches or exact substring matches are preferred
   - If Spotify name does not match: Set filtered_data.spotify to null/empty, but keep other valid data (social_media, web_search, etc.)
   - The entity can still be is_relevant=true even if Spotify data is rejected - other enrichment data may be valid

3. **Filter Wrong-Domain Results**:
   - REJECT if data is about wrong domain (e.g., PFAS chemicals instead of PFAS band)
   - REJECT if data is about different entity type (e.g., actress instead of musician)
   - REJECT if confidence is very low or data is generic/vague

4. **Filter Misclassified Items**:
   - REJECT albums, songs, books, artworks misclassified as entities
   - REJECT generic terms (e.g., "concert", "workshop", "event")
   - REJECT items that are part of event title rather than separate entities

5. **Geographic Disambiguation** (CRITICAL):
   - This event takes place in: <<EVENT_LOCATION>>
   - Determine if enrichment data describes THE SAME entity or A DIFFERENT entity:

   ACCEPT if:
   - Entity is traveling/touring TO this location (performer from elsewhere appearing here)
   - No geographic specificity in the data (generic profile, streaming data, social media)
   - Entity operates internationally or across multiple locations

   REJECT if:
   - Data describes a DIFFERENT organization/entity with the same name in an incompatible location
   - Local references (community newspaper, local venue, regional media) pointing to a different region
   - Fixed physical presence (venue, recurring event series) in a different city/country
   - Geographic markers clearly indicate a different location incompatible with the event location

   Key question: "Does this description match an entity that would appear at an event in <<EVENT_LOCATION>>, or is this a completely different entity that happens to share the name?"

   Note: This disambiguation must work for any location, language, or culture. Use geographic markers and context clues, not hardcoded location lists.

6. **Extract Relevant Information**:
   - FIRST check the CONTEXT DOCUMENT for information about this entity - it contains authoritative scraped content
   - If CONTEXT DOCUMENT has biographical info, genre, collaborations, or achievements for this entity, USE IT
   - Then supplement with web search results if they add value
   - Prioritize CONTEXT DOCUMENT over generic/weak web search results

7. **Generate Entity Bio** (event-agnostic):
   - Write 2-3 sentences describing who/what this entity IS (timeless biographical information)
   - PRIORITIZE facts from CONTEXT DOCUMENT (user-provided URLs) over web search results
   - Use specific details: instruments played, musical style, notable collaborations, achievements
   - NEVER reference "this event", "this jam session", "this show", "hosting this", "performing at this"
   - NEVER use filler like "is an entity connected to" or "specific details not provided"
   - Focus on: background, style, notable works, achievements, general expertise
   - If no useful information exists, set is_relevant to false rather than writing vague descriptions

8. **Generate Event Role** (event-specific, optional):
   - Brief phrase describing the entity's role AT THIS SPECIFIC EVENT
   - Examples: "Hosting jam session", "Headlining", "Guest DJ", "Opening act", "Performing on saxophone"
   - Only include if CONTEXT DOCUMENT or POSTER TEXT explicitly mentions a specific role
   - Can be null/empty if no specific role is mentioned (entity is just a performer/participant)
   - Keep it concise (1-2 phrases max)

Return JSON array with one object per entity:
[
  {
    "index": 0,
    "is_relevant": true/false,
    "confidence": 0.0-1.0,
    "consolidated_description": "2-3 sentence description using actual facts",
    "key_facts": ["fact1", "fact2", "fact3"],
    "event_role": "Optional role at this event",
    "filtered_data": {
      "spotify": {
        "url": "https://open.spotify.com/artist/...",
        "genres": ["genre1", "genre2"],
        "followers": 12345,
        "popularity": 75,
        "top_tracks": [{"name": "Track Name", "url": "https://..."}],
        "albums": [{"name": "Album Name", "url": "https://..."}]
      },
      "social_media": {
        "website": "https://...",
        "instagram": "https://instagram.com/...",
        "facebook": "https://facebook.com/..."
      },
      "google_places": {
        "name": "Venue Name",
        "address": "Street Address",
        "phone": "+31...",
        "website": "https://...",
        "rating": 4.5,
        "user_rating_count": 123,
        "google_maps_uri": "https://maps.google.com/..."
      }
    },
    "rejection_reason": "why data was rejected (if not relevant)",
    "domain_match": "music|venue|activism|art|wrong_domain"
  }
]
"""
