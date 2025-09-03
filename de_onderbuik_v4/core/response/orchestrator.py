"""
Response Orchestrator - Intelligently generates responses.

Purpose: Select optimal response strategy based on query complexity
Critical Components:
  - TemplateGenerator: Zero-cost template responses
  - HybridGenerator: Template + light LLM enhancement
  - LLMGenerator: Full AI response generation

Navigation Guide:
  1. RESPONSE_TEMPLATES: Pre-defined templates
  2. RESPONSE_PROMPT: LLM generation instructions
  3. CONTRACTS: Public interfaces
  4. IMPLEMENTATION: Generation logic

Design Decisions:
  - Template-first: Use free templates for 60% of queries
  - Cost-aware: Track and limit LLM usage
  - English generation: Generate in English, translate later

Dependencies:
  - LLMService for AI generation
  - Templates for zero-cost responses

Example Usage:
  orchestrator = ResponseOrchestrator(llm_service)
  response = await orchestrator.generate(query_type, context)
  # Returns: ResponseResult with English text
"""

# =======================
# RESPONSE TEMPLATES
# =======================

RESPONSE_TEMPLATES = {
    'events_today': "Here are today's events in {location}: {events}",
    'events_date': "Events on {date} in {location}: {events}",
    'venue_events': "Upcoming events at {venue}: {events}",
    'price_filter': "Events under €{price}: {events}",
    'no_results': "No events found matching your criteria. Try broadening your search.",
    'error': "I couldn't process that request. Please try again."
}

# =======================
# RESPONSE PROMPT
# =======================

RESPONSE_PROMPT = """
Generate a natural, helpful response about these events.

Context: {context}
Events: {events}

Requirements:
- Be conversational and friendly
- Highlight key details (time, venue, price)
- Keep it concise (2-3 sentences per event)
- Include practical information
- Write in English
"""

from enum import Enum
from dataclasses import dataclass
from typing import Dict, Any, List
import logging
import time

logger = logging.getLogger(__name__)

class ResponseStrategy(Enum):
    """Response generation strategies."""
    TEMPLATE = "template"      # $0 cost
    HYBRID = "hybrid"          # $0.001 cost
    FULL_LLM = "full_llm"      # $0.005 cost

@dataclass
class ResponseResult:
    """Generated response (always in English)."""
    text: str
    strategy: ResponseStrategy
    cost_usd: float
    processing_time_ms: float
    needs_translation: bool = True

class ResponseOrchestrator:
    """Orchestrates response generation with cost optimization."""

    def __init__(self, llm_service=None):
        self.llm_service = llm_service
        self.templates = RESPONSE_TEMPLATES

        self.stats = {
            'responses_total': 0,
            'template_responses': 0,
            'hybrid_responses': 0,
            'llm_responses': 0,
            'total_cost': 0.0
        }

    async def generate(
        self,
        query_type: str,
        events: List[Dict],
        context: Dict[str, Any],
        correlation_id: str = ""
    ) -> ResponseResult:
        """Generate response using optimal strategy."""
        start = time.perf_counter()

        self.stats['responses_total'] += 1

        # Choose strategy based on query type
        if query_type == "greeting":
            return await self._template_response(context, start)
        elif query_type == "simple" and self._can_use_template(context):
            return await self._template_response(context, start)
        elif query_type == "complex" and self.llm_service:
            return await self._llm_response(events, context, correlation_id, start)
        else:
            return await self._hybrid_response(events, context, correlation_id, start)

    def _can_use_template(self, context: Dict) -> bool:
        """Check if we can use a template for this query."""
        # Simple heuristic: if we have location and date, use template
        return 'location' in context or 'date' in context or 'venue' in context

    async def _template_response(self, context: Dict, start_time: float) -> ResponseResult:
        """Generate zero-cost template response."""
        self.stats['template_responses'] += 1

        # Select appropriate template
        if 'date' in context and context['date'] == 'today':
            template_key = 'events_today'
        elif 'date' in context:
            template_key = 'events_date'
        elif 'venue' in context:
            template_key = 'venue_events'
        elif 'max_price' in context:
            template_key = 'price_filter'
        else:
            template_key = 'no_results'

        # Fill template
        text = self.templates[template_key].format(**context)

        return ResponseResult(
            text=text,
            strategy=ResponseStrategy.TEMPLATE,
            cost_usd=0.0,
            processing_time_ms=(time.perf_counter() - start_time) * 1000,
            needs_translation=True
        )

    async def _hybrid_response(
        self, events: List[Dict], context: Dict, correlation_id: str, start_time: float
    ) -> ResponseResult:
        """Generate template with light LLM enhancement."""
        self.stats['hybrid_responses'] += 1

        # Start with template
        base_text = self.templates.get('events_date', '').format(**context)

        # If LLM available, enhance slightly
        if self.llm_service and events:
            try:
                enhancement_prompt = f"Add one interesting detail to: {base_text}"
                messages = [{"role": "user", "content": enhancement_prompt}]

                response = await self.llm_service.generate(
                    messages=messages,
                    max_tokens=50,
                    temperature=0.3,
                    correlation_id=correlation_id,
                    fallback_response=base_text
                )

                text = response.content
                cost = 0.001
            except:
                text = base_text
                cost = 0.0
        else:
            text = base_text
            cost = 0.0

        self.stats['total_cost'] += cost

        return ResponseResult(
            text=text,
            strategy=ResponseStrategy.HYBRID,
            cost_usd=cost,
            processing_time_ms=(time.perf_counter() - start_time) * 1000,
            needs_translation=True
        )

    async def _llm_response(
        self, events: List[Dict], context: Dict, correlation_id: str, start_time: float
    ) -> ResponseResult:
        """Generate full LLM response for complex queries."""
        self.stats['llm_responses'] += 1

        if not self.llm_service:
            # Fallback to hybrid if no LLM
            return await self._hybrid_response(events, context, correlation_id, start_time)

        # Format events for prompt
        events_text = "\n".join([
            f"- {e.get('name', 'Event')} at {e.get('venue', 'TBD')} ({e.get('time', 'TBD')})"
            for e in events[:5]  # Limit to 5 events
        ])

        prompt = RESPONSE_PROMPT.format(
            context=str(context),
            events=events_text
        )

        messages = [{"role": "user", "content": prompt}]

        try:
            response = await self.llm_service.generate(
                messages=messages,
                max_tokens=300,
                temperature=0.7,
                correlation_id=correlation_id,
                fallback_response="I found some interesting events for you."
            )

            text = response.content
            cost = 0.005
        except:
            text = "I found some events that might interest you."
            cost = 0.0

        self.stats['total_cost'] += cost

        return ResponseResult(
            text=text,
            strategy=ResponseStrategy.FULL_LLM,
            cost_usd=cost,
            processing_time_ms=(time.perf_counter() - start_time) * 1000,
            needs_translation=True
        )
