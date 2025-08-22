"""
Conversational response generation for Local Pulse WhatsApp bot.

This module provides functions for generating natural, conversational responses
for event data using OpenRouter's Gemini 2.5 Flash Lite model.

@author: Local Pulse Team
@version: 3.0.0
"""

import asyncio
import json
import os
from datetime import datetime
from typing import Dict, List, Any, Optional

import aiohttp

from ...utils.logger import get_logger


async def generate_conversational_event_summary(events: List[Dict[str, Any]], 
                                               context: str = "poster_analysis") -> str:
    """
    Generate a conversational summary of extracted events.
    
    @param events: List of event data dictionaries
    @param context: Context for the conversation (e.g., 'poster_analysis', 'query_response')
    @return: Conversational summary string
    """
    logger = get_logger()
    
    if not events:
        return "I analyzed your poster but didn't find any clear event information. Please try with a clearer image."
    
    try:
        # Prepare event data for the LLM
        events_summary = []
        for event in events:
            event_summary = {
                "name": event.get('eventName', 'Unknown Event'),
                "venue": _extract_venue_name(event.get('venue', {})),
                "date": _extract_date_text(event.get('date', {})),
                "time": _extract_time_text(event.get('time', {})),
                "price": _extract_price_text(event.get('price', {})),
                "artists": event.get('artists', [])[:5],  # Limit to top 5 artists
                "confidence": event.get('extractionConfidence', 0.0)
            }
            events_summary.append(event_summary)
        
        # Create prompt based on context
        if context == "poster_analysis":
            prompt = _create_poster_analysis_prompt(events_summary)
        else:
            prompt = _create_query_response_prompt(events_summary, context)
        
        # Generate conversational response using OpenRouter
        response = await _call_openrouter_for_conversation(prompt)
        
        logger.info(f"✅ Generated conversational summary for {len(events)} events")
        return response
        
    except Exception as e:
        logger.error(f"❌ Failed to generate conversational summary: {e}")
        # Fallback to structured format
        return _fallback_event_summary(events)


async def generate_conversational_query_response(events: List[Dict[str, Any]], 
                                                user_query: str) -> str:
    """
    Generate a conversational response to a user query about events.
    
    @param events: List of relevant event data dictionaries
    @param user_query: Original user question
    @return: Conversational response string
    """
    logger = get_logger()
    
    if not events:
        return _generate_no_events_response(user_query)
    
    try:
        # Prepare event data for the LLM
        events_summary = []
        for event in events:
            event_summary = {
                "name": event.get('eventName', 'Unknown Event'),
                "venue": _extract_venue_name(event.get('venue', {})),
                "date": _extract_date_text(event.get('date', {})),
                "time": _extract_time_text(event.get('time', {})),
                "price": _extract_price_text(event.get('price', {})),
                "artists": event.get('artists', [])[:3],  # Limit for query responses
                "confidence": event.get('extractionConfidence', 0.0)
            }
            events_summary.append(event_summary)
        
        # Create query-specific prompt
        prompt = _create_query_response_prompt(events_summary, user_query)
        
        # Generate conversational response
        response = await _call_openrouter_for_conversation(prompt)
        
        logger.info(f"✅ Generated query response for {len(events)} events")
        return response
        
    except Exception as e:
        logger.error(f"❌ Failed to generate query response: {e}")
        # Fallback to simple listing
        return _fallback_query_response(events, user_query)


def _extract_venue_name(venue_data: Dict[str, Any]) -> str:
    """Extract venue name from venue data dictionary."""
    if isinstance(venue_data, dict):
        return venue_data.get('name', 'Unknown Venue')
    return str(venue_data) if venue_data else 'Unknown Venue'


def _extract_date_text(date_data: Dict[str, Any]) -> str:
    """Extract readable date from date data dictionary."""
    if isinstance(date_data, dict):
        # Prefer raw text, fallback to ISO date
        raw_text = date_data.get('rawText')
        if raw_text:
            return raw_text
        
        start_date = date_data.get('startDate_iso_8601')
        end_date = date_data.get('endDate_iso_8601')
        
        if start_date:
            if end_date and end_date != start_date:
                return f"{start_date} to {end_date}"
            return start_date
    
    return str(date_data) if date_data else 'Date TBD'


def _extract_time_text(time_data: Dict[str, Any]) -> str:
    """Extract readable time from time data dictionary."""
    if isinstance(time_data, dict):
        raw_text = time_data.get('rawText')
        if raw_text:
            return raw_text
        
        start_time = time_data.get('startTime_24h')
        end_time = time_data.get('endTime_24h')
        
        if start_time:
            if end_time:
                return f"{start_time} - {end_time}"
            return start_time
    
    return str(time_data) if time_data else 'Time TBD'


def _extract_price_text(price_data: Dict[str, Any]) -> str:
    """Extract readable price from price data dictionary."""
    if isinstance(price_data, dict):
        if price_data.get('isFree', False):
            return "Free"
        
        raw_text = price_data.get('rawText')
        if raw_text:
            return raw_text
        
        price_range = price_data.get('priceRange', [])
        currency = price_data.get('currency', '')
        
        if price_range and len(price_range) >= 2:
            min_price, max_price = price_range[0], price_range[1]
            if min_price == max_price:
                return f"{currency}{min_price}" if currency else f"{min_price}"
            else:
                return f"{currency}{min_price}-{max_price}" if currency else f"{min_price}-{max_price}"
    
    return str(price_data) if price_data else 'Price TBD'


def _create_poster_analysis_prompt(events_summary: List[Dict[str, Any]]) -> str:
    """Create prompt for poster analysis conversational response."""
    prompt = f"""You are a friendly event assistant. A user just sent you a poster image and you've extracted {len(events_summary)} event(s). 

Create a warm, conversational response that:
1. Confirms the event has been registered
2. Provides a natural summary of the key details
3. Uses emojis appropriately 
4. Keeps it concise (under 200 words)
5. Sounds human and enthusiastic

Event data:
{json.dumps(events_summary, indent=2)}

Generate a conversational WhatsApp message response:"""
    
    return prompt


def _create_query_response_prompt(events_summary: List[Dict[str, Any]], user_query: str) -> str:
    """Create prompt for query response."""
    prompt = f"""You are a helpful event assistant. A user asked: "{user_query}"

Based on the following events, provide a natural, conversational response that:
1. Directly answers their question
2. Highlights the most relevant events
3. Uses emojis appropriately
4. Keeps it concise and helpful
5. Sounds human and friendly

Available events:
{json.dumps(events_summary, indent=2)}

Generate a conversational WhatsApp response:"""
    
    return prompt


async def _call_openrouter_for_conversation(prompt: str) -> str:
    """
    Call OpenRouter API for conversational response generation.
    
    @param prompt: Prompt for the LLM
    @return: Generated conversational response
    """
    logger = get_logger()
    
    api_key = os.getenv('OPENROUTER_API_KEY')
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY environment variable not set")
    
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": "google/gemini-2.0-flash-exp:free",  # Using free tier for cost efficiency
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ],
        "max_tokens": 300,  # Keep responses concise
        "temperature": 0.7,  # Slightly creative but consistent
        "stream": False
    }
    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, headers=headers, json=payload) as response:
                if response.status == 200:
                    data = await response.json()
                    content = data['choices'][0]['message']['content']
                    logger.debug(f"✅ OpenRouter response received: {len(content)} chars")
                    return content.strip()
                else:
                    error_text = await response.text()
                    logger.error(f"❌ OpenRouter API error {response.status}: {error_text}")
                    raise Exception(f"OpenRouter API error: {response.status}")
                    
        except Exception as e:
            logger.error(f"❌ OpenRouter API call failed: {e}")
            raise


def _fallback_event_summary(events: List[Dict[str, Any]]) -> str:
    """Fallback summary when AI generation fails."""
    if len(events) == 1:
        event = events[0]
        name = event.get('eventName', 'Unknown Event')
        venue = _extract_venue_name(event.get('venue', {}))
        date = _extract_date_text(event.get('date', {}))
        return f"✅ Event registered! I found: {name} at {venue} on {date}. The details have been saved to your events database."
    else:
        return f"✅ Events registered! I found {len(events)} events in your poster. All details have been saved to your events database."


def _fallback_query_response(events: List[Dict[str, Any]], user_query: str) -> str:
    """Fallback response when AI generation fails."""
    if len(events) == 1:
        event = events[0]
        name = event.get('eventName', 'Unknown Event')
        venue = _extract_venue_name(event.get('venue', {}))
        date = _extract_date_text(event.get('date', {}))
        return f"I found 1 event: {name} at {venue} on {date}."
    else:
        return f"I found {len(events)} events matching your query. Here are the results from your events database."


def _generate_no_events_response(user_query: str) -> str:
    """Generate response when no events match the query."""
    return f"I couldn't find any events matching your query '{user_query}'. Try asking about different dates, venues, or artists!"
