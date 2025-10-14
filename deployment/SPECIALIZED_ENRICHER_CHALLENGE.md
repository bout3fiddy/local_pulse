# Specialized Enricher Challenge - Summary & Next Steps

## What We Built Today

### ✅ Successfully Implemented

1. **Generic Specialized Enricher Framework**

   - `apps/de_onderbuik/enrichment/specialized_enrichers.py`
   - Abstract base class for domain-specific enrichers
   - No hardcoded genres in main codebase
   - Easily extensible (jazz, classical, electronic, etc.)

2. **Metal Archives Integration**

   - `apps/de_onderbuik/extractors/metal_archives_extractor.py`
   - API wrapper for Encyclopaedia Metallum
   - Band search and genre extraction

3. **Spotify Provider Improvements**

   - Context-aware search queries using specialized enricher hints
   - Similarity-based matching (replaces broken popularity > 50 fallback)
   - Genre validation (rejects non-metal artists for metal events)

4. **Test Scripts**
   - Diagnostic scripts proving the approach works
   - ORTEGA: Found correct doom/sludge band when using "ORTEGA sludge" query
   - FARER: Correctly rejects FARR (no genres) when validating against metal expectation

### ✅ Proven Results (Local Testing)

**ORTEGA:**

- Query: "ORTEGA doom sludge" (from Metal Archives genre)
- Result: Ortega (Spotify ID: 4YEiTaXpzimb78X1iJ1xHQ)
- Genres: sludge metal, stoner metal, doom metal
- Score: 1.30 (similarity 1.00 + genre 0.30)
- Status: **PERFECT MATCH** ✅

**FARER:**

- Query: "FARER doom"
- Result: FARR (similarity 0.89 but NO genres)
- Validation: REJECTED (no metal genres)
- Status: **Wrong match prevented** ✅

---

## ❌ The Challenge

### Problem: Two Enrichment Sources

The enrichment system has TWO sources that create entity descriptions:

1. **SpotifyEnrichmentProvider**

   - ✅ NOW uses specialized enrichers
   - ✅ Similarity-based matching works
   - ✅ Genre validation works
   - Returns: Spotify URL + top tracks

2. **GoogleCSESocialMediaEnrichmentProvider**
   - ❌ NOT using validation yet
   - Creates the `description` field
   - Returns: Social media links + descriptions
   - **This is where "watch brand" and "food brand" come from**

### Current State in Production

**Spotify Provider:**

```python
SpotifyEnrichmentProvider(
    spotify_extractor,
    specialized_enrichers=[metal_enricher]  # ✅ Has enrichers
)
# Result: Better Spotify URLs (when Metal Archives works)
```

**Google CSE Provider:**

```python
GoogleCSESocialMediaEnrichmentProvider(
    google_cse_extractor,
    specialized_enrichers=[metal_enricher]  # ✅ Has enrichers
)
# But: No validation logic implemented yet
# Result: Still returns watch brand/food brand descriptions
```

### Why It's Not Working Yet

1. **Metal Archives API Blocked (403 Forbidden)**

   - Needs better User-Agent or access method
   - Without Metal Archives data, no specialized validation happens
   - Falls back to generic search

2. **GoogleCSE Validation Not Implemented**

   - We added `specialized_enrichers` parameter
   - But the nested function structure makes it complex
   - Need to properly pass `self` to nested `enrich_single_entity()` function
   - Attempted fixes had indentation errors

3. **Parallel Execution Complexity**
   - GoogleCSE uses ThreadPoolExecutor with nested functions
   - `self` not accessible in nested function scope
   - Tried `parent_self = self` but caused other issues

---

## What Works vs What Doesn't

### ✅ Works Perfectly (Local Testing)

```python
# Simulated Metal Archives data
ma_data = {'name': 'Ortega', 'genre': 'Doom/Sludge Metal'}
hints = {'genre_keywords': ['doom', 'sludge']}

# Context-aware Spotify search
query = "ORTEGA doom sludge"
results = spotify.search(query)

# Similarity matching
best = find_best_match(results, specialized_data=ma_data)
# Returns: Ortega with doom/sludge genres ✅

# Validation
is_valid, reason = validate_cse_result(
    {'description': 'Ortega food brand'},
    ma_data,
    enricher
)
# Returns: False, "non-musical entity" ✅
```

### ❌ Doesn't Work in Production

1. **Metal Archives blocked** → No specialized data
2. **GoogleCSE validation not wired up** → Descriptions still wrong
3. **Nested function scope issues** → Can't access `self._validate_*()`

---

## Next Steps (When We Resume)

### Option 1: Fix Metal Archives Access (Recommended)

**Problem:** 403 Forbidden when accessing Metal Archives API

**Solutions:**

1. **Better User-Agent rotation**

   ```python
   HEADERS = [
       {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)...'},
       {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)...'},
       # Rotate through multiple
   ]
   ```

2. **Use Selenium/Playwright for scraping** (heavier but reliable)
3. **Pre-cache Metal Archives data** (one-time scrape, store in DB)

   ```sql
   CREATE TABLE metal_archives_cache (
       band_name TEXT PRIMARY KEY,
       genre TEXT,
       country TEXT,
       fetched_at TIMESTAMP
   );
   ```

4. **Use alternative metal database** (if Metal Archives continues blocking)

### Option 2: Refactor GoogleCSE to Support Validation

**Problem:** Nested function can't access `self` methods

**Solutions:**

1. **Pass validation function as parameter**

   ```python
   def enrich_single_entity(entity, validator_func):
       ...
       if not validator_func(entity_data):
           return entity_name, None
   ```

2. **Make it a class method instead of nested function**

   ```python
   def _enrich_single_entity_thread_safe(self, entity, event_context):
       # Now can access self._validate_*()
       ...

   # In enrich_entities:
   futures = {
       executor.submit(self._enrich_single_entity_thread_safe, e, ctx): e
       for e in entities
   }
   ```

3. **Extract validation to separate utility function**
   ```python
   def validate_musical_entity(description, is_metal_event):
       # Standalone function, no self needed
       ...
   ```

### Option 3: Simpler Approach - Add Negative Keywords to Search

**Instead of validation after search, prevent bad results in search:**

```python
# In _create_enrichment_query for musical entities at music events:
query = f"{entity_name} {entity_type}"

# Add negative keywords
if is_musical and is_music_event:
    query += " -watch -watches -food -restaurant -actress"

# Result: Google won't return watch/food brands
```

Pros: Simpler, no validation needed
Cons: Less precise than specialized database validation

---

## What We Learned

### Key Insights

1. **Multiple artists with same name are common**

   - 3 different "Ortega" on Spotify
   - Generic search picks wrong one

2. **Popularity-based fallback is fundamentally broken**

   - Systematically ignores underground artists
   - Picks any popular artist regardless of relevance

3. **Context is critical**

   - "ORTEGA" → Egyptian hip-hop ❌
   - "ORTEGA sludge" → Doom metal ✅

4. **Specialized databases are valuable**

   - Metal Archives has precise genre classification
   - Provides validation even for obscure bands
   - But API access is challenging

5. **Validation needs to be comprehensive**
   - Not just Spotify URLs
   - Also descriptions from Google CSE
   - Both sources need alignment

### Architecture Learnings

✅ **Good:**

- Generic enricher protocol works well
- Self-activation based on vision context
- Similarity-based matching is effective
- No hardcoded genres needed

❌ **Challenges:**

- Metal Archives blocking automated access
- Nested function scoping issues
- Multiple enrichment sources need coordination
- Validation needs to be thread-safe for parallel processing

---

## Recommended Path Forward

### Phase 1: Get Metal Archives Working (Priority 1)

Without Metal Archives data, the whole system falls back to generic search.

**Best approach:** Pre-cache Metal Archives data

- One-time scrape of common metal bands
- Store in PostgreSQL table
- Update periodically (monthly)
- No API calls during enrichment

### Phase 2: Add Search Query Improvements (Quick Win)

Even without validation, better queries help:

- Add negative keywords for musicians: `-watch -food -actress`
- Use entity type in query: "ORTEGA band"
- Already implemented context extraction from vision

### Phase 3: Implement Full Validation (Complex)

Refactor GoogleCSE to support validation:

- Extract nested function to class method
- Add validation before returning results
- Handle None results in parallel processing

---

## Files Changed Today

### New Files

- `apps/de_onderbuik/enrichment/specialized_enrichers.py` (303 lines)
- `apps/de_onderbuik/extractors/metal_archives_extractor.py` (186 lines)
- `scripts/diagnose_farer_enrichment.py`
- `scripts/explain_context_tradeoffs.py`
- `scripts/explain_similarity_matching.py`
- `scripts/test_*.py` (multiple test scripts)

### Modified Files

- `apps/de_onderbuik/enrichment/providers.py` (+200 lines)
- `apps/de_onderbuik/enrichment/__init__.py` (+12 lines)
- `apps/de_onderbuik/scrapers/extract.py` (+15 lines)
- `docs/PRODUCTION_ARCHITECTURE.md` (+63 lines)

### Deployment

- Docker image built and pushed (4 times)
- Cloud Run deployed (6 revisions)
- Latest working revision: `enrichment-worker-00015-cpb`

---

## Bottom Line

**What works:**

- ✅ Spotify similarity matching and genre validation
- ✅ Generic enricher architecture
- ✅ Local testing proves the concept

**What doesn't work yet:**

- ❌ Metal Archives API access (403 blocked)
- ❌ GoogleCSE validation not wired up
- ❌ Still getting watch/food brands in production

**To fix:**

1. Solve Metal Archives access OR pre-cache data
2. Refactor GoogleCSE for validation support
3. Test end-to-end in production

**Estimated time to complete:** 2-3 hours when fresh

---

## For Tomorrow

Pick ONE approach:

**A. Quick Fix (30 min):**

- Add negative keywords to GoogleCSE queries
- Test if it prevents watch/food brands
- Ship even if not perfect

**B. Complete Solution (2-3 hours):**

- Pre-cache Metal Archives data in PostgreSQL
- Refactor GoogleCSE for proper validation
- Test thoroughly

**C. Alternative (1 hour):**

- Find different metal database with better API
- Or scrape Metal Archives once, store locally

Rest well! We made good progress on the architecture even if production deployment needs more work.
