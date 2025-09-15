"""
Template-Based Response Generator - Zero LLM Dependencies

Purpose:
    Generate structured responses using templates without any LLM calls,
    providing fast, reliable, and cost-free response generation.

Critical Components:
    - TemplateResponseGenerator: Main response generation
    - Template definitions for various query types
    - Event formatting logic for display
    - Date and price formatting utilities

Navigation Guide:
    1. generate(): Main entry point for response generation
    2. _get_greeting_response(): Handle greeting queries
    3. _generate_structured_response(): Handle search results
    4. _format_event_summary(): Format individual events
    5. _format_date() and _format_price(): Display utilities

Design Decisions:
    - Templates stored as dictionary for easy maintenance
    - Random greeting selection for variety
    - Limit to top 5 events for readability
    - Use emojis sparingly for visual structure
    - Always return a response (never fail completely)

Dependencies:
    - Used by: Critical path API
    - Depends on: core.contracts.response, core.contracts.search

Example Usage:
    generator = TemplateResponseGenerator()
    context = ResponseContext(
        original_query="tonight in Utrecht",
        search_results=results,
        classification=classification
    )
    response = await generator.generate(context)
"""

import logging
import random
from datetime import datetime, timedelta
from typing import Any

from de_onderbuik_v4.core.contracts.response import (
    GeneratedResponse,
    ResponseContext,
    ResponseGenerator,
    ResponseMode,
)
from de_onderbuik_v4.core.contracts.search import SearchResult

logger = logging.getLogger(__name__)


class TemplateResponseGenerator(ResponseGenerator):
    """
    Template-based response generator with zero external dependencies.
    Fast, reliable, and cost-free response generation.

    Performance characteristics:
    - Sub-millisecond template selection
    - Zero external API calls
    - 100% availability
    - Deterministic output (except greeting variety)
    """

    def __init__(self):
        """Initialize response templates."""

        logger.info("Initializing TemplateResponseGenerator")

        self.templates = {
            'greeting': [
                "Hey! I can help you discover events in your area. Try asking about tonight's events or your favorite music genre!",
                "Hello! Looking for something fun to do? Ask me about events by date, location, or genre.",
                "Hi there! I'm here to help you find great events. What are you in the mood for?"
            ],

            'date_location': {
                'found': "I found {count} events {date_desc} in {city}:",
                'none': "I couldn't find any events {date_desc} in {city}. Try checking nearby cities or different dates."
            },

            'price_filter': {
                'found': "Here are {count} events under €{max_price}:",
                'none': "No events found under €{max_price}. Try increasing your budget or checking different dates."
            },

            'free_events': {
                'found': "Great! I found {count} free events:",
                'none': "No free events found right now. Check back later or try paid events with low prices."
            },

            'venue_search': {
                'found': "Here's what's happening at {venue}:",
                'none': "Nothing scheduled at {venue} right now. Try checking their website or social media for updates."
            },

            'no_results': "I couldn't find any events matching your criteria. Try broadening your search or checking different dates.",

            'error': "Sorry, I'm having trouble searching right now. Please try again in a moment."
        }

        logger.info(f"Loaded {len(self.templates)} template types")

    async def generate(self, context: ResponseContext) -> GeneratedResponse:
        """
        Generate response using templates - no external dependencies.
        Always succeeds, never fails.

        Response strategy:
        1. Greetings: Return random greeting
        2. Structured search: Use appropriate template
        3. Unknown types: Use fallback template
        4. Errors: Return error message
        """

        start_time = datetime.now().timestamp()
        correlation_id = context.correlation_id

        logger.debug(
            "Generating template response",
            extra={
                "correlation_id": correlation_id,
                "complexity": context.classification.complexity.value
            }
        )

        try:
            # Handle greetings
            if context.classification.complexity.value == "greeting":
                response_text = self._get_greeting_response()

                logger.info(
                    "Generated greeting response",
                    extra={"correlation_id": correlation_id}
                )

                return GeneratedResponse(
                    text=response_text,
                    mode=ResponseMode.TEMPLATE,
                    sources_count=0,
                    confidence=1.0,
                    generation_time_ms=self._calculate_latency(start_time),
                    cost_usd=0.0,
                    fallback_used=False
                )

            # Handle structured search results
            search_type = context.classification.extracted_params.get('search_type', 'unknown')

            if search_type in self.templates:
                response_text = self._generate_structured_response(
                    search_type,
                    context.search_results,
                    context.classification.extracted_params
                )
            else:
                response_text = self._generate_fallback_response(context.search_results)

            logger.info(
                "Generated structured response",
                extra={
                    "correlation_id": correlation_id,
                    "search_type": search_type,
                    "results_count": len(context.search_results)
                }
            )

            return GeneratedResponse(
                text=response_text,
                mode=ResponseMode.TEMPLATE,
                sources_count=len(context.search_results),
                confidence=0.9,
                generation_time_ms=self._calculate_latency(start_time),
                cost_usd=0.0,
                fallback_used=False
            )

        except Exception as e:
            # Template generation should never fail, but just in case
            logger.error(
                f"Template generation error: {e}",
                extra={"correlation_id": correlation_id},
                exc_info=True
            )

            return GeneratedResponse(
                text=self.templates['error'],
                mode=ResponseMode.FALLBACK,
                sources_count=0,
                confidence=0.1,
                generation_time_ms=self._calculate_latency(start_time),
                cost_usd=0.0,
                fallback_used=True
            )

    def _get_greeting_response(self) -> str:
        """Get a greeting response with variety."""
        return random.choice(self.templates['greeting'])

    def _generate_structured_response(
        self,
        search_type: str,
        results: list[SearchResult],
        params: dict[str, Any]
    ) -> str:
        """
        Generate response for structured search.

        Strategy:
        - Use appropriate template for search type
        - Format up to 5 events for readability
        - Include helpful message if no results
        """

        template_set = self.templates[search_type]

        if results:
            # Format the intro message
            intro_template = template_set['found']
            intro = intro_template.format(count=len(results), **params)

            # Add event details (limit to top 5)
            event_list = []
            for result in results[:5]:
                event_summary = self._format_event_summary(result)
                event_list.append(event_summary)

            return f"{intro}\n\n" + "\n\n".join(event_list)
        else:
            # No results found
            no_results_template = template_set['none']
            return no_results_template.format(**params)

    def _generate_fallback_response(self, results: list[SearchResult]) -> str:
        """Generate fallback response for unknown search types."""

        if results:
            event_list = []
            for result in results[:5]:
                event_summary = self._format_event_summary(result)
                event_list.append(event_summary)

            return f"I found {len(results)} events:\n\n" + "\n\n".join(event_list)
        else:
            return self.templates['no_results']

    def _format_event_summary(self, result: SearchResult) -> str:
        """
        Format individual event summary.

        Format:
        🎵 **Event Name**
        📍 Venue | 📅 Date at Time | 💰 Price

        Uses minimal emojis for structure without overwhelming.
        """

        metadata = result.metadata

        # Extract key information with defaults
        name = metadata.get('event_name', 'Untitled Event')
        venue = metadata.get('venue', {}).get('name', 'Unknown Venue')
        date = self._format_date(metadata.get('date'))
        time = metadata.get('time', '')
        price = self._format_price(metadata.get('price'))

        # Build summary parts
        summary_parts = [f"🎵 **{name}**"]

        detail_parts = []
        if venue:
            detail_parts.append(f"📍 {venue}")

        if date:
            date_time = f"📅 {date}"
            if time:
                date_time += f" at {time}"
            detail_parts.append(date_time)

        if price:
            detail_parts.append(f"💰 {price}")

        if detail_parts:
            summary_parts.append(" | ".join(detail_parts))

        return "\n".join(summary_parts)

    def _format_date(self, date_str: str) -> str:
        """
        Format date for display.

        Examples:
            Today's date -> "Today"
            Tomorrow's date -> "Tomorrow"
            This week -> Day name (e.g., "Friday")
            Later -> "January 15"
        """

        if not date_str:
            return ""

        try:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')

            # Check relative dates
            today = datetime.now().date()
            event_date = date_obj.date()

            if event_date == today:
                return "Today"
            elif event_date == today + timedelta(days=1):
                return "Tomorrow"
            elif event_date <= today + timedelta(days=7):
                return date_obj.strftime('%A')  # Day name
            else:
                return date_obj.strftime('%B %d')  # Month Day
        except Exception:
            return date_str

    def _format_price(self, price_data: Any) -> str:
        """
        Format price for display.

        Handles:
        - Dict format: {'amount': 25, 'currency': 'EUR'}
        - Number format: 25
        - Free events: 0 -> "Free"
        """

        if not price_data:
            return ""

        if isinstance(price_data, dict):
            amount = price_data.get('amount', 0)
            currency = price_data.get('currency', 'EUR')

            if amount == 0:
                return "Free"
            else:
                return f"{currency} {amount:.2f}"

        if isinstance(price_data, (int, float)):
            if price_data == 0:
                return "Free"
            else:
                return f"€ {price_data:.2f}"

        return str(price_data)

    def _calculate_latency(self, start_time: float) -> float:
        """Calculate processing latency in milliseconds."""
        return (datetime.now().timestamp() - start_time) * 1000
