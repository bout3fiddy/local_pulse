# Search Architecture Migration Guide

## What Changed

The search system has been restructured for better separation of concerns and clarity. This guide helps you migrate existing code to the new structure.

## Import Changes

### Before (Old Structure)
```python
from de_onderbuik.clients.search.tavily_client import TavilyClient
from de_onderbuik.clients.search.enhanced_tavily_client import EnhancedTavilyClient
from de_onderbuik.clients.search.intelligent_query_builder import IntelligentQueryBuilder
from de_onderbuik.clients.search.domain_types import ArtistEnrichment
from de_onderbuik.clients.search.builders import build_artist_enrichment
```

### After (New Structure) 
```python
# Pure API clients
from de_onderbuik.clients.api.tavily_api import TavilyClient

# Domain services  
from de_onderbuik.search.services.enhanced_search_service import EnhancedSearchService
from de_onderbuik.search.services.intelligent_query_builder import IntelligentQueryBuilder

# Domain types and builders
from de_onderbuik.search.core.domain_types import ArtistEnrichment
from de_onderbuik.search.core.builders import build_artist_enrichment
```

## Class Name Changes

| Old Name | New Name | New Location |
|----------|----------|-------------|
| `EnhancedTavilyClient` | `EnhancedSearchService` | `search.services.enhanced_search_service` |
| `TavilyClient` | `TavilyClient` | `clients.api.tavily_api` |
| `IntelligentQueryBuilder` | `IntelligentQueryBuilder` | `search.services.intelligent_query_builder` |

## Code Examples

### Example 1: Basic Search
**Before:**
```python
from de_onderbuik.clients.search import TavilyClient

client = TavilyClient(api_key)
results = await client.search_entity("Artist", "artist")
```

**After:**
```python  
from de_onderbuik.clients.api.tavily_api import TavilyClient

client = TavilyClient(api_key)
results = await client.search_entity("Artist", "artist")
```

### Example 2: Enhanced Search
**Before:**
```python
from de_onderbuik.clients.search import EnhancedTavilyClient

client = EnhancedTavilyClient(tavily_key, llm_client)
enrichment = await client.enrich_artist_comprehensive("Artist")
```

**After:**
```python
from de_onderbuik.search.services.enhanced_search_service import EnhancedSearchService

service = EnhancedSearchService(tavily_key, llm_client)
enrichment = await service.enrich_artist_comprehensive("Artist")
```

### Example 3: Using Builders
**Before:**
```python
from de_onderbuik.clients.search.builders import build_artist_enrichment

enrichment = (build_artist_enrichment("Artist")
              .with_genres("rock", "indie")
              .build())
```

**After:**
```python
from de_onderbuik.search.core.builders import build_artist_enrichment

enrichment = (build_artist_enrichment("Artist")
              .with_genres("rock", "indie") 
              .build())
```

## Backwards Compatibility

**The old imports still work** for now via compatibility aliases in `de_onderbuik.clients.search.__init__.py`:

```python
# This still works but is deprecated
from de_onderbuik.clients.search import EnhancedTavilyClient

# EnhancedTavilyClient is actually EnhancedSearchService
client = EnhancedTavilyClient(api_key, llm_client)
```

## Testing Migration

Run this test to verify your migration:
```python
# Test new imports
from de_onderbuik.clients.api.tavily_api import TavilyClient
from de_onderbuik.search.services.enhanced_search_service import EnhancedSearchService
from de_onderbuik.search.core.domain_types import ArtistEnrichment
from de_onderbuik.search.core.builders import build_artist_enrichment

print("✅ Migration successful!")
```

## Benefits After Migration

1. **Clearer separation**: API clients vs. business services
2. **Better testability**: Mock API clients independently from business logic
3. **Easier extension**: Add new search providers or services clearly
4. **Self-documenting**: File locations indicate their purpose
5. **Reduced coupling**: Domain logic doesn't depend on specific API implementation

## Need Help?

If you encounter issues during migration:
1. Check that all imports use the new paths
2. Update class names (especially `EnhancedTavilyClient` → `EnhancedSearchService`) 
3. Verify backwards compatibility is working if needed
4. Run tests to catch any missed references

The old structure is deprecated but will continue working during the transition period.