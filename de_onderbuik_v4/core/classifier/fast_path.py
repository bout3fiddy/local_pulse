"""
Fast Path Classifier - Routes queries BEFORE any LLM processing.

Purpose: Achieve <5ms pattern-based routing for 90% of queries
Critical Components:
  - RegexPatternMatcher: Compiled patterns for instant matching
  - ClassificationResult: Standardized routing decision
  - GreetingResponder: Zero-cost instant responses

Navigation Guide:
  1. PROMPTS section: Classification rules and patterns
  2. CONTRACTS section: Public interfaces
  3. IMPLEMENTATION section: Pattern matching logic

Design Decisions:
  - Regex over ML: Predictable <5ms latency vs variable 50-500ms
  - English-only patterns: Assumes translation layer handles other languages
  - Compiled patterns: One-time compilation cost for repeated speed

Dependencies:
  - None (intentionally dependency-free for reliability)

Example Usage:
  classifier = FastPathClassifier()
  result = classifier.classify("events tonight in utrecht")
  # Returns: ClassificationResult(type=SIMPLE, confidence=0.95)
"""

import re
from enum import Enum
from dataclasses import dataclass
from typing import Optional, Dict, Any, List
import logging

logger = logging.getLogger(__name__)

# =======================
# CLASSIFICATION RULES
# =======================

CLASSIFICATION_RULES = """
Query Classification Rules (in priority order):

1. GREETING (Instant response, no DB):
   - Simple greetings: hello, hi, hey, good morning/evening
   - Bot queries: who are you, what can you do, help
   - Thanks: thank you, thanks, cheers

2. SIMPLE (Direct DB lookup):
   - Date/time queries: tonight, today, tomorrow, this weekend
   - Location queries: in Utrecht, at Paradiso, near me
   - Price queries: free events, under €20
   - Simple combinations: jazz tonight, concerts tomorrow

3. COMPLEX (Requires AI):
   - Semantic queries: good vibes, interesting people
   - Multi-criteria: jazz or blues this weekend under €30
   - Recommendations: something like last week's event
   - Abstract: cultural events with artistic merit
"""

# =======================
# CONTRACTS
# =======================

class QueryType(Enum):
    """Types of queries the system handles."""
    GREETING = "greeting"      # Instant response, no processing
    SIMPLE = "simple"          # Pattern-based, direct DB query
    COMPLEX = "complex"        # Requires semantic understanding

@dataclass
class ClassificationResult:
    """Result of fast path classification."""
    query_type: QueryType
    confidence: float
    extracted_params: Dict[str, Any]
    instant_response: Optional[str] = None
    processing_time_ms: float = 0.0

# =======================
# IMPLEMENTATION
# =======================

class FastPathClassifier:
    """
    Ultra-fast query classifier achieving <5ms decisions.

    This is the FIRST component that sees user queries and makes
    routing decisions WITHOUT any AI or external dependencies.
    """

    def __init__(self):
        # Compile patterns once at startup
        self.greeting_patterns = [
            re.compile(r'^(hello|hi|hey|good\s+(morning|evening|afternoon))[\s!]*$', re.IGNORECASE),
            re.compile(r'^(who|what)\s+are\s+you\??$', re.IGNORECASE),
            re.compile(r'^help\s*\??$', re.IGNORECASE),
            re.compile(r'^(thank\s*you|thanks|cheers)[\s!]*$', re.IGNORECASE)
        ]

        self.simple_patterns = {
            'date': [
                re.compile(r'\b(tonight|today|tomorrow|this\s+weekend)\b', re.IGNORECASE),
                re.compile(r'\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b', re.IGNORECASE)
            ],
            'location': [
                re.compile(r'\b(in|at|near)\s+([A-Z][a-zA-Z\s]+)', re.IGNORECASE),
                re.compile(r'\b(utrecht|amsterdam|rotterdam|den\s+haag)\b', re.IGNORECASE)
            ],
            'price': [
                re.compile(r'\b(free|gratis)\b', re.IGNORECASE),
                re.compile(r'(under|below|less\s+than|<)\s*[€$]\s*(\d+)', re.IGNORECASE)
            ]
        }

        self.complex_indicators = [
            re.compile(r'\b(vibe|atmosphere|feeling|mood)\b', re.IGNORECASE),
            re.compile(r'\b(recommend|suggest|similar|like)\b', re.IGNORECASE),
            re.compile(r'\b(interesting|cool|unique|special)\b', re.IGNORECASE)
        ]

    def classify(self, query: str) -> ClassificationResult:
        """Classify query in <5ms using compiled patterns."""
        import time
        start = time.perf_counter()

        # Check greetings first (most likely to short-circuit)
        for pattern in self.greeting_patterns:
            if pattern.match(query.strip()):
                return ClassificationResult(
                    query_type=QueryType.GREETING,
                    confidence=1.0,
                    extracted_params={},
                    instant_response=self._get_greeting_response(query),
                    processing_time_ms=(time.perf_counter() - start) * 1000
                )

        # Check for complex indicators
        for pattern in self.complex_indicators:
            if pattern.search(query):
                return ClassificationResult(
                    query_type=QueryType.COMPLEX,
                    confidence=0.8,
                    extracted_params={},
                    processing_time_ms=(time.perf_counter() - start) * 1000
                )

        # Try simple pattern extraction
        params = self._extract_simple_params(query)
        if params:
            return ClassificationResult(
                query_type=QueryType.SIMPLE,
                confidence=0.9,
                extracted_params=params,
                processing_time_ms=(time.perf_counter() - start) * 1000
            )

        # Default to complex
        return ClassificationResult(
            query_type=QueryType.COMPLEX,
            confidence=0.5,
            extracted_params={},
            processing_time_ms=(time.perf_counter() - start) * 1000
        )

    def _get_greeting_response(self, query: str) -> str:
        """Get appropriate greeting response."""
        query_lower = query.lower()
        if 'thank' in query_lower:
            return "You're welcome! Enjoy the event!"
        elif 'who' in query_lower or 'what' in query_lower:
            return "I'm De Onderbuik, your guide to local events."
        elif 'help' in query_lower:
            return "I can help you find events! Try 'events tonight' or 'jazz this weekend'."
        else:
            return "Hello! What events are you looking for?"

    def _extract_simple_params(self, query: str) -> Optional[Dict[str, Any]]:
        """Extract parameters from simple queries."""
        params = {}

        # Extract dates
        for pattern in self.simple_patterns['date']:
            if match := pattern.search(query):
                params['date'] = match.group(0)
                break

        # Extract locations
        for pattern in self.simple_patterns['location']:
            if match := pattern.search(query):
                params['location'] = match.group(2) if match.lastindex >= 2 else match.group(0)
                break

        # Extract prices
        for pattern in self.simple_patterns['price']:
            if match := pattern.search(query):
                if 'free' in match.group(0).lower() or 'gratis' in match.group(0).lower():
                    params['max_price'] = 0
                elif match.lastindex >= 2:
                    params['max_price'] = float(match.group(2))
                break

        return params if params else None
