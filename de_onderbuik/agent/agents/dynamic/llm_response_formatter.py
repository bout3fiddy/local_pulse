"""
LLM-Powered Response Formatter Agent

This agent uses LLM capabilities to generate intelligent, context-aware responses
for both image processing results and conversational queries about events.

Unlike the hardcoded template-based formatter, this agent can:
- Adapt response style based on user context and data quality
- Handle complex event data with intelligent summarization
- Provide personalized responses based on user preferences
- Generate natural language explanations of processing results
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from de_onderbuik.utils.logging_config import get_logger
from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.clients.llm.openrouter_client import OpenRouterClient
from de_onderbuik.utils.cost_tracker import cost_tracker

logger = get_logger(__name__)


class LLMResponseFormatterAgent(BaseAgent):
    """
    LLM-powered response formatter that generates intelligent, context-aware responses.
    
    This agent replaces hardcoded templates with dynamic LLM-generated responses
    that can adapt to different contexts, data quality, and user preferences.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize the LLM Response Formatter Agent."""
        super().__init__()
        
        # Configuration with defaults
        default_config = {
            'model': 'google/gemini-2.5-flash-lite',
            'max_tokens': 1000,
            'temperature': 0.3,  # Lower temperature for more consistent formatting
            'response_style': 'friendly',  # friendly, professional, concise
            'include_metadata': True,
            'max_artists_display': 5,
            'max_events_display': 10
        }
        self._config = default_config.copy()
        if config:
            self._config.update(config)
        
        # Initialize OpenRouter client
        try:
            from de_onderbuik.config_manager import get_config
            central_config = get_config()
            
            self.llm_client = OpenRouterClient(
                api_key=central_config.openrouter_api_key,
                model=self._config['model'],
                base_url=central_config.llm.base_url
            )
        except Exception as e:
            logger.error(f"Failed to initialize OpenRouter client: {e}")
            raise
        
        # Response style templates for different contexts
        self._style_prompts = {
            'friendly': "Generate a friendly, enthusiastic response with emojis and engaging language.",
            'professional': "Generate a professional, informative response with clear structure.",
            'concise': "Generate a brief, to-the-point response with essential information only.",
            'detailed': "Generate a comprehensive, detailed response with all available information."
        }
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return "llm_response_formatter"
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this agent supports."""
        return [
            "format_response",  # Main capability expected by workflow manager
            "format_image_processing_result",
            "format_conversational_response", 
            "format_event_list",
            "format_error_message",
            "format_system_status",
            "format_data_for_whatsapp",  # Legacy compatibility
            "format_data_for_api"  # Legacy compatibility
        ]
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this agent can handle."""
        return 8000  # Conservative limit for response formatting
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute the LLM response formatting task.
        
        Args:
            task: The task containing formatting parameters
            
        Returns:
            AgentResult with LLM-generated formatted response
        """
        try:
            payload = task.payload
            capability = task.capability
            
            # Validate capability
            if capability not in self.capabilities:
                logger.error(f"Unsupported capability: {capability}")
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Unsupported capability: {capability}"
                )
            
            logger.debug(f"LLM formatter processing capability: {capability}")
            
            # Route to appropriate formatting method
            if capability == "format_response":
                # Main capability - determine context and route appropriately
                result = await self._format_response_main(payload)
            elif capability == "format_image_processing_result":
                result = await self._format_image_processing_result(payload)
            elif capability == "format_conversational_response":
                result = await self._format_conversational_response(payload)
            elif capability == "format_event_list":
                result = await self._format_event_list(payload)
            elif capability == "format_error_message":
                result = await self._format_error_message(payload)
            elif capability == "format_system_status":
                result = await self._format_system_status(payload)
            elif capability == "format_data_for_whatsapp":
                result = await self._format_conversational_response(payload)  # Route to conversational
            elif capability == "format_data_for_api":
                result = await self._format_event_list(payload)  # Route to event list
            else:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Unknown capability: {capability}"
                )
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result={'formatted_response': result}
            )
            
        except Exception as e:
            logger.error(f"Error in LLM response formatter: {e}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"LLM formatting error: {str(e)}"
                            )
    
    async def _format_response_main(self, payload: Dict[str, Any]) -> str:
        """
        Main format_response capability - intelligently routes based on payload content.
        
        Args:
            payload: Contains data to format, could be image processing results or query results
            
        Returns:
            LLM-generated formatted response
        """
        try:
            # Determine the type of response needed based on payload content
            if 'enriched_data' in payload or 'enriched_event' in payload:
                # This is image processing result
                logger.debug("Routing to image processing result formatting")
                return await self._format_image_processing_result(payload)
            elif 'events' in payload or 'original_query' in payload:
                # This is conversational query result
                logger.debug("Routing to conversational response formatting")
                return await self._format_conversational_response(payload)
            elif 'error_type' in payload:
                # This is an error message
                logger.debug("Routing to error message formatting")
                return await self._format_error_message(payload)
            else:
                # Default to treating as event list
                logger.debug("Routing to event list formatting (default)")
                return await self._format_event_list(payload)
                
        except Exception as e:
            logger.error(f"Error in main format_response routing: {e}")
            return "✅ Processing completed successfully."
    
    async def _format_image_processing_result(self, payload: Dict[str, Any]) -> str:
        """
        Format image processing results using LLM.
        
        Args:
            payload: Contains enriched event data from image processing
            
        Returns:
            LLM-generated formatted response
        """
        try:
            # Extract enriched event data
            enriched_data = payload.get('enriched_data', {}) or payload.get('data', {})
            if isinstance(enriched_data, dict) and 'enriched_event' in enriched_data:
                enriched_event = enriched_data['enriched_event']
            else:
                enriched_event = payload.get('enriched_event', {})
            
            if not enriched_event:
                return "✅ Image processed successfully, but no event data was extracted."
            
            # Get user context and preferences
            user_context = payload.get('user_context', {})
            response_style = user_context.get('response_style', self._config['response_style'])
            
            # Build LLM prompt
            prompt = self._build_image_processing_prompt(enriched_event, response_style, user_context)
            
            # Generate response using LLM
            logger.debug(f"Generating LLM response for image processing result")
            result = await self.llm_client.generate_async(
                prompt=prompt,
                max_tokens=self._config['max_tokens'],
                temperature=self._config['temperature']
            )
            response = result.get('content', '')
            
            return response.strip()
            
        except Exception as e:
            logger.error(f"Error formatting image processing result: {e}")
            # Fallback to basic summary
            event_name = enriched_event.get('event', {}).get('name', 'Unknown Event')
            return f"✅ Successfully processed image and found event: {event_name}"
    
    async def _format_conversational_response(self, payload: Dict[str, Any]) -> str:
        """
        Format conversational query responses using LLM.
        
        Args:
            payload: Contains query results and user context
            
        Returns:
            LLM-generated conversational response
        """
        try:
            events = payload.get('events', [])
            query = payload.get('original_query', '')
            user_context = payload.get('user_context', {})
            response_style = user_context.get('response_style', self._config['response_style'])
            
            if not events:
                return await self._generate_no_results_response(query, response_style)
            
            # Build LLM prompt for conversational response
            prompt = self._build_conversational_prompt(events, query, response_style, user_context)
            
            # Generate response using LLM
            logger.debug(f"Generating LLM response for conversational query: {query[:50]}...")
            result = await self.llm_client.generate_async(
                prompt=prompt,
                max_tokens=self._config['max_tokens'],
                temperature=self._config['temperature']
            )
            response = result.get('content', '')
            
            return response.strip()
            
        except Exception as e:
            logger.error(f"Error formatting conversational response: {e}")
            event_count = len(payload.get('events', []))
            return f"Found {event_count} events matching your query."
    
    async def _format_event_list(self, payload: Dict[str, Any]) -> str:
        """
        Format a list of events using LLM.
        
        Args:
            payload: Contains list of events to format
            
        Returns:
            LLM-generated formatted event list
        """
        try:
            events = payload.get('events', [])
            user_context = payload.get('user_context', {})
            response_style = user_context.get('response_style', self._config['response_style'])
            
            if not events:
                return "No events found."
            
            # Build LLM prompt for event list
            prompt = self._build_event_list_prompt(events, response_style, user_context)
            
            # Generate response using LLM
            logger.debug(f"Generating LLM response for event list ({len(events)} events)")
            result = await self.llm_client.generate_async(
                prompt=prompt,
                max_tokens=self._config['max_tokens'],
                temperature=self._config['temperature']
            )
            response = result.get('content', '')
            
            return response.strip()
            
        except Exception as e:
            logger.error(f"Error formatting event list: {e}")
            event_count = len(payload.get('events', []))
            return f"Found {event_count} events."
    
    def _build_event_list_prompt(self, events: List[Dict[str, Any]], 
                               response_style: str, user_context: Dict[str, Any]) -> str:
        """Build LLM prompt for event list formatting."""
        
        style_instruction = self._style_prompts.get(response_style, self._style_prompts['friendly'])
        
        # Limit events for token management
        display_events = events[:self._config['max_events_display']]
        
        prompt = f"""You are a helpful assistant that formats event listings.

TASK: Format a list of events in an engaging, easy-to-read format.

STYLE: {style_instruction}

EVENTS TO FORMAT ({len(events)} total, showing {len(display_events)}):

{self._format_events_for_prompt(display_events)}

REQUIREMENTS:
1. Create an engaging header for the event list
2. Format each event clearly with key details
3. Include event name, date, venue, location, and price
4. Add artists for music events
5. Use appropriate emojis if style is 'friendly'
6. If showing partial results, mention total count
7. Keep formatting consistent and readable
8. Include social media/Spotify links when available
9. Keep response under {self._config['max_tokens']} tokens

Generate the formatted event list:"""

        return prompt
    
    def _build_image_processing_prompt(self, enriched_event: Dict[str, Any], 
                                     response_style: str, user_context: Dict[str, Any]) -> str:
        """Build LLM prompt for image processing results."""
        
        style_instruction = self._style_prompts.get(response_style, self._style_prompts['friendly'])
        
        # Extract key information
        event = enriched_event.get('event', {})
        venue = enriched_event.get('venue', {})
        artists = enriched_event.get('artists', [])
        schedule = enriched_event.get('schedule', {})
        pricing = enriched_event.get('pricing', {})
        metadata = enriched_event.get('enrichmentMetadata', {})
        
        prompt = f"""You are a helpful assistant that formats event information from image processing results.

TASK: Create a user-friendly summary of an event that was extracted and enriched from an image.

STYLE: {style_instruction}

EVENT DATA:
Event Name: {event.get('name', 'Unknown')}
Description: {event.get('description', 'No description available')}
Category: {event.get('category', 'Unknown')}

Venue: {venue.get('name', 'Unknown venue')}
Location: {venue.get('location', {}).get('city', '')}, {venue.get('location', {}).get('country', '')}
Address: {venue.get('address', 'Address not available')}

Date: {schedule.get('startDate', 'Date not specified')}
Timezone: {schedule.get('timezone', 'Timezone not specified')}

Pricing: {self._format_pricing_for_prompt(pricing)}

Artists ({len(artists)} total):
{self._format_artists_for_prompt(artists[:self._config['max_artists_display']])}

Processing Info:
- Entities processed: {metadata.get('entitiesProcessed', 0)}
- Processing time: {metadata.get('processingTime', 0)}s
- Web sources consulted: {len(metadata.get('sources', []))}

REQUIREMENTS:
1. Start with a celebratory message about successful image processing
2. Present the event information in an engaging, easy-to-read format
3. Include all relevant details but prioritize readability
4. Use appropriate emojis if the style is 'friendly'
5. Include social media links and Spotify URLs when available
6. End with processing summary if metadata is available
7. Keep response under {self._config['max_tokens']} tokens

Generate the formatted response:"""

        return prompt
    
    def _build_conversational_prompt(self, events: List[Dict[str, Any]], query: str,
                                   response_style: str, user_context: Dict[str, Any]) -> str:
        """Build LLM prompt for conversational responses."""
        
        style_instruction = self._style_prompts.get(response_style, self._style_prompts['friendly'])
        
        # Limit events for token management
        display_events = events[:self._config['max_events_display']]
        
        prompt = f"""You are a helpful assistant that responds to user queries about events.

TASK: Answer the user's query about events with the provided event data.

USER QUERY: "{query}"

STYLE: {style_instruction}

FOUND EVENTS ({len(events)} total, showing {len(display_events)}):

{self._format_events_for_prompt(display_events)}

REQUIREMENTS:
1. Directly answer the user's query
2. Present events in order of relevance to the query
3. Include key details: name, date, venue, location, price
4. Mention artists for music events
5. Use appropriate emojis if style is 'friendly'
6. If showing partial results, mention total count
7. Keep response conversational and helpful
8. Include social media/Spotify links when relevant
9. Keep response under {self._config['max_tokens']} tokens

Generate the response:"""

        return prompt
    
    def _format_pricing_for_prompt(self, pricing: Dict[str, Any]) -> str:
        """Format pricing information for LLM prompt."""
        if not pricing:
            return "Pricing not available"
        
        price_type = pricing.get('type', 'unknown')
        if price_type == 'free':
            return "Free event"
        elif price_type == 'donation':
            desc = pricing.get('description', '')
            return f"Donation-based ({desc})" if desc else "Donation-based"
        elif pricing.get('amount'):
            currency = pricing.get('currency', '')
            return f"{currency}{pricing.get('amount')}"
        else:
            return "Pricing not specified"
    
    def _format_artists_for_prompt(self, artists: List[Dict[str, Any]]) -> str:
        """Format artist information for LLM prompt."""
        if not artists:
            return "No artists specified"
        
        artist_lines = []
        for artist in artists:
            name = artist.get('name', 'Unknown Artist')
            genres = artist.get('genres', [])
            country = artist.get('country', '')
            social_media = artist.get('socialMedia', {})
            spotify = artist.get('externalIds', {}).get('spotifyUrl', '')
            
            line = f"- {name}"
            if genres:
                line += f" (Genres: {', '.join(genres)})"
            if country:
                line += f" from {country}"
            if social_media:
                platforms = [f"{k}: {v}" for k, v in social_media.items() if v and v.startswith('http')]
                if platforms:
                    line += f" | Social: {', '.join(platforms)}"
            if spotify and spotify.startswith('http'):
                line += f" | Spotify: {spotify}"
            
            artist_lines.append(line)
        
        return '\n'.join(artist_lines)
    
    def _format_events_for_prompt(self, events: List[Dict[str, Any]]) -> str:
        """Format event list for LLM prompt."""
        event_lines = []
        
        for i, event in enumerate(events, 1):
            name = event.get('eventName', 'Unknown Event')
            date = event.get('startDate', 'Date TBD')
            venue = event.get('venue_name', 'Venue TBD')
            location = f"{event.get('venue_city', '')}, {event.get('venue_country', '')}"
            price = event.get('price', 'Price TBD')
            
            line = f"{i}. {name} | {date} | {venue}, {location} | {price}"
            
            # Add artists for music events
            if event.get('category') == 'music':
                artists = event.get('all_artist_names', [])
                if artists:
                    line += f" | Artists: {', '.join(artists[:3])}"
                    if len(artists) > 3:
                        line += f" + {len(artists) - 3} more"
            
            event_lines.append(line)
        
        return '\n'.join(event_lines)
    
    async def _generate_no_results_response(self, query: str, response_style: str) -> str:
        """Generate LLM response for no results found."""
        style_instruction = self._style_prompts.get(response_style, self._style_prompts['friendly'])
        
        prompt = f"""You are a helpful assistant responding to a user query about events.

TASK: Generate a helpful response when no events were found.

USER QUERY: "{query}"

STYLE: {style_instruction}

REQUIREMENTS:
1. Acknowledge that no events were found
2. Suggest alternative search terms or approaches
3. Be encouraging and helpful
4. Keep response brief but supportive
5. Use appropriate tone for the style

Generate the response:"""

        response = await self.llm_client.generate_async(
            prompt=prompt,
            model=self._config['model'],
            max_tokens=200,
            temperature=self._config['temperature']
        )
        
        return response.strip()
    
    async def _format_error_message(self, payload: Dict[str, Any]) -> str:
        """Format error messages using LLM."""
        error_type = payload.get('error_type', 'system_error')
        error_message = payload.get('error_message', 'An error occurred')
        context = payload.get('context', {})
        
        prompt = f"""Generate a user-friendly error message.

ERROR TYPE: {error_type}
ERROR MESSAGE: {error_message}
CONTEXT: {context}

REQUIREMENTS:
1. Be helpful and reassuring
2. Suggest next steps if possible
3. Keep it brief and clear
4. Use friendly tone

Generate the error response:"""

        response = await self.llm_client.generate_async(
            prompt=prompt,
            model=self._config['model'],
            max_tokens=200,
            temperature=self._config['temperature']
        )
        
        return response.strip()
    
    async def _format_system_status(self, payload: Dict[str, Any]) -> str:
        """Format system status information using LLM."""
        status_data = payload.get('status_data', {})
        
        prompt = f"""Format system status information in a user-friendly way.

STATUS DATA: {status_data}

REQUIREMENTS:
1. Present key metrics clearly
2. Use emojis for visual appeal
3. Highlight any issues or successes
4. Keep it informative but concise

Generate the status response:"""

        response = await self.llm_client.generate_async(
            prompt=prompt,
            model=self._config['model'],
            max_tokens=300,
            temperature=self._config['temperature']
        )
        
        return response.strip()
