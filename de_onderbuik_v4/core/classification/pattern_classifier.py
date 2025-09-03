"""
Pattern-Based Query Classifier - Zero External Dependencies

Purpose:
    Implement fast pattern-based classification that handles 80% of queries
    without any external API calls, achieving microsecond latency.

Critical Components:
    - PatternClassifier: Main classification implementation
    - Pattern definitions for greetings, dates, locations, prices
    - Cache key generation for deterministic caching

Navigation Guide:
    1. __init__: Pattern compilation and setup
    2. classify(): Main entry point for classification
    3. _extract_*(): Individual extraction methods
    4. _generate_cache_key(): Deterministic key generation

Design Decisions:
    - Pre-compile all patterns at initialization for speed
    - Use simple regex patterns over complex NLP for reliability
    - Return COMPLEX_SEMANTIC for unrecognized patterns (safe default)
    - All extractors return normalized data (dates as ISO, cities capitalized)

Dependencies:
    - Used by: API layer, critical path
    - Depends on: core.contracts.classification

Example Usage:
    from datetime import datetime
    classifier = PatternClassifier()
    result = classifier.classify("tonight in Utrecht")
    # result.complexity == QueryComplexity.SIMPLE_STRUCTURED
    # result.extracted_params == {'date': datetime.now().strftime('%Y-%m-%d'), 'city': 'Utrecht'}
"""

import re
import hashlib
import logging
from typing import Dict, Any, List
from datetime import datetime, timedelta

from core.contracts.classification import (
    QueryClassifier, ClassificationResult, QueryComplexity
)

# Structured logging setup
logger = logging.getLogger(__name__)


class PatternClassifier(QueryClassifier):
    """
    Fast pattern-based classifier with zero external dependencies.
    This is the cost-optimization cornerstone of the system.

    Performance characteristics:
    - Microsecond latency for pattern matching
    - Zero external API calls
    - 100% availability (no external dependencies)
    """

    def __init__(self):
        """Initialize patterns and compile for performance."""

        logger.info("Initializing PatternClassifier")

        # Greeting patterns - no database needed
        self.greeting_patterns = [
            r'^(hi|hello|hey|yo|sup|howdy)$',
            r'^(hi|hello|hey)\s+(there|everyone)$',
            r'^good\s+(morning|afternoon|evening)$',
            r'^how\s+are\s+you\??$',
            r'^what\s*\'?s\s+up\??$'
        ]

        # Simple structured patterns - Firestore only
        self.simple_patterns = [
            # Date + location: "tonight in Utrecht"
            {
                'pattern': r'(tonight|today|tomorrow|this weekend)\s+(?:in|at)\s+(\w+)',
                'extractor': self._extract_date_location,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            },

            # Price filter: "events under €30"
            {
                'pattern': r'events?\s+(?:under|below|less than)\s+[€$]?(\d+)',
                'extractor': self._extract_price_filter,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            },

            # Free events: "free events tonight"
            {
                'pattern': r'free\s+events?\s*(?:tonight|today|tomorrow)?',
                'extractor': self._extract_free_events,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            },

            # Venue search: "what's on at Paradiso"
            {
                'pattern': r"what'?s\s+(?:on|happening)\s+at\s+([^?]+)",
                'extractor': self._extract_venue_search,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            }
        ]

        # Pre-compile patterns for performance
        self._compiled_greetings = [re.compile(p, re.I) for p in self.greeting_patterns]
        for pattern_def in self.simple_patterns:
            pattern_def['compiled'] = re.compile(pattern_def['pattern'], re.I)

        logger.info(f"Compiled {len(self._compiled_greetings)} greeting patterns")
        logger.info(f"Compiled {len(self.simple_patterns)} simple patterns")

    def classify(self, query: str, correlation_id: str = "") -> ClassificationResult:
        """
        Classify query with microsecond latency.
        No external dependencies, pure pattern matching.

        This method never raises exceptions - always returns valid result.
        """

        logger.debug(f"Classifying query: {query}", extra={"correlation_id": correlation_id})

        query_clean = query.lower().strip().rstrip('!?.')

        # Check greetings first (no database needed)
        for pattern in self._compiled_greetings:
            if pattern.match(query_clean):
                logger.info(f"Classified as greeting", extra={"correlation_id": correlation_id})
                return ClassificationResult(
                    complexity=QueryComplexity.GREETING,
                    extracted_params={},
                    confidence=1.0,
                    cache_key="greeting",
                    requires_pinecone=False,
                    requires_firestore=False,
                    estimated_cost_usd=0.0
                )

        # Try simple patterns
        for pattern_def in self.simple_patterns:
            match = pattern_def['compiled'].search(query_clean)
            if match:
                try:
                    params = pattern_def['extractor'](match)
                    cache_key = self._generate_cache_key(params)

                    logger.info(
                        f"Classified as simple_structured with params: {params}",
                        extra={"correlation_id": correlation_id}
                    )

                    return ClassificationResult(
                        complexity=QueryComplexity.SIMPLE_STRUCTURED,
                        extracted_params=params,
                        confidence=0.95,
                        cache_key=cache_key,
                        requires_pinecone=pattern_def['requires_pinecone'],
                        requires_firestore=pattern_def['requires_firestore'],
                        estimated_cost_usd=pattern_def['estimated_cost']
                    )
                except Exception as e:
                    logger.warning(
                        f"Pattern extraction failed: {e}",
                        extra={"correlation_id": correlation_id}
                    )
                    # Continue to next pattern

        # Default to complex for unrecognized patterns
        logger.info(
            f"Classified as complex_semantic (no pattern match)",
            extra={"correlation_id": correlation_id}
        )

        return ClassificationResult(
            complexity=QueryComplexity.COMPLEX_SEMANTIC,
            extracted_params={'query': query},
            confidence=0.0,
            cache_key=hashlib.md5(query.encode()).hexdigest(),
            requires_pinecone=True,
            requires_firestore=True,
            estimated_cost_usd=0.02  # Both databases + potential LLM
        )

    def _extract_date_location(self, match) -> Dict[str, Any]:
        """Extract date and location from pattern match."""
        date_str = match.group(1)
        location = match.group(2).capitalize()

        return {
            'date': self._parse_relative_date(date_str),
            'city': location,
            'search_type': 'date_location',
            'date_desc': date_str  # For template formatting
        }

    def _extract_price_filter(self, match) -> Dict[str, Any]:
        """Extract price filter from pattern match."""
        max_price = int(match.group(1))

        return {
            'max_price': max_price,
            'search_type': 'price_filter'
        }

    def _extract_free_events(self, match) -> Dict[str, Any]:
        """Extract free events filter."""
        return {
            'price': 0,
            'search_type': 'free_events'
        }

    def _extract_venue_search(self, match) -> Dict[str, Any]:
        """Extract venue search parameters."""
        venue = match.group(1).strip()

        return {
            'venue': venue,
            'search_type': 'venue_search'
        }

    def _parse_relative_date(self, date_str: str) -> str:
        """
        Parse relative date strings to ISO format.

        Examples:
            'tonight' -> today's date in ISO format
            'tomorrow' -> tomorrow's date in ISO format
            'this weekend' -> next Saturday's date in ISO format
        """
        today = datetime.now()

        date_mapping = {
            'today': today,
            'tonight': today,
            'tomorrow': today + timedelta(days=1),
            'this weekend': today + timedelta(days=(5 - today.weekday()) % 7)
        }

        target_date = date_mapping.get(date_str.lower(), today)
        return target_date.strftime('%Y-%m-%d')

    def _generate_cache_key(self, params: Dict[str, Any]) -> str:
        """
        Generate deterministic cache key from parameters.
        Ensures same parameters always produce same key.
        """
        # Sort params for consistent keys
        sorted_params = sorted(params.items())
        param_str = str(sorted_params)
        return hashlib.md5(param_str.encode()).hexdigest()
