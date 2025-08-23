"""
Simplified API for the Local Pulse agent.

This module provides high-level functions that hide the complexity of the 
LangGraph implementation and make it easy to use the agent from scripts and applications.
"""

import asyncio
from typing import Dict, Any, List, Optional
from pathlib import Path

from .tools.analysis import _analyze_poster_impl
from .tools.enrichment import _enrich_event_data_impl
from .tools.conversation import search_events_tool, generate_event_response_tool
from .graphs.event_discovery import event_discovery_graph
from ..utils.logger import get_logger

logger = get_logger()


async def analyze_poster(image_path: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Analyze a poster image to extract event information.
    
    This is a simplified wrapper around the analyze_poster_tool that maintains
    backward compatibility with the old service-based API.
    
    Args:
        image_path: Path to the poster image
        config: Optional configuration dictionary
        
    Returns:
        Dictionary containing analysis results with events data
    """
    try:
        logger.info(f"🎯 Analyzing poster: {image_path}")
        
        # Ensure config has required OpenRouter API key
        if not config:
            config = {}
        
        if not config.get('openrouter_api_key'):
            import os
            config['openrouter_api_key'] = os.getenv('OPENROUTER_API_KEY')
            
        if not config['openrouter_api_key']:
            return {
                "success": False,
                "error": "OpenRouter API key is required for poster analysis",
                "events": []
            }
        
        # Call the implementation directly
        result = await _analyze_poster_impl(image_path, config)
        
        # Format response for backward compatibility
        return {
            "success": result.get("success", False),
            "events": result.get("events", []),
            "poster_count": result.get("poster_count", 0),
            "confidence": result.get("confidence", 0.0),
            "error": result.get("error"),
            "processing_time_seconds": 0,  # Tool doesn't track time currently
            "metadata": {
                "image_path": image_path,
                "analysis_timestamp": None
            }
        }
        
    except Exception as e:
        logger.error(f"Error in analyze_poster: {e}")
        return {
            "success": False,
            "error": str(e),
            "events": []
        }


async def enrich_event(event_data: Dict[str, Any], event_id: str) -> Dict[str, Any]:
    """
    Enrich event data with venue and artist information.
    
    This is a simplified wrapper around the enrich_event_data_tool.
    
    Args:
        event_data: Event data dictionary
        event_id: Unique identifier for the event
        
    Returns:
        Dictionary containing enrichment results
    """
    try:
        logger.info(f"🔍 Enriching event: {event_id}")
        
        # Call the implementation directly
        result = await _enrich_event_data_impl(event_data, event_id)
        
        return result
        
    except Exception as e:
        logger.error(f"Error in enrich_event: {e}")
        return {
            "success": False,
            "error": str(e),
            "enriched_venue": None,
            "enriched_artists": []
        }


async def search_events(query: str, limit: int = 10) -> Dict[str, Any]:
    """
    Search for events based on a natural language query.
    
    This is a simplified wrapper around the search_events_tool.
    
    Args:
        query: Natural language query
        limit: Maximum number of events to return
        
    Returns:
        Dictionary containing search results
    """
    try:
        logger.info(f"🔍 Searching events: {query}")
        
        # Call the tool directly
        result = await search_events_tool(query, limit)
        
        return result
        
    except Exception as e:
        logger.error(f"Error in search_events: {e}")
        return {
            "success": False,
            "error": str(e),
            "events": []
        }


async def handle_conversational_query(query: str) -> str:
    """
    Handle a conversational query about events using the full agent.
    
    This uses the event discovery graph to process queries with dynamic reasoning.
    
    Args:
        query: User's natural language query
        
    Returns:
        Conversational response string
    """
    try:
        logger.info(f"💬 Processing conversational query: {query}")
        
        # Invoke the agent graph
        initial_state = {
            "input": query,
            "messages": [],
            "intermediate_steps": [],
            "events_found": [],
            "query_filters": {},
            "needs_enrichment": False
        }
        
        # Run the graph
        result = await event_discovery_graph.ainvoke(initial_state)
        
        # Extract the output
        if result.get("output"):
            return result["output"]
        elif result.get("events_found"):
            # Generate a response for found events
            events = result["events_found"]
            response_result = await generate_event_response_tool(events, query)
            return response_result.get("response", "I found some events but couldn't generate a response.")
        else:
            return "I couldn't find any events matching your query. Try asking about different dates or venues!"
            
    except Exception as e:
        logger.error(f"Error in handle_conversational_query: {e}")
        return f"I encountered an error processing your query: {str(e)}"


# Export the main functions
__all__ = [
    'analyze_poster',
    'enrich_event',
    'search_events',
    'handle_conversational_query'
]
