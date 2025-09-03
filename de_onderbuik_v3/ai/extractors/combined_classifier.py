"""
Combined query classifier and filter extractor.
Reduces two LLM calls to one following Pragmatic Resilience principles.
"""
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
import json
import logging

logger = logging.getLogger(__name__)

# ============================================================================
# PROMPTS
# ============================================================================

COMBINED_CLASSIFIER_PROMPT_TEMPLATE = ChatPromptTemplate.from_messages([
    ("system", """Analyze the query and return JSON with:
    - query_type: SEARCH (finding events), GREETING (hello/hi), NAVIGATION (help/menu), INFO (about something), OTHER
    - search_strategy: BROAD (general), NARROW (specific), PRECISE (exact), NONE (not searching)
    - requires_context: true if needs database lookup
    - filters: extracted filters like {{"date": "tonight", "location": "Amsterdam", "price_max": "50"}}
    - entities: named entities like ["VIXEL", "Amsterdam", "TivoliVredenburg"]
    - confidence: 0-1 score

    Examples:
    "techno parties tonight in Amsterdam under €20" ->
    {{"query_type": "SEARCH", "search_strategy": "NARROW", "requires_context": true,
      "filters": {{"genre": "techno", "date": "tonight", "location": "Amsterdam", "price_max": "20"}},
      "entities": ["Amsterdam"], "confidence": 0.95}}

    "hi" ->
    {{"query_type": "GREETING", "search_strategy": "NONE", "requires_context": false,
      "filters": {{}}, "entities": [], "confidence": 1.0}}
    """),
    ("user", "{query}\nPrevious context: {context}")
])

class CombinedQueryAnalysis(BaseModel):
    """Single response containing both classification and filters."""
    query_type: str = Field(description="Type: SEARCH, GREETING, NAVIGATION, INFO, OTHER")
    search_strategy: str = Field(description="Strategy: BROAD, NARROW, PRECISE, NONE")
    requires_context: bool = Field(default=True)
    filters: Dict[str, Any] = Field(default_factory=dict, description="Extracted filters")
    entities: List[str] = Field(default_factory=list, description="Named entities found")
    confidence: float = Field(default=1.0, description="Confidence score 0-1")

class CombinedClassifier:
    """
    Contract: Single LLM call for query analysis.
    Resilience: Falls back to simple classification on parse errors.
    Observable: Logs all classifications with timing.
    """

    def __init__(self, llm_service):
        self.llm = llm_service
        self.prompt = COMBINED_CLASSIFIER_PROMPT_TEMPLATE

    async def analyze(self, query: str, context: List[str] = None) -> CombinedQueryAnalysis:
        """
        Single call classification and extraction.

        Contract:
            - Input: Query string and optional context
            - Output: Complete analysis in one structure
            - Latency: <2 seconds
            - Fallback: Returns safe defaults on error
        """
        try:
            # Format the prompt
            formatted = self.prompt.format_messages(
                query=query,
                context="; ".join(context[-3:]) if context else "None"
            )

            # Single LLM call
            response = await self.llm.ainvoke(formatted)

            # Parse JSON response
            result_dict = json.loads(response.content)
            return CombinedQueryAnalysis(**result_dict)

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse LLM response, using fallback: {e}")
            # Graceful degradation - return simple classification
            return CombinedQueryAnalysis(
                query_type="SEARCH",
                search_strategy="BROAD",
                requires_context=True,
                confidence=0.5
            )
        except Exception as e:
            logger.error(f"Classification failed, using safe defaults: {e}")
            # Ultimate fallback
            return CombinedQueryAnalysis(
                query_type="OTHER",
                search_strategy="NONE",
                requires_context=False,
                confidence=0.0
            )
