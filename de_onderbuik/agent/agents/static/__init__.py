"""
Static Agents - Rule-based and hardcoded logic agents.

These agents use deterministic algorithms, pattern matching, and rule-based logic
without LLM or AI model dependencies. They provide fast, predictable responses
with minimal API costs.

Static Agents:
- DataRetrievalAgent: Firestore queries and data fetching
- QueryBuilderAgent: Natural language to structured query parsing
- EntityRecognitionAgent: Pattern-based entity extraction
- EnrichmentQualityAssessmentAgent: Rule-based quality scoring
"""

from .data_retrieval import DataRetrievalAgent
from .query_builder import QueryBuilderAgent
from .entity_recognition import EntityRecognitionAgent
from .enrichment_quality_assessment import EnrichmentQualityAssessmentAgent

__all__ = [
    'DataRetrievalAgent',
    'QueryBuilderAgent', 
    'EntityRecognitionAgent',
    'EnrichmentQualityAssessmentAgent'
]
