# Text Enrichment Process - Detailed Step-by-Step Analysis

## Overview

The text enrichment system is a comprehensive multi-source data aggregation pipeline that transforms raw poster text into rich, discoverable event information. The system uses a modular architecture with clear separation of concerns, following the Pragmatic Resilience Architecture principles.

## Architecture Components

The enrichment system consists of five main layers:

1. **Entity Extraction Layer** - Uses OpenRouter LLM to identify entities from text
2. **Multi-Source Enrichment Layer** - Gathers data from Spotify, Google KG, Google Places, and Web sources
3. **Data Curation Layer** - Filters and prioritizes relevant information
4. **Output Formatting Layer** - Structures the final enriched text
5. **Orchestration Layer** - Coordinates the entire workflow

## Step-by-Step Process

### Phase 0: Poster Analysis (Unified Vision + Multimodal OCR)

1. **Combined Vision + OCR Call**
   - **Location**: `de_onderbuik/scrapers/extract.py:280-353`
   - `_combined_vision_ocr()` handles vision context, OCR extraction, entity inference, and quality metadata in a single multimodal request. The prior `_analyze_poster_with_vision()` helper has been retired.

### Phase 1: Initialization and Configuration

1. **Factory Setup** (`create_text_enricher()`)

   - **Location**: `de_onderbuik/enrichment/__init__.py:78-189`
   - Initializes all external service clients (OpenRouter, Spotify, Google APIs, Tavily)
   - Creates entity extractor with OpenRouter client
   - Sets up enrichment providers for each available service
   - Creates filter and formatter components
   - Returns configured orchestrator with all dependencies wired

2. **Configuration Validation**
   - **Location**: `de_onderbuik/enrichment/contracts.py:123-128`
   - Validates enrichment parameters (max_entities, timeouts, limits)
   - Sets up provider-specific search limits
   - Configures progress display options

### Phase 2: Entity and Location Extraction

3. **URL Detection and Content Extraction**

   - **Location**: `de_onderbuik/enrichment/orchestrator.py:176-322`
   - **URL Patterns**: `de_onderbuik/enrichment/entity_extraction.py:136-140`
   - **Content Filtering**: `de_onderbuik/scrapers/firecrawl_scraper.py`

   ```python
   # Uses regex patterns to find URLs
   URL_PATTERNS = [
       r'https?://[^\s\n\r]+',  # Standard HTTP/HTTPS URLs
       r'www\.[^\s\n\r]+\.[a-z]{2,}',  # www.domain.com format
       r'[a-zA-Z0-9-]+\.[a-z]{2,}(?:/[^\s]*)?',  # domain.com format
   ]
   ```

   - Extracts URLs from raw poster text
   - Uses Firecrawl for single-page content extraction
   - Applies content filtering to remove noise (cookies, navigation, ads)
   - Context-aware filtering using first 10 words from poster text

4. **Location Information Extraction**

   - **Location**: `de_onderbuik/enrichment/entity_extraction.py:208-241`
   - **Prompt**: `de_onderbuik/enrichment/entity_extraction.py:85-104`

   ```python
   # Uses LOCATION_EXTRACTION_PROMPT
   LOCATION_EXTRACTION_PROMPT = """
   Extract location information from this text.

   Look for:
   - Venue names
   - Street addresses
   - City names
   - Neighborhood/area names
   - Postal codes
   - Country names

   Text: {text}

   List each location element:
   VENUE: [venue name]
   ADDRESS: [street address]
   CITY: [city name]
   AREA: [neighborhood/area]
   COUNTRY: [country]
   """
   ```

   - LLM analyzes combined poster text + website content
   - Extracts structured location data
   - Includes venue, address, city, area, and country information

5. **Entity Extraction from Website Content**

   - **Location**: `de_onderbuik/enrichment/entity_extraction.py:243-270`
   - **Prompt**: `de_onderbuik/enrichment/entity_extraction.py:106-130`

   ```python
   # Uses EVENT_ENTITY_EXTRACTION_PROMPT
   EVENT_ENTITY_EXTRACTION_PROMPT = """
   Analyze this website content from an event page and extract all relevant event entities.

   Focus on identifying:
   - Performing artists/bands/DJs (the actual performers, not the event name)
   - Supporting acts, opening acts
   - Headliners vs supporting performers
   - Event organizers/promoters
   - Venue/location details
   - Event dates and times

   IMPORTANT: Distinguish between:
   - Event names (e.g., "Loose Ends Festival") vs actual performers
   - Venue names vs performer names
   - Organizer names vs performer names

   Website content:
   {website_content}

   List each performing entity on a separate line:
   PERFORMER: [artist/band name]
   VENUE: [venue name]
   ORGANIZER: [organizer name if different from venue]
   EVENT: [event name if different from performer names]
   """
   ```

   - Processes filtered website content with specialized prompt
   - Focuses on performers, venues, organizers, and events
   - Higher confidence scores for website-extracted entities

6. **Entity Extraction from Poster Text**

   - **Location**: `de_onderbuik/enrichment/entity_extraction.py:168-206`
   - **Prompt**: `de_onderbuik/enrichment/entity_extraction.py:66-83`

   ```python
   # Uses ENTITY_EXTRACTION_PROMPT
   ENTITY_EXTRACTION_PROMPT = """
   Analyze this text extracted from a poster and identify all meaningful entities.

   Extract each distinct name, term, or item that could be:
   - Performer/artist/band names (keep complete names together)
   - Venue/location names
   - Event/festival names
   - Dates, times, prices, websites

   IMPORTANT: Combine multi-word names that belong together.
   Examples: "LOOSE ENDS" = one entity, "FEMME FUGAZI" = one entity, "THE BUG CLUB" = one entity

   List each entity on a separate line in this format:
   ENTITY: entity_name

   Text to analyze:
   {text}
   """
   ```

   - LLM analyzes raw poster text for entities
   - Combines multi-word names into single entities
   - Classifies entities by type (performer, venue, event, etc.)

7. **Entity Prioritization**
   - **Location**: `de_onderbuik/enrichment/orchestrator.py:437-459`
   - Prioritizes performers, venues, and organizers
   - Limits total entities based on configuration
   - Maintains entity metadata (confidence, source, context)

### Phase 3: Multi-Source Data Enrichment

8. **Spotify Music Data Enrichment**

   - **Location**: `de_onderbuik/enrichment/providers.py:70-275`
   - **API Client**: `de_onderbuik/extractors/spotify_extractor.py`
   - Filters entities to focus on likely musical performers
   - Searches Spotify API for artist matches
   - Prioritizes exact name matches, then high-popularity artists
   - Retrieves comprehensive artist data:
     - Popularity scores and follower counts
     - Genre classifications
     - Top tracks and recent albums
     - Related artists
     - Spotify URLs and detailed metadata

9. **Google Knowledge Graph Enrichment**

   - **Location**: `de_onderbuik/enrichment/providers.py:281-331`
   - **API Client**: `de_onderbuik/extractors/google_kg_extractor.py`
   - Enriches entities with structured knowledge data
   - Searches for entity information and descriptions
   - Retrieves entity types, descriptions, and official URLs
   - Limited search quota to avoid API costs

10. **Google Places Venue Enrichment**

    - **Location**: `de_onderbuik/enrichment/providers.py:337-387`
    - **API Client**: `de_onderbuik/extractors/google_places_extractor.py`
    - Focuses on venue-type entities only
    - Searches Google Places API for venue details
    - Retrieves ratings, addresses, contact information
    - Includes business hours, photos, and reviews

11. **Web Search and Scraping Enrichment**
    - **Location**: `de_onderbuik/enrichment/providers.py:393-526`
    - **Search Client**: `de_onderbuik/extractors/tavily_extractor.py`
    - **Scraping Client**: `de_onderbuik/scrapers/firecrawl_scraper.py`
    - Creates context-aware search queries for each entity
    - Uses Tavily search to find relevant web content
    - Applies Firecrawl for clean single-page extraction
    - Filters content using query context
    - Removes navigation, ads, and other noise

### Phase 4: Data Filtering and Curation

12. **Rule-Based Data Filtering**
    - **Location**: `de_onderbuik/enrichment/filtering.py:99-237`
    - **Configuration**: `de_onderbuik/enrichment/filtering.py:61-80`
    - **Spotify Data Filtering**:
      - **Location**: `de_onderbuik/enrichment/filtering.py:131-158`
      - Requires exact match OR popularity ≥ 30
      - Removes low-confidence or unpopular artist matches
    - **Knowledge Graph Filtering**:
      - **Location**: `de_onderbuik/enrichment/filtering.py:160-178`
      - Keeps only event-related entity types
      - Includes music, venue, event, organization types
    - **Places Data Filtering**:
      - **Location**: `de_onderbuik/enrichment/filtering.py:180-200`
      - Excludes non-event venues (restaurants, offices, etc.)
      - Keeps music venues, theaters, clubs, arenas
    - **Web Search Filtering**:
      - **Location**: `de_onderbuik/enrichment/filtering.py:202-207`
      - Generally keeps all results (pre-filtered by search terms)
    - **Social Media Filtering**:
      - **Location**: `de_onderbuik/enrichment/providers.py:1015-1041`
      - Filters occur during extraction (URL detection and platform categorization)
      - No additional filtering needed in main filter (already curated)

### Phase 5: Output Formatting and Presentation

13. **Comprehensive Text Formatting**
    - **Location**: `de_onderbuik/enrichment/formatting.py:75-137`
    - **Cost Tracking**: `de_onderbuik/utils/cost_calculator.py`
    - **Header Section**: Processing timestamp and methodology
    - **Social Media Section**: `de_onderbuik/enrichment/formatting.py:464-516`
    - **Formatted Sections**: Original text, website content, location, venues, entities, Spotify, KG, web search, social media, and summary
    - **Original Text**: Raw poster input for reference
    - **Website Content**: Filtered web content with metadata
    - **Location Information**: Structured venue and address data
    - **Venue Details**: Google Places information with ratings
    - **Entity Summary**: Grouped entities by type
    - **Spotify Data**: Artist details, popularity, discography
    - **Knowledge Graph**: Entity descriptions and classifications
    - **Web Search Results**: Search summaries and source URLs
    - **Cost Summary**: API usage and pricing breakdown

## Data Flow Architecture

```
Raw Text → Entity Extraction → Multi-Source Enrichment → Filtering → Formatting
    ↓              ↓                    ↓              ↓           ↓
  URLs      OpenRouter LLM        Spotify API      Rule-based   Structured
  Found     with prompts         Google KG API     filtering    text output
            Location data        Google Places     Quality      with sections
            Entity types         Web scraping      thresholds   Cost tracking
            Confidence scores     Content filtering  Context      Statistics
            Source metadata                        preservation
```

**Main Workflow Coordination**:

- **Location**: `de_onderbuik/enrichment/orchestrator.py:110-166`
- Coordinates all phases in sequence
- Handles error propagation and graceful degradation
- Manages progress feedback and logging
- Orchestrates the complete enrichment pipeline

## Error Handling and Resilience

- **Graceful Degradation**: Each provider can fail independently
- **Comprehensive Logging**: All steps logged with context
- **Progress Feedback**: Optional progress display for long operations
- **Cost Tracking**: Real-time API usage and cost monitoring
- **Timeout Management**: Configurable timeouts for all operations
- **Retry Logic**: Built into underlying API clients

## Performance Characteristics

- **Total Processing Time**: 5-15 seconds (depends on enabled providers)
- **Memory Usage**: 20-100MB (depends on enrichment data volume)
- **API Calls**: 10-30 requests (depends on entities found)
- **Concurrent Processing**: Parallel provider execution where possible

## Configuration Parameters

```python
EnrichmentConfig(
    max_entities=10,           # Maximum entities to process
    max_places=5,             # Maximum places to search
    max_web_results=3,        # Maximum web results per entity
    timeout_seconds=30.0,     # Request timeout
    enable_progress=False,    # Progress display
    spotify_search_limit=5,   # Spotify search limit
    kg_search_limit=5,        # Knowledge Graph limit
    web_search_limit=3,       # Web search limit
    places_search_limit=3     # Places search limit
)
```

## Cost Optimization Features

- **Provider Availability Checking**: Only calls available APIs
- **Search Limits**: Configurable limits per provider
- **Content Filtering**: Reduces noise and API calls
- **Deduplication**: Avoids redundant processing
- **Caching**: Built into underlying API clients
- **Real-time Cost Tracking**: Monitors usage across all providers

## Output Structure

The final output is a comprehensive, structured text document containing:

1. **Metadata**: Processing timestamp, methodology, cost summary
2. **Source Material**: Original text, discovered URLs, filtered content
3. **Entity Information**: Grouped and classified entities
4. **Enrichment Data**: Detailed information from each provider (Spotify, Knowledge Graph, Places, Web Search, Social Media)
5. **Statistics**: Processing metrics and data quality indicators
6. **Cost Breakdown**: API usage and pricing information

This modular design ensures the system can be easily extended with new providers, modified for different use cases, and maintained with clear separation of concerns while providing comprehensive, multi-source event enrichment capabilities.

## Key Code Locations Summary

### Core Workflow Files

- **Main Orchestrator**: `de_onderbuik/enrichment/orchestrator.py:110-166`
- **Factory Setup**: `de_onderbuik/enrichment/__init__.py:78-189`
- **Configuration**: `de_onderbuik/enrichment/contracts.py:108-128`

### Entity Extraction (Phase 2)

- **URL Detection**: `de_onderbuik/enrichment/orchestrator.py:176-322`
- **URL Patterns**: `de_onderbuik/enrichment/entity_extraction.py:136-140`
- **Location Extraction**: `de_onderbuik/enrichment/entity_extraction.py:208-241`
- **Website Entity Extraction**: `de_onderbuik/enrichment/entity_extraction.py:243-270`
- **Poster Entity Extraction**: `de_onderbuik/enrichment/entity_extraction.py:168-206`
- **Entity Prioritization**: `de_onderbuik/enrichment/orchestrator.py:437-459`

### Enrichment Providers (Phase 3)

- **Spotify Provider**: `de_onderbuik/enrichment/providers.py:70-275`
- **Google KG Provider**: `de_onderbuik/enrichment/providers.py:281-331`
- **Google Places Provider**: `de_onderbuik/enrichment/providers.py:337-387`
- **Web Search Provider**: `de_onderbuik/enrichment/providers.py:393-526`
- **Social Media Provider**: `de_onderbuik/enrichment/providers.py:839-1223`

11. **Social Media Link Discovery**

    - **Location**: `de_onderbuik/enrichment/providers.py:839-1223`
    - **Search Client**: `de_onderbuik/extractors/tavily_extractor.py`
    - **Platform Detection**:
      - **Instagram**: Profile URLs and handles (@username)
      - **Facebook**: Page URLs and profile links
      - **Twitter/X**: Profile URLs and handles (@username)
      - **TikTok**: Profile URLs and handles (@username)
      - **YouTube**: Channel and user profile URLs
      - **Other Platforms**: LinkedIn, Discord, Twitch, SoundCloud, etc.
    - **Features**:
      - Context-aware search queries based on entity type
      - URL extraction from web search results and content
      - Handle normalization (converts @username to full profile URLs)
      - Platform categorization with confidence scoring
      - Comprehensive social media presence detection

### Context-Aware Seed Entities

1. **Seed Entity Injection**

- Produces JSON with vision context, cleaned OCR lines, event context, inferred entities, and quality diagnostics.
- Supplies seed entities and event context directly to the enrichment orchestrator for consistent downstream reasoning.

2. **Orchestrator Seed Handling**

- When seed entities are available, the orchestrator skips redundant extraction passes.
- Seed metadata is transformed into `EntityData` instances, preserving insights for provider enrichment.

3. **Provider Context Usage**

- Providers (Spotify, Google KG, Places, Firecrawl, Social Media) receive seed entities and event context values.
- Seed filters bias enrichment toward poster-identified performers and venues, reducing noisy lookups.

4. **Facade Enhancements**

- `TextEnricher.enrich_text()` now accepts `vision_context`, `seed_entities`, and `event_context`.
- Backward compatibility maintained while providing richer orchestration inputs.

5. **Testing**

- Added explicit coverage ensuring seeded entities and event context propagate through the facade to orchestrator.

### Data Filtering (Phase 4)

- **Main Filter**: `de_onderbuik/enrichment/filtering.py:99-237`
- **Filter Configuration**: `de_onderbuik/enrichment/filtering.py:61-80`

### Output Formatting (Phase 5)

- **Main Formatter**: `de_onderbuik/enrichment/formatting.py:75-137`
- **Cost Calculator**: `de_onderbuik/utils/cost_calculator.py`

### Prompts and Configuration

- **Entity Extraction Prompt**: `de_onderbuik/enrichment/entity_extraction.py:66-83`
- **Location Extraction Prompt**: `de_onderbuik/enrichment/entity_extraction.py:85-104`
- **Website Entity Prompt**: `de_onderbuik/enrichment/entity_extraction.py:106-130`
