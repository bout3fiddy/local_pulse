# Analysis of Excessive LLM Calls in Local Pulse System

## Executive Summary

This report identifies the exact locations in the codebase where multiple LLM calls are being made sequentially, leading to performance bottlenecks. The analysis reveals several critical sites where optimization is needed.

## Critical Problem Sites

### 1. Entity Classification - Sequential LLM Calls per Entity

**Location**: `de_onderbuik/enrichment/entity_extraction.py:576-582`

**Code Snippet**:

```python
def _parse_entity_response(self, response: str, source: str, poster_text: str = "", vision_context: str = "") -> List[EntityData]:
    entities = []
    lines = response.split('\n')

    for line in lines:
        line = line.strip()
        if line.startswith('ENTITY:'):
            entity_name = line.replace('ENTITY:', '').strip()
            if entity_name:
                # Use LLM-based classification with context
                classification_result = self.classify_entity_with_context(
                    entity_name,
                    poster_text=poster_text,
                    vision_context=vision_context,
                    enrichment_context=""  # Will be added later if needed
                )
```

**Problem**: For each entity extracted from poster text, a separate LLM call is made to `classify_entity_with_context()`. This method makes an individual `generate_text()` call per entity.

**Impact**: If 10 entities are extracted from a poster, this results in 10 separate LLM API calls.

**Call Count**: 1 LLM call per extracted entity

### 2. Venue Validation - Sequential LLM Calls per Place

**Location**: `de_onderbuik/enrichment/providers.py:427-432`

**Code Snippet**:

```python
def _validate_places_relevance(self, places: List[Dict[str, Any]], poster_text: str, vision_context: str, entity_name: str) -> List[Dict[str, Any]]:
    validated_places = []
    for place in places:
        try:
            place_name = place.get('name', '')

            # Validate venue relevance
            validation_result = self.venue_validator.validate_venue_relevance(
                place_name,
                poster_text,
                vision_context,
                location_context
            )
```

**Problem**: For each place returned by Google Places API, a separate LLM call is made to validate relevance. The `validate_venue_relevance()` method makes a `generate_text()` call.

**Impact**: If Google Places returns 5 venues for a location, this results in 5 separate LLM API calls.

**Call Count**: 1 LLM call per Google Places result

### 3. Venue Validation - Individual LLM Calls per Venue

**Location**: `de_onderbuik/enrichment/venue_validator.py:224-228`

**Code Snippet**:

```python
def validate_venue_relevance(self, external_venue: str, poster_content: str, vision_context: str = "", location_context: str = "") -> VenueValidationResult:
    import time
    start_time = time.time()
    response = self.client.generate_text(
        prompt,
        max_tokens=1024,
        temperature=0.1
    )
```

**Problem**: Each venue validation requires a separate LLM call to `generate_text()`. This is called from the places validation loop above.

**Impact**: Multiplicative effect - if 10 entities × 5 places each = 50 LLM calls just for venue validation.

**Call Count**: 1 LLM call per venue validation

### 4. Content Filtering - LLM Call per URL Content

**Location**: `de_onderbuik/scrapers/firecrawl_scraper.py:580-584`

**Code Snippet**:

```python
def filter_content_with_llm(self, raw_content: str, event_context: str, poster_text: str, vision_context: str) -> Dict[str, Any]:
    response = self.openrouter_client.generate_text(
        prompt,
        max_tokens=2048,
        temperature=0.1
    )
```

**Problem**: Each piece of scraped content requires a separate LLM call to filter and clean the content. This is called for each URL's content.

**Impact**: If 3 URLs are scraped, this results in 3 separate LLM API calls for content filtering.

**Call Count**: 1 LLM call per URL's content

### 5. Spotify Entity Enrichment - Sequential Processing

**Location**: `de_onderbuik/enrichment/providers.py:126-136`

**Code Snippet**:

```python
def enrich_entities(self, entities: List[EntityData], config: EnrichmentConfig) -> Dict[str, Any]:
    for entity in priority_entities:
        try:
            enrichment = self._enrich_single_entity(entity)
            if enrichment:
                spotify_data[entity.name] = enrichment
```

**Problem**: While not using LLM calls directly, this processes entities sequentially when it could be batched. The `_enrich_single_entity()` method makes multiple API calls per entity but could be optimized.

**Impact**: Sequential processing of multiple entities instead of batch processing.

**Call Count**: No LLM calls, but sequential processing bottleneck

### 6. Google Places Enrichment - Sequential Entity Processing

**Location**: `de_onderbuik/enrichment/providers.py:372-401`

**Code Snippet**:

```python
def enrich_entities(self, entities: List[EntityData], config: EnrichmentConfig, poster_text: str = "", vision_context: str = "") -> Dict[str, Any]:
    for entity in venue_entities[:config.places_search_limit]:
        try:
            places = self.extractor.search_places(
                entity.name,
                max_results=config.max_places
            )

            if places:
                # Validate each place for relevance
                validated_places = self._validate_places_relevance(
                    places, poster_text, vision_context, entity.name
                )
```

**Problem**: Processes each venue entity sequentially, and for each entity makes multiple LLM calls for venue validation (see point #2).

**Impact**: Sequential processing + multiple LLM calls per entity = significant bottleneck.

**Call Count**: 1 Google Places API call + multiple LLM calls per entity

## Summary of LLM Call Sources

| Component              | Location                   | LLM Calls per Entity | Sequential Processing |
| ---------------------- | -------------------------- | -------------------- | --------------------- |
| Entity Classification  | `entity_extraction.py:577` | 1                    | Yes                   |
| Venue Validation       | `venue_validator.py:224`   | 1 per place          | Yes                   |
| Content Filtering      | `firecrawl_scraper.py:580` | 1 per URL            | Yes                   |
| Places Validation Loop | `providers.py:427`         | 1 per place          | Yes                   |

## Total LLM Call Count Analysis

For a typical poster with:

- 10 entities extracted
- 5 places per entity for validation
- 3 URLs scraped

**Total LLM Calls**: 10 (entity classification) + 50 (venue validation) + 3 (content filtering) = **63 LLM calls**

This explains the 2.5-minute execution time - each LLM call takes ~2-3 seconds, resulting in 63 × 2.5 = 157.5 seconds total, which aligns with the observed performance.
