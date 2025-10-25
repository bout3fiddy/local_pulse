# Enrichment Strategies

This directory contains YAML-based enrichment strategies for different event types. Each strategy defines how to generate search queries and consolidate results for a specific type of event.

## How It Works

1. **Vision Stage (Stage 2)** detects the `event_type` from the poster
2. **Enrichment Stage (Stage 3)** loads the corresponding strategy YAML file
3. **Query Generation** uses templates and rules from the strategy
4. **Consolidation** uses event-type-specific prompts to filter results

## Available Strategies

- `music.yaml` - Music events (concerts, festivals, bands)
- `activism.yaml` - Activism events (protests, demonstrations, movements)
- `art.yaml` - Art events (exhibitions, galleries, illustration markets)
- `general.yaml` - Fallback for unclear event types

## Adding a New Event Type

To add a new event type (e.g., `sports`):

### 1. Create YAML File

Create `strategies/sports.yaml`:

```yaml
event_type: sports
description: "Sports events, matches, tournaments"

query_generation:
  spotify:
    enabled: false # No Spotify for sports

  google_cse:
    enabled: true
    query_template: "{entity_name} {entity_type} sports team"
    add_location: true
    exclusion_terms:
      - "product"
      - "brand"

  google_places:
    enabled_for_types: ["Venue", "Stadium"]
    query_template: "{entity_name} stadium sports venue"

consolidation:
  prompt: |
    You are consolidating data for a SPORTS entity.

    CRITICAL SPORTS-SPECIFIC RULES:
    1. Focus on team information, league context
    2. Extract team websites and social media
    3. NO Spotify (not music)
    4. Stadium/venue information is important

    CRITICAL: Extract ALL social media platforms from google_cse data:
    1. Look in entity.social_media field
    2. Extract team websites, Twitter, Instagram, YouTube
    3. Include in filtered_data.social_media as: {"platform_name": "full_url"}

  relevance_criteria:
    must_match_domains: ["sports", "team", "league", "athlete"]
    reject_domains: ["product", "brand", "music"]
    min_confidence: 0.6
```

### 2. Update Vision Prompt (Optional)

If needed, update `apps/vision_worker/vision_processor.py` to detect the new event type:

```python
For "event_type": Detect the primary event category based on visual cues:
  * "sports" - Sports matches, team names, stadiums, athletic imagery
```

### 3. Test the Strategy

```bash
# Run with the new event type
python scripts/test_three_stage_pipeline.py images/sports_poster.jpg

# Or override event type for testing
python scripts/run_stage3_enrichment.py --image images/poster.jpg --event-type sports
```

### 4. That's It!

The strategy loader automatically discovers and loads all YAML files in this directory. No code changes needed!

## YAML Schema Reference

### Root Fields

```yaml
event_type: string # Unique identifier (music, activism, art, etc.)
description: string # Human-readable description

query_generation: # Query generation rules
  [provider_name]: # spotify, google_cse, google_places
    enabled: boolean # Enable/disable this provider
    enabled_for_types: # Optional: Only enable for specific entity types
      - "Venue"
      - "Organization"
    query_template: string # Query template with {entity_name}, {entity_type}, {location}
    add_genre_hints: boolean # Add genre_hints from vision (music)
    add_movement_tags: boolean # Add movement_tags from vision (activism)
    add_art_style_tags: boolean # Add art_style_tags from vision (art)
    add_location: boolean # Add location to query
    exclusion_terms: # Terms to exclude from search
      - "term1"
      - "term2"

consolidation: # Consolidation rules
  prompt: | # Multi-line prompt template
    Your consolidation instructions here.
    Event-type-specific rules.

  relevance_criteria: # Optional: Used by future filtering logic
    must_match_domains: ["domain1", "domain2"]
    reject_domains: ["wrong1", "wrong2"]
    min_confidence: 0.5
```

### Available Template Variables

Query templates support these variables:

- `{entity_name}` - Entity name (e.g., "THE BUG CLUB")
- `{entity_type}` - Entity type (e.g., "Musician", "Venue")
- `{location}` - Extracted location (e.g., "Utrecht")

Additional context is added based on flags:

- `add_genre_hints: true` → Adds genre_hints from vision_context
- `add_movement_tags: true` → Adds movement_tags from vision_context
- `add_art_style_tags: true` → Adds art_style_tags from vision_context
- `add_location: true` → Adds location extracted from vision_context
- `exclusion_terms` → Adds `-term` exclusions to query

### Consolidation Prompt

The consolidation prompt receives:

- Strategy-specific prompt (from YAML)
- Poster context (theme, atmosphere, tags)
- Entity information (name, type, confidence)
- Raw enrichment results (Spotify, Google CSE, Google Places)

It must return JSON with:

```json
{
  "is_relevant": true/false,
  "confidence": 0.0-1.0,
  "consolidated_description": "Description text",
  "key_facts": ["fact1", "fact2"],
  "filtered_data": {
    "spotify": {...},
    "social_media": {...},
    "google_places": {...}
  },
  "rejection_reason": "Why rejected (if not relevant)",
  "domain_match": "music|venue|activism|art|wrong_domain"
}
```

## Benefits

1. **Easy to extend**: Add new event type = add new YAML file
2. **Independent iteration**: Fix activism without breaking music
3. **Version control**: Track prompt changes in Git
4. **A/B testing**: Easy to test different strategies
5. **No code changes**: Just edit YAML and reload

## Experimentation

Use the standalone enrichment script to test strategies:

```bash
# Test with different event types
python scripts/run_stage3_enrichment.py \\
    --image images/poster.jpg \\
    --event-type activism

# Compare results
python scripts/run_stage3_enrichment.py \\
    --image images/poster.jpg \\
    --event-type music

# Results saved to outputs/enrichment_experiments/
```

## Debugging

To see which strategy is being used:

```bash
# Check logs for:
# "Loaded strategy: music from music.yaml"
# "Generating queries for ENTITY using 'music' strategy"
# "Consolidating ENTITY using 'music' strategy"
```

The generated queries are also stored in the database:

```sql
SELECT entity_name, enrichment_queries
FROM entities
WHERE poster_id = '<uuid>';
```

## Tips

1. **Social Media Extraction**: Always include explicit instructions to extract ALL social media platforms
2. **Exclusion Terms**: Add terms that cause domain mismatches (e.g., "hair" for band names)
3. **Min Confidence**: Lower for activism/community events (0.5), higher for music/art (0.6)
4. **Test Iteratively**: Use standalone script to test changes without re-running vision
5. **Monitor Logs**: Check which strategy is loaded and what queries are generated
