"""
Agent implementations for the De Onderbuik system.

Agents are organized into two categories for clarity:

STATIC AGENTS (Rule-based, deterministic):
- Fast, predictable responses
- No LLM dependencies
- Minimal API costs
- Located in: agents/static/

DYNAMIC AGENTS (LLM-powered, AI-based):
- Intelligent, context-aware responses  
- Uses LLMs and AI models
- Higher API costs and latency
- Located in: agents/dynamic/
"""

# Import all static agents
from .static import (
    DataRetrievalAgent,
    QueryBuilderAgent,
    EntityRecognitionAgent,
    EnrichmentQualityAssessmentAgent
)

# Import all dynamic agents
from .dynamic import (
    ImageProcessingAgent,
    EnrichmentOrchestratorAgent,
    SmartEnrichmentOrchestratorAgent,
    LLMResponseFormatterAgent
)

__all__ = [
    # Static agents (rule-based)
    'DataRetrievalAgent',
    'QueryBuilderAgent',
    'EntityRecognitionAgent', 
    'EnrichmentQualityAssessmentAgent',
    
    # Dynamic agents (LLM-powered)
    'ImageProcessingAgent',
    'EnrichmentOrchestratorAgent',
    'SmartEnrichmentOrchestratorAgent',
    'LLMResponseFormatterAgent'
]
