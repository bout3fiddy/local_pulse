# Recipe: Unified Extractor Implementation

## Overview

Build a single, consistent extraction pipeline that handles all text/image content extraction across the system. This replaces duplicate extraction logic scattered throughout the codebase.

## Location

Create file: `de_onderbuik_v4/core/extraction/unified.py`

## Contract to Implement

Reference: `de_onderbuik_v4/core/contracts/extraction.py`

## Architecture Context

The Unified Extractor is the single source of truth for extracting event information from any content (text, images, posters). It provides three extraction modes:

- **Pattern** ($0): Fast regex-based extraction for structured data
- **Hybrid** ($0.001): Pattern + LLM for better accuracy
- **Full** ($0.005): Complete extraction with narrative generation

## Implementation Instructions

### Step 1: File Structure and Documentation Header

```python
"""
Unified Extractor - Single Source of Event Data Extraction

Purpose:
    Provides consistent extraction across all entry points (API, ingestion, chat).
    Handles text and image content with three-tier extraction strategy.

Critical Components:
    - UnifiedExtractor: Main orchestrator for extraction operations
    - PatternExtractor: Zero-cost regex-based extraction
    - StructuredExtractor: LangExtract wrapper for schema validation
    - NarrativeGenerator: Context-aware description generation

Navigation Guide:
    1. Start with extract() method for main flow
    2. Pattern extraction in _extract_patterns() (lines 50-150)
    3. LLM extraction in _extract_structured() (lines 151-250)
    4. Narrative generation in _generate_narrative() (lines 251-350)

Design Decisions:
    - Pattern-first approach: Always try free extraction before paid
    - Mode auto-detection based on content complexity and length
    - Graceful degradation: Falls back to simpler modes on failure
    - Trade-off: Speed vs accuracy - patterns are 100x faster but 70% accurate

Dependencies:
    - Used by: api/critical_path.py, api/stateless_api.py, workers/extraction.py
    - Depends on: langextract, OpenRouter API, core.contracts.extraction
    - External: OpenRouter (Gemini 2.5 Flash) for structured extraction ($0.001/call avg)

Example Usage:
    extractor = UnifiedExtractor()
    result = await extractor.extract(
        content="Jazz Night at Paradiso, March 22, 21:00, €25",
        mode="auto"  # Will choose 'pattern' for this simple text
    )
    # Returns: ExtractedEvent with all fields populated

Performance Notes:
    - Pattern extraction: <10ms
    - Hybrid extraction: 200-500ms
    - Full extraction: 800-1500ms
    - Memory: ~50MB for pattern cache, ~5MB per extraction
"""
```

### Step 2: Core Implementation Structure

```python
# IMPORTS AND CONSTANTS
from typing import Optional, Dict, List, Literal
from datetime import datetime
import re
import logging
from dataclasses import dataclass, field

import aiohttp
import json
from core.contracts.extraction import (
    ExtractedEvent,
    ExtractionMode,
    ExtractionResult,
    ExtractionConfidence
)
from core.observability.structured_logger import get_logger
from core.resilience.circuit_breaker import CircuitBreaker

# ============================================================================
# EXTRACTION PATTERNS - Core regex patterns for zero-cost extraction
# ============================================================================

DATE_PATTERNS = {
    'explicit': [
        r'(\d{1,2})[\s\-/](\w{3,9})[\s\-/](\d{2,4})',  # 22 March 2024
        r'(\d{4})[\-/](\d{1,2})[\-/](\d{1,2})',        # 2024-03-22
        # Add 20+ more patterns
    ],
    'relative': [
        r'(tonight|tomorrow|this\s+weekend)',
        r'(next|this|coming)\s+(monday|tuesday|...)',
        # Add relative date patterns
    ]
}

PRICE_PATTERNS = [
    r'[€$£]\s?(\d+(?:\.\d{2})?)',           # €25, $30.50
    r'(\d+(?:\.\d{2})?)\s?(?:euro|dollar)',  # 25 euro
    # Add more currency patterns
]

VENUE_PATTERNS = [
    r'(?:at|@|venue:|location:)\s+([A-Z][^,\n]+)',
    r'(?:in|at)\s+(?:the\s+)?([A-Z][^,\n]+(?:hall|theatre|club))',
    # Add venue detection patterns
]

# ============================================================================
# MAIN IMPLEMENTATION
# ============================================================================

class UnifiedExtractor:
    """Single extraction pipeline for all content types."""

    def __init__(self):
        self.logger = get_logger(__name__)
        self.pattern_extractor = PatternExtractor()
        self.api_key = os.environ.get('OPENROUTER_API_KEY')
        self.base_url = "https://openrouter.ai/api/v1/chat/completions"
        self.narrative_generator = NarrativeGenerator()
        self.circuit = CircuitBreaker(failure_threshold=5, timeout=30)
```

### Step 3: Key Methods to Implement

```python
async def extract(self,
                 content: str,
                 mode: Literal["auto", "pattern", "hybrid", "full"] = "auto",
                 image_url: Optional[str] = None) -> ExtractedEvent:
    """
    Main extraction entry point.

    @param content: Text content to extract from
    @param mode: Extraction strategy to use
    @param image_url: Optional image URL if content is from OCR
    @return: Extracted event data with confidence scores
    """
    # Implementation flow:
    # 1. Determine mode if auto
    # 2. Always run pattern extraction first (free)
    # 3. If hybrid/full, run OpenRouter extraction
    # 4. Merge results intelligently
    # 5. Generate narrative if full mode
    # 6. Return with confidence scores

def _determine_mode(self, content: str) -> ExtractionMode:
    """
    Auto-select extraction mode based on content.

    Decision tree:
    - Length < 100 chars: pattern
    - Has structured markers (dates, prices): pattern
    - Complex narrative text: hybrid
    - Poster with multiple events: full
    """
    # Implementation here

def _extract_patterns(self, content: str) -> Dict:
    """
    Zero-cost pattern extraction.

    Returns dict with:
    - dates: List of found dates
    - prices: List of prices with currencies
    - venues: Potential venue names
    - times: Event times
    - artists: Performer names (if detectable)
    """
    # Implementation here

async def _extract_structured(self, content: str, schema: type[BaseModel]) -> ExtractedEvent:
    """
    LLM-based structured extraction with OpenRouter API.

    Uses OpenRouter with Gemini 2.0 Flash for cost-effective extraction.
    Includes circuit breaker for resilience.
    """
    async with aiohttp.ClientSession() as session:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": "google/gemini-2.0-flash-latest",
            "messages": [
                {"role": "system", "content": f"Extract event information. Schema: {schema.schema_json()}"},
                {"role": "user", "content": content}
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"}
        }

        async with session.post(self.base_url, headers=headers, json=payload) as response:
            result = await response.json()
            extracted_data = json.loads(result['choices'][0]['message']['content'])
            return schema(**extracted_data)

def _merge_results(self,
                   pattern_result: Dict,
                   structured_result: Optional[ExtractedEvent]) -> ExtractedEvent:
    """
    Intelligent merging of extraction results.

    Priority order:
    1. High-confidence structured data
    2. Pattern matches with validation
    3. Structured data fallbacks
    """
    # Smart merging logic

async def _generate_narrative(self, event: ExtractedEvent) -> str:
    """
    Generate searchable narrative description.

    Creates 150-200 word description optimized for:
    - Semantic search
    - User readability
    - SEO keywords
    """
    # Narrative generation
```

### Step 4: Pattern Extractor Class

```python
class PatternExtractor:
    """High-performance regex-based extraction."""

    def __init__(self):
        # Pre-compile all patterns for performance
        self.date_patterns = self._compile_date_patterns()
        self.price_patterns = self._compile_price_patterns()
        self.venue_patterns = self._compile_venue_patterns()

    def extract(self, text: str) -> Dict:
        """
        Extract all patterns from text.

        Returns confidence scores for each extraction.
        """
        # Parallel pattern matching
        # Return structured dict with confidence
```

### Step 5: Error Handling and Resilience

```python
class ExtractionError(Exception):
    """Base exception for extraction failures."""
    pass

class PatternExtractionError(ExtractionError):
    """Failed to extract using patterns."""
    pass

class LLMExtractionError(ExtractionError):
    """LLM extraction failed or timed out."""
    pass

# In UnifiedExtractor methods:
try:
    # Extraction logic
except LLMExtractionError as e:
    self.logger.warning(
        "LLM extraction failed, falling back to patterns",
        extra={"error": str(e), "content_length": len(content)}
    )
    # Fallback logic
```

### Step 6: Performance Optimizations

```python
# 1. Pattern caching
from functools import lru_cache

@lru_cache(maxsize=1000)
def cached_pattern_extract(text_hash: str) -> Dict:
    # Cache pattern extraction results
    pass

# 2. Async parallel extraction
async def parallel_extract(self, contents: List[str]) -> List[ExtractedEvent]:
    """Batch extraction for multiple contents."""
    tasks = [self.extract(content) for content in contents]
    return await asyncio.gather(*tasks)

# 3. Memory management
def clear_caches(self):
    """Clear pattern caches when memory pressure."""
    cached_pattern_extract.cache_clear()
```

### Step 7: Testing Requirements

Create comprehensive tests in `tests/unit/test_unified_extractor.py`:

```python
"""
Test Coverage Requirements:
1. Pattern extraction accuracy (>80% on test dataset)
2. Mode auto-detection logic
3. Fallback behavior on LLM failure
4. Performance benchmarks (pattern < 10ms)
5. Memory usage under load
6. Circuit breaker activation
7. Narrative generation quality
"""

# Test examples:
def test_pattern_extraction_simple():
    """Test basic pattern extraction."""

def test_mode_detection():
    """Test automatic mode selection."""

def test_llm_fallback():
    """Test graceful degradation."""

def test_extraction_performance():
    """Ensure pattern extraction < 10ms."""
```

### Step 8: Integration Points

```python
# 1. Update api/critical_path.py to use UnifiedExtractor
# Replace current extraction logic with:
from core.extraction.unified import UnifiedExtractor

extractor = UnifiedExtractor()
result = await extractor.extract(query, mode="pattern")  # Fast path

# 2. Update api/stateless_api.py
# Use for complex queries:
result = await extractor.extract(query, mode="hybrid")

# 3. Create worker integration (for next recipe)
# Workers will use full extraction:
result = await extractor.extract(poster_text, mode="full")
```

## Validation Checklist

- [ ] File is under 300 lines (excluding docs/tests)
- [ ] Comprehensive header documentation
- [ ] All methods have Epytext docstrings
- [ ] Type hints on all functions
- [ ] Rich logging with structured data
- [ ] Circuit breaker for external calls
- [ ] Graceful degradation on failures
- [ ] Pattern-first extraction (cost optimization)
- [ ] Tests cover >80% of code
- [ ] Performance metrics logged

## Expected Outcomes

1. **Single extraction point** for entire system
2. **Cost reduction**: 70% of extractions use free patterns
3. **Performance**: <10ms for pattern, <500ms for hybrid
4. **Reliability**: Circuit breaker prevents cascade failures
5. **Consistency**: Same extraction logic everywhere

## Common Pitfalls to Avoid

1. **Don't create separate extractors** for different entry points
2. **Don't skip pattern extraction** - always try free method first
3. **Don't forget confidence scores** - crucial for ranking
4. **Don't make synchronous LLM calls** - always use async
5. **Don't ignore memory management** - cache with limits

## Dependencies to Install

```python
# Add to pyproject.toml:
aiohttp = "^3.9.0"      # For OpenRouter API calls
pydantic = "^2.0.0"     # For schema validation
openai = "^1.0.0"       # For embeddings only (not used in extractor)
```

## Next Steps

After implementing UnifiedExtractor:

1. Integrate with existing endpoints
2. Build worker pool to use extractor (Recipe 003)
3. Create ingestion endpoint (Recipe 004)
4. Monitor extraction success rates
5. Tune patterns based on real data

---

_"Extract once, use everywhere."_
