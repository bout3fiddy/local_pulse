"""
Conversational query tools for the Local Pulse agent.

This module provides natural language query processing, event search,
and conversational response generation for the WhatsApp bot interface.
"""

import re
import json
import asyncio
from datetime import datetime, timedelta, date
from typing import Dict, List, Any, Optional, Tuple
import aiohttp
from langchain_core.tools import tool
from langchain_core.pydantic_v1 import BaseModel as ToolBaseModel, Field as ToolField
from pydantic import BaseModel, Field

from ...app.infrastructure.gcp import get_firestore_client
from ...app.core.config import settings
from ...utils.logger import get_logger
from ..services import LLMQueryParser, QueryFilter, IntentClassifier, UserIntent

logger = get_logger()


class EventSearchInput(ToolBaseModel):
    """Input schema for event search tool."""
    query: str = ToolField(description="Natural language query about events")
    limit: int = ToolField(default=10, description="Maximum number of events to return")


class ResponseGenerationInput(ToolBaseModel):
    """Input schema for response generation tool."""
    events: List[Dict[str, Any]] = ToolField(description="List of event data to summarize")
    query: str = ToolField(description="Original user query for context")
    context: str = ToolField(default="query_response", description="Context type: poster_analysis or query_response")


class QueryParser:
    """Legacy parser wrapper - delegates to LLMQueryParser for backward compatibility."""
    
    @staticmethod
    async def parse(query: str) -> QueryFilter:
        """Parse a conversational query into structured filters using LLM."""
        logger.info(f"🔍 Parsing query with LLM: '{query}'")
        
        parser = LLMQueryParser()
        filter_obj = await parser.parse(query)
        
        logger.info(f"✅ LLM parsed filters: {filter_obj}")
        return filter_obj
    
    @staticmethod
    def parse_sync(query: str) -> QueryFilter:
        """
        Synchronous parse method for backward compatibility.
        Falls back to basic keyword extraction when LLM is not available.
        """
        logger.warning("Using fallback synchronous parser - LLM parser is recommended")
        
        query_lower = query.lower().strip()
        filter_obj = QueryFilter()
        
        # Basic keyword extraction for fallback
        filter_obj.date_range = QueryParser._parse_date_filters(query_lower)
        filter_obj.keywords = QueryParser._extract_basic_keywords(query_lower)
        
        return filter_obj
    
    @staticmethod
    def _extract_basic_keywords(query: str) -> List[str]:
        """Extract basic keywords as fallback."""
        stop_words = {'the', 'and', 'or', 'in', 'at', 'on', 'for', 'with', 'by', 'is', 'are', 'what', 'when', 'where'}
        words = re.findall(r'\b[a-zA-Z]{3,}\b', query.lower())
        keywords = [w for w in words if w not in stop_words and len(w) > 2]
        return keywords[:5]
    
    @staticmethod
    def _parse_date_filters(query: str) -> Optional[Tuple[str, str]]:
        """Parse date-related filters from query."""
        today = datetime.now().date()
        
        # Weekend patterns
        if re.search(r'\b(this\s+weekend|weekend)\b', query):
            days_until_saturday = (5 - today.weekday()) % 7
            if days_until_saturday == 0 and today.weekday() == 5:
                start_date = today
            else:
                start_date = today + timedelta(days=days_until_saturday)
            end_date = start_date + timedelta(days=1)
            return (start_date.isoformat(), end_date.isoformat())
        
        # Week patterns
        if re.search(r'\b(this\s+week|week)\b', query):
            start_date = today
            end_date = today + timedelta(days=7)
            return (start_date.isoformat(), end_date.isoformat())
        
        # Month patterns
        if re.search(r'\b(this\s+month|month)\b', query):
            start_date = today
            next_month = today.replace(day=28) + timedelta(days=4)
            end_date = next_month - timedelta(days=next_month.day)
            return (start_date.isoformat(), end_date.isoformat())
        
        # Today/tonight patterns
        if re.search(r'\b(today|tonight)\b', query):
            return (today.isoformat(), today.isoformat())
        
        # Tomorrow patterns
        if re.search(r'\b(tomorrow)\b', query):
            tomorrow = today + timedelta(days=1)
            return (tomorrow.isoformat(), tomorrow.isoformat())
        
        # Next week patterns
        if re.search(r'\b(next\s+week)\b', query):
            start_date = today + timedelta(days=7)
            end_date = start_date + timedelta(days=7)
            return (start_date.isoformat(), end_date.isoformat())
        
        # Specific month patterns
        months = {
            'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
            'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
            'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'jun': 6, 'jul': 7, 'aug': 8,
            'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
        }
        
        for month_name, month_num in months.items():
            if re.search(rf'\b{month_name}\b', query):
                year = today.year
                if month_num < today.month:
                    year += 1
                start_date = datetime(year, month_num, 1).date()
                if month_num == 12:
                    end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
                else:
                    end_date = datetime(year, month_num + 1, 1).date() - timedelta(days=1)
                return (start_date.isoformat(), end_date.isoformat())
        
        return None


class EventSearcher:
    """Handles event search operations in Firestore."""
    
    def __init__(self):
        """Initialize the event searcher."""
        self.firestore_client = get_firestore_client()
        self.collection = settings.FIRESTORE_COLLECTION
    
    async def search_by_filters(self, filters: QueryFilter, limit: int = 10) -> List[Dict[str, Any]]:
        """Search events in Firestore based on parsed query filters."""
        logger.info(f"🔍 Searching events with filters: {filters}")
        
        try:
            collection_ref = self.firestore_client.collection(self.collection)
            
            # Start with base query
            query = collection_ref
            
            # Apply date filters
            if filters.date_range:
                query = self._apply_date_filters(query, filters.date_range)
            
            # Apply success filter
            query = query.where("analysis_success", "==", True)
            
            # Get more results for filtering
            query = query.limit(limit * 3)
            
            # Execute query
            docs = query.stream()
            events = []
            
            for doc in docs:
                doc_data = doc.to_dict()
                if doc_data and doc_data.get("events"):
                    for event in doc_data["events"]:
                        if self._event_matches_filters(event, filters):
                            event_with_metadata = event.copy()
                            event_with_metadata["_document_id"] = doc.id
                            event_with_metadata["_timestamp"] = doc_data.get("timestamp")
                            event_with_metadata["_sender_id"] = doc_data.get("sender_id")
                            events.append(event_with_metadata)
                            
                            if len(events) >= limit:
                                break
                
                if len(events) >= limit:
                    break
            
            # Sort by confidence
            events.sort(key=lambda x: x.get('extractionConfidence', 0), reverse=True)
            
            logger.info(f"✅ Found {len(events)} matching events")
            return events[:limit]
            
        except Exception as e:
            logger.error(f"❌ Failed to search events: {e}")
            return []
    
    async def get_recent_events(self, limit: int = 5) -> List[Dict[str, Any]]:
        """Get recent events for general queries."""
        logger.info(f"Getting {limit} recent events")
        
        try:
            collection_ref = self.firestore_client.collection(self.collection)
            
            query = (collection_ref
                    .where("analysis_success", "==", True)
                    .order_by("timestamp", direction="DESCENDING")
                    .limit(limit * 2))
            
            docs = query.stream()
            events = []
            
            for doc in docs:
                doc_data = doc.to_dict()
                if doc_data and doc_data.get("events"):
                    for event in doc_data["events"]:
                        event_with_metadata = event.copy()
                        event_with_metadata["_document_id"] = doc.id
                        event_with_metadata["_timestamp"] = doc_data.get("timestamp")
                        events.append(event_with_metadata)
                        
                        if len(events) >= limit:
                            break
                
                if len(events) >= limit:
                    break
            
            logger.info(f"✅ Retrieved {len(events)} recent events")
            return events
            
        except Exception as e:
            logger.error(f"❌ Failed to get recent events: {e}")
            return []
    
    def _apply_date_filters(self, query, date_range: Tuple[str, str]):
        """Apply date filters to Firestore query."""
        start_date, end_date = date_range
        
        start_datetime = datetime.fromisoformat(start_date)
        end_datetime = datetime.fromisoformat(end_date) + timedelta(days=1)
        
        query = query.where("timestamp", ">=", start_datetime.isoformat())
        query = query.where("timestamp", "<=", end_datetime.isoformat())
        
        return query
    
    def _event_matches_filters(self, event: Dict[str, Any], filters: QueryFilter) -> bool:
        """Check if an event matches the given filters."""
        try:
            # Check venue filters
            if filters.venues and not self._matches_venue_filter(event, filters.venues):
                return False
            
            # Check price filters
            if filters.price_range and not self._matches_price_filter(event, filters.price_range):
                return False
            
            if filters.is_free is not None and not self._matches_free_filter(event, filters.is_free):
                return False
            
            # Check artist filters
            if filters.artists and not self._matches_artist_filter(event, filters.artists):
                return False
            
            # Check event type filters
            if filters.event_types and not self._matches_event_type_filter(event, filters.event_types):
                return False
            
            # Check keyword filters
            if filters.keywords and not self._matches_keyword_filter(event, filters.keywords):
                return False
            
            # Check date filters
            if filters.date_range and not self._matches_date_filter(event, filters.date_range):
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error matching event filters: {e}")
            return False
    
    def _matches_venue_filter(self, event: Dict[str, Any], venues: List[str]) -> bool:
        """Check if event matches venue filter."""
        venue_data = event.get('venue', {})
        if not venue_data:
            return False
        
        venue_name = venue_data.get('name', '').lower() if venue_data.get('name') else ''
        venue_address = venue_data.get('address', '').lower() if venue_data.get('address') else ''
        venue_details = venue_data.get('locationDetails', '').lower() if venue_data.get('locationDetails') else ''
        
        venue_text = f"{venue_name} {venue_address} {venue_details}"
        
        for venue_filter in venues:
            if venue_filter.lower() in venue_text:
                return True
        
        return False
    
    def _matches_price_filter(self, event: Dict[str, Any], price_range: Tuple[float, float]) -> bool:
        """Check if event matches price range filter."""
        price_data = event.get('price', {})
        if not price_data:
            return True
        
        min_price, max_price = price_range
        
        if price_data.get('isFree', False):
            return min_price == 0.0
        
        event_price_range = price_data.get('priceRange', [])
        if event_price_range and len(event_price_range) >= 2:
            event_min, event_max = event_price_range[0], event_price_range[1]
            if event_min is not None and event_max is not None:
                return not (event_min > max_price or event_max < min_price)
        
        return True
    
    def _matches_free_filter(self, event: Dict[str, Any], is_free: bool) -> bool:
        """Check if event matches free/paid filter."""
        price_data = event.get('price', {})
        if not price_data:
            return not is_free
        
        event_is_free = price_data.get('isFree', False)
        return event_is_free == is_free
    
    def _matches_artist_filter(self, event: Dict[str, Any], artists: List[str]) -> bool:
        """Check if event matches artist filter."""
        event_artists = event.get('artists', [])
        if not event_artists:
            return False
        
        event_artists_text = ' '.join(event_artists).lower()
        
        for artist_filter in artists:
            if artist_filter.lower() in event_artists_text:
                return True
        
        return False
    
    def _matches_event_type_filter(self, event: Dict[str, Any], event_types: List[str]) -> bool:
        """Check if event matches event type filter."""
        event_name = event.get('eventName', '').lower()
        full_text = event.get('fullExtractedText', '').lower()
        artists_text = ' '.join(event.get('artists', [])).lower()
        
        combined_text = f"{event_name} {full_text} {artists_text}"
        
        for event_type in event_types:
            if event_type.lower() in combined_text:
                return True
        
        return False
    
    def _matches_keyword_filter(self, event: Dict[str, Any], keywords: List[str]) -> bool:
        """Check if event matches general keyword filter."""
        searchable_fields = [
            event.get('eventName', ''),
            event.get('fullExtractedText', ''),
            ' '.join(event.get('artists', [])),
            event.get('venue', {}).get('name', '') if event.get('venue') else '',
        ]
        
        combined_text = ' '.join(searchable_fields).lower()
        
        for keyword in keywords:
            if keyword.lower() in combined_text:
                return True
        
        return False
    
    def _matches_date_filter(self, event: Dict[str, Any], date_range: Tuple[str, str]) -> bool:
        """Check if event matches date filter."""
        start_date_str, end_date_str = date_range
        
        date_data = event.get('date', {})
        if not date_data:
            return True
        
        try:
            filter_start = datetime.fromisoformat(start_date_str).date()
            filter_end = datetime.fromisoformat(end_date_str).date()
            
            event_start_str = date_data.get('startDate_iso_8601')
            event_end_str = date_data.get('endDate_iso_8601')
            
            if event_start_str:
                event_start = datetime.fromisoformat(event_start_str).date()
                event_end = datetime.fromisoformat(event_end_str).date() if event_end_str else event_start
                
                return not (event_start > filter_end or event_end < filter_start)
        
        except (ValueError, TypeError):
            return True
        
        return True


class ResponseGenerator:
    """Generates conversational responses using LLM."""
    
    def __init__(self):
        """Initialize the response generator."""
        self.openrouter_api_key = settings.OPENROUTER_API_KEY
        if not self.openrouter_api_key:
            raise ValueError("OPENROUTER_API_KEY environment variable not set")
    
    async def generate_event_summary(self, events: List[Dict[str, Any]], context: str = "poster_analysis") -> str:
        """Generate a conversational summary of extracted events."""
        logger.info(f"Generating summary for {len(events)} events")
        
        if not events:
            return "I analyzed your poster but didn't find any clear event information. Please try with a clearer image."
        
        try:
            # Prepare event data for LLM
            events_summary = []
            for event in events:
                event_summary = {
                    "name": event.get('eventName', 'Unknown Event'),
                    "venue": self._extract_venue_name(event.get('venue', {})),
                    "date": self._extract_date_text(event.get('date', {})),
                    "time": self._extract_time_text(event.get('time', {})),
                    "price": self._extract_price_text(event.get('price', {})),
                    "artists": event.get('artists', [])[:5],
                    "confidence": event.get('extractionConfidence', 0.0)
                }
                events_summary.append(event_summary)
            
            # Create prompt based on context
            if context == "poster_analysis":
                prompt = self._create_poster_analysis_prompt(events_summary)
            else:
                prompt = self._create_query_response_prompt(events_summary, context)
            
            # Generate response
            response = await self._call_openrouter(prompt)
            
            return response if response else self._fallback_event_summary(events)
            
        except Exception as e:
            logger.error(f"Failed to generate summary: {e}")
            return self._fallback_event_summary(events)
    
    async def generate_query_response(self, events: List[Dict[str, Any]], user_query: str) -> str:
        """Generate a conversational response to a user query about events."""
        logger.info(f"Generating response for query: {user_query}")
        
        if not events:
            return f"I couldn't find any events matching your query '{user_query}'. Try asking about different dates, venues, or artists!"
        
        try:
            # Prepare event data
            events_summary = []
            for event in events:
                event_summary = {
                    "name": event.get('eventName', 'Unknown Event'),
                    "venue": self._extract_venue_name(event.get('venue', {})),
                    "date": self._extract_date_text(event.get('date', {})),
                    "time": self._extract_time_text(event.get('time', {})),
                    "price": self._extract_price_text(event.get('price', {})),
                    "artists": event.get('artists', [])[:3],
                    "confidence": event.get('extractionConfidence', 0.0)
                }
                events_summary.append(event_summary)
            
            # Create query-specific prompt
            prompt = self._create_query_response_prompt(events_summary, user_query)
            
            # Generate response
            response = await self._call_openrouter(prompt)
            
            return response if response else self._fallback_query_response(events, user_query)
            
        except Exception as e:
            logger.error(f"Failed to generate query response: {e}")
            return self._fallback_query_response(events, user_query)
    
    def _extract_venue_name(self, venue_data: Dict[str, Any]) -> str:
        """Extract venue name from venue data."""
        if isinstance(venue_data, dict):
            return venue_data.get('name', 'Unknown Venue')
        return str(venue_data) if venue_data else 'Unknown Venue'
    
    def _extract_date_text(self, date_data: Dict[str, Any]) -> str:
        """Extract readable date from date data."""
        if isinstance(date_data, dict):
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
    
    def _extract_time_text(self, time_data: Dict[str, Any]) -> str:
        """Extract readable time from time data."""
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
    
    def _extract_price_text(self, price_data: Dict[str, Any]) -> str:
        """Extract readable price from price data."""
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
    
    def _create_poster_analysis_prompt(self, events_summary: List[Dict[str, Any]]) -> str:
        """Create prompt for poster analysis response."""
        return f"""You are a friendly event assistant. A user just sent you a poster image and you've extracted {len(events_summary)} event(s). 

Create a warm, conversational response that:
1. Confirms the event has been registered
2. Provides a natural summary of the key details
3. Uses emojis appropriately 
4. Keeps it concise (under 200 words)
5. Sounds human and enthusiastic

Event data:
{json.dumps(events_summary, indent=2)}

Generate a conversational WhatsApp message response:"""
    
    def _create_query_response_prompt(self, events_summary: List[Dict[str, Any]], user_query: str) -> str:
        """Create prompt for query response."""
        return f"""You are a helpful event assistant. A user asked: "{user_query}"

Based on the following events, provide a natural, conversational response that:
1. Directly answers their question
2. Highlights the most relevant events
3. Uses emojis appropriately
4. Keeps it concise and helpful
5. Sounds human and friendly

Available events:
{json.dumps(events_summary, indent=2)}

Generate a conversational WhatsApp response:"""
    
    async def _call_openrouter(self, prompt: str) -> str:
        """Call OpenRouter API for response generation."""
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.openrouter_api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "google/gemini-2.0-flash-exp:free",
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 300,
            "temperature": 0.7,
            "stream": False
        }
        
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status == 200:
                        data = await response.json()
                        content = data['choices'][0]['message']['content']
                        return content.strip()
                    else:
                        error_text = await response.text()
                        logger.error(f"OpenRouter API error {response.status}: {error_text}")
                        raise Exception(f"OpenRouter API error: {response.status}")
                        
            except Exception as e:
                logger.error(f"OpenRouter API call failed: {e}")
                raise
    
    def _fallback_event_summary(self, events: List[Dict[str, Any]]) -> str:
        """Fallback summary when AI generation fails."""
        if len(events) == 1:
            event = events[0]
            name = event.get('eventName', 'Unknown Event')
            venue = self._extract_venue_name(event.get('venue', {}))
            date = self._extract_date_text(event.get('date', {}))
            return f"✅ Event registered! I found: {name} at {venue} on {date}. The details have been saved to your events database."
        else:
            return f"✅ Events registered! I found {len(events)} events in your poster. All details have been saved to your events database."
    
    def _fallback_query_response(self, events: List[Dict[str, Any]], user_query: str) -> str:
        """Fallback response when AI generation fails."""
        if len(events) == 1:
            event = events[0]
            name = event.get('eventName', 'Unknown Event')
            venue = self._extract_venue_name(event.get('venue', {}))
            date = self._extract_date_text(event.get('date', {}))
            return f"I found 1 event: {name} at {venue} on {date}."
        else:
            return f"I found {len(events)} events matching your query. Here are the results from your events database."


@tool("search_events", args_schema=EventSearchInput)
async def search_events_tool(query: str, limit: int = 10) -> Dict[str, Any]:
    """
    Search the event database for events matching a natural language query.
    
    This tool parses natural language queries to understand user intent,
    then searches the Firestore database for matching events. It handles
    queries about dates, venues, artists, prices, and event types.
    
    Args:
        query: Natural language query about events (e.g., "jazz concerts this weekend")
        limit: Maximum number of events to return
        
    Returns:
        Dictionary containing:
            - success: Whether the search succeeded
            - count: Number of events found
            - events: List of matching event data
            - filters_applied: Parsed filters used in search
    """
    try:
        logger.info(f"TOOL: Searching for events with query: '{query}'")
        
        # Parse the query using LLM
        parser = QueryParser()
        filters = await parser.parse(query)
        
        # Search for events
        searcher = EventSearcher()
        
        if any([filters.event_types, filters.venues, filters.artists, 
                filters.date_range, filters.price_range]):
            events = await searcher.search_by_filters(filters, limit=limit)
        else:
            # General query - get recent events
            events = await searcher.get_recent_events(limit=limit)
        
        return {
            "success": True,
            "count": len(events),
            "events": events,
            "filters_applied": {
                "event_types": filters.event_types,
                "venues": filters.venues,
                "artists": filters.artists,
                "date_range": filters.date_range,
                "price_range": filters.price_range,
            }
        }
    except Exception as e:
        logger.error(f"Error in search_events_tool: {e}")
        return {
            "success": False,
            "error": str(e),
            "events": []
        }


@tool("generate_event_response", args_schema=ResponseGenerationInput)
async def generate_event_response_tool(events: List[Dict[str, Any]], query: str, context: str = "query_response") -> Dict[str, Any]:
    """
    Generate a conversational response about events.
    
    This tool uses LLM to create natural, friendly responses for the WhatsApp bot,
    summarizing event information in a conversational manner.
    
    Args:
        events: List of event data to summarize
        query: Original user query for context
        context: Type of response (poster_analysis or query_response)
        
    Returns:
        Dictionary containing:
            - success: Whether generation succeeded
            - response: Generated conversational response
            - event_count: Number of events summarized
    """
    try:
        logger.info(f"TOOL: Generating response for {len(events)} events")
        
        generator = ResponseGenerator()
        
        if context == "poster_analysis":
            response = await generator.generate_event_summary(events, context)
        else:
            response = await generator.generate_query_response(events, query)
        
        return {
            "success": True,
            "response": response,
            "event_count": len(events)
        }
    except Exception as e:
        logger.error(f"Error in generate_event_response_tool: {e}")
        return {
            "success": False,
            "error": str(e),
            "response": "I encountered an error generating a response. Please try again."
        }


async def is_conversational_query(message: str) -> bool:
    """
    Determine if a message is a conversational query about events using LLM.
    
    This function uses an LLM-based intent classifier to accurately identify
    event queries, replacing the brittle heuristic-based approach.
    
    Args:
        message: User message text
        
    Returns:
        True if it's an event query, False otherwise
    """
    try:
        classifier = IntentClassifier()
        intent = await classifier.classify(message)
        
        # Return True only for event queries
        return intent == UserIntent.EVENT_QUERY
        
    except Exception as e:
        logger.error(f"Error in intent classification: {e}")
        # Fallback to simple heuristic check
        return is_conversational_query_fallback(message)


def is_conversational_query_fallback(message: str) -> bool:
    """
    Fallback heuristic-based check for when LLM is unavailable.
    
    This is a simplified version for backward compatibility and fallback scenarios.
    
    Args:
        message: User message text
        
    Returns:
        True if it appears to be an event query
    """
    message_lower = message.lower().strip()
    
    # Quick check for obvious non-event queries
    non_event_starts = ['hello', 'hi', 'hey', 'start', 'help', 'thanks', 'thank you']
    if any(message_lower.startswith(word) for word in non_event_starts):
        return False
    
    # Check for event-related keywords
    event_keywords = [
        'event', 'concert', 'festival', 'party', 'show', 'performance',
        'techno', 'house', 'jazz', 'rock', 'music', 'band', 'artist',
        'tonight', 'weekend', 'tomorrow', 'venue', 'happening', 'playing'
    ]
    
    return any(keyword in message_lower for keyword in event_keywords)


# Synchronous wrapper for backward compatibility
def is_conversational_query_sync(message: str) -> bool:
    """
    Synchronous wrapper for is_conversational_query.
    
    This is for backward compatibility with synchronous code.
    Falls back to heuristic check when async cannot be used.
    
    Args:
        message: User message text
        
    Returns:
        True if it's an event query
    """
    # Use the fallback heuristic check for sync contexts
    return is_conversational_query_fallback(message)
