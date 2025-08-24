"""
LLM-based query parser for natural language event queries.

This module replaces the brittle regex-based QueryParser with an intelligent
LLM-powered parser that can understand natural language queries robustly.
"""

import json
import logging
from typing import Optional, Tuple, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
import aiohttp

from ...app.core.config import settings
from ...utils.logger import get_logger

logger = get_logger()


class QueryFilter(BaseModel):
    """Structured query filter for event searches."""
    date_range: Optional[Tuple[str, str]] = Field(
        None, 
        description="Date range as (start_date, end_date) in ISO format"
    )
    venues: List[str] = Field(
        default_factory=list,
        description="List of venue names to search for"
    )
    price_range: Optional[Tuple[float, float]] = Field(
        None,
        description="Price range as (min_price, max_price)"
    )
    artists: List[str] = Field(
        default_factory=list,
        description="List of artist names to search for"
    )
    event_types: List[str] = Field(
        default_factory=list,
        description="Event type keywords (e.g., 'concert', 'techno', 'jazz')"
    )
    is_free: Optional[bool] = Field(
        None,
        description="Whether to filter for free events only"
    )
    keywords: List[str] = Field(
        default_factory=list,
        description="General keywords to search in event text"
    )
    
    model_config = ConfigDict(arbitrary_types_allowed=True)


class LLMQueryParser:
    """LLM-based parser for natural language event queries."""
    
    def __init__(self, openrouter_api_key: Optional[str] = None):
        """Initialize the LLM query parser."""
        self.api_key = openrouter_api_key or settings.OPENROUTER_API_KEY
        if not self.api_key:
            raise ValueError("OpenRouter API key is required for LLM query parsing")
        self.model = "google/gemini-2.5-flash-lite"  # Fast, cost-effective model
        self.openrouter_base_url = "https://openrouter.ai/api/v1"
    
    async def parse(self, query: str) -> QueryFilter:
        """
        Parse a natural language query into structured filters using LLM.
        
        Args:
            query: Natural language query about events
            
        Returns:
            QueryFilter object with extracted entities and constraints
        """
        logger.info(f"🤖 LLM parsing query: '{query}'")
        
        try:
            # Call LLM to extract structured data
            extracted_data = await self._extract_query_entities(query)
            
            if extracted_data:
                # Convert to QueryFilter
                filter_obj = self._convert_to_filter(extracted_data)
                logger.info(f"✅ LLM parsed filters: {filter_obj}")
                return filter_obj
            else:
                # Fallback to empty filter if LLM fails
                logger.warning("LLM extraction failed, returning empty filter")
                return QueryFilter()
                
        except Exception as e:
            logger.error(f"Error in LLM query parsing: {e}")
            # Return empty filter on error
            return QueryFilter()
    
    async def _extract_query_entities(self, query: str) -> Optional[Dict[str, Any]]:
        """Extract entities from query using LLM."""
        current_date = datetime.now().strftime("%Y-%m-%d")
        current_day = datetime.now().strftime("%A")
        current_year = datetime.now().year
        
        prompt = f"""You are an event query parser. Extract structured information from the user's query.

Current date: {current_date} ({current_day})
Current year: {current_year}

User query: "{query}"

Extract the following information and return ONLY a JSON object:

{{
  "date_range": {{
    "start_date": "YYYY-MM-DD or null",
    "end_date": "YYYY-MM-DD or null"
  }},
  "venues": ["venue names mentioned"],
  "artists": ["artist/band names mentioned"],
  "event_types": ["genres or event types like 'techno', 'jazz', 'concert', 'festival'],
  "price_constraints": {{
    "is_free": "boolean or null",
    "min_price": "number or null",
    "max_price": "number or null",
    "currency": "EUR or null"
  }},
  "keywords": ["other important keywords not captured above"]
}}

IMPORTANT RULES:
1. For relative dates like "this weekend", "tonight", "tomorrow", calculate actual dates
2. "This weekend" means the upcoming Saturday and Sunday
3. "This week" means from today to 7 days from now
4. "Next week" means 7-14 days from now
5. "This month" means from today until the end of current month
6. Extract venue names (e.g., "Paradiso", "Melkweg", "Ziggo Dome")
7. Extract artist names carefully (e.g., "Four Tet", "Bonobo")
8. Identify music genres and event types
9. "Free" or "gratis" means is_free = true
10. Price constraints like "under €30" means max_price = 30
11. Return ONLY the JSON object, no explanations"""
        
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,  # Low temperature for consistency
                "max_tokens": 500,
                "response_format": {"type": "json_object"}  # Force JSON output
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.openrouter_base_url}/chat/completions",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        content = result["choices"][0]["message"]["content"]
                        
                        # Parse JSON response
                        extracted = json.loads(content.strip())
                        return extracted
                    else:
                        error_text = await response.text()
                        logger.error(f"OpenRouter API error ({response.status}): {error_text}")
                        return None
                        
        except Exception as e:
            logger.error(f"Error calling OpenRouter API: {e}")
            return None
    
    def _convert_to_filter(self, extracted_data: Dict[str, Any]) -> QueryFilter:
        """Convert extracted data to QueryFilter object."""
        filter_obj = QueryFilter()
        
        # Convert date range
        date_info = extracted_data.get("date_range", {})
        if date_info:
            start = date_info.get("start_date")
            end = date_info.get("end_date")
            if start and end:
                filter_obj.date_range = (start, end)
            elif start:
                filter_obj.date_range = (start, start)
        
        # Convert venues
        venues = extracted_data.get("venues", [])
        if venues and isinstance(venues, list):
            filter_obj.venues = [v for v in venues if v and isinstance(v, str)]
        
        # Convert artists
        artists = extracted_data.get("artists", [])
        if artists and isinstance(artists, list):
            filter_obj.artists = [a for a in artists if a and isinstance(a, str)]
        
        # Convert event types
        event_types = extracted_data.get("event_types", [])
        if event_types and isinstance(event_types, list):
            filter_obj.event_types = [et for et in event_types if et and isinstance(et, str)]
        
        # Convert price constraints
        price_info = extracted_data.get("price_constraints", {})
        if price_info:
            is_free = price_info.get("is_free")
            if is_free is not None:
                filter_obj.is_free = bool(is_free)
            
            min_price = price_info.get("min_price")
            max_price = price_info.get("max_price")
            if min_price is not None or max_price is not None:
                min_val = float(min_price) if min_price is not None else 0.0
                max_val = float(max_price) if max_price is not None else float('inf')
                filter_obj.price_range = (min_val, max_val)
        
        # Convert keywords
        keywords = extracted_data.get("keywords", [])
        if keywords and isinstance(keywords, list):
            filter_obj.keywords = [k for k in keywords if k and isinstance(k, str)][:5]
        
        return filter_obj
