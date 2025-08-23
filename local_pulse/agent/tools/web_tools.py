"""
Web search tools for the Local Pulse agent.

These tools provide web search capabilities for gathering real-time information
about events, venues, and artists.
"""

from typing import Dict, Any, List
from langchain_core.tools import tool
from langchain_core.pydantic_v1 import BaseModel, Field
from langchain_community.tools.tavily_search import TavilySearchResults
from ...utils.logger import get_logger
import os

logger = get_logger()


class WebSearchInput(BaseModel):
    """Input schema for web search tool."""
    query: str = Field(description="Search query for web information")
    max_results: int = Field(default=3, description="Maximum number of search results to return")


def create_tavily_search_tool():
    """
    Create a Tavily search tool if API key is available.
    
    Returns:
        TavilySearchResults tool or None if API key not available
    """
    tavily_api_key = os.getenv("TAVILY_API_KEY")
    if tavily_api_key:
        return TavilySearchResults(
            max_results=3,
            api_key=tavily_api_key
        )
    return None


# Initialize Tavily tool if available
_tavily_tool = create_tavily_search_tool()


@tool("web_search", args_schema=WebSearchInput)
def web_search_tool(query: str, max_results: int = 3) -> Dict[str, Any]:
    """
    Search the web for real-time information about events, venues, or artists.
    
    This tool provides access to current web information that might not be in the
    event database. Use it for finding venue details, artist backgrounds, or
    recent event announcements.
    
    Args:
        query: Search query for web information
        max_results: Maximum number of results to return
        
    Returns:
        Dictionary containing search results and metadata
    """
    try:
        logger.info(f"TOOL: Web search for: '{query}'")
        
        if _tavily_tool:
            # Use Tavily for web search
            results = _tavily_tool.invoke({"query": query})
            
            # Format results for consistency
            formatted_results = []
            for result in results[:max_results]:
                formatted_results.append({
                    "title": result.get("title", ""),
                    "snippet": result.get("content", ""),
                    "url": result.get("url", ""),
                })
            
            return {
                "success": True,
                "query": query,
                "results": formatted_results,
                "count": len(formatted_results)
            }
        else:
            # Fallback if Tavily is not available
            logger.warning("Tavily API key not configured, returning mock results")
            return {
                "success": False,
                "error": "Web search not configured (TAVILY_API_KEY missing)",
                "query": query,
                "results": [],
                "count": 0
            }
            
    except Exception as e:
        logger.error(f"Error in web_search_tool: {e}")
        return {
            "success": False,
            "error": str(e),
            "query": query,
            "results": [],
            "count": 0
        }


@tool("search_venue_info")
def search_venue_info_tool(venue_name: str, location: str = "Amsterdam") -> Dict[str, Any]:
    """
    Search for detailed information about a specific venue.
    
    This specialized tool searches for venue-specific information like capacity,
    address, upcoming events, and contact details.
    
    Args:
        venue_name: Name of the venue to search for
        location: City or region where the venue is located
        
    Returns:
        Dictionary containing venue information
    """
    query = f"{venue_name} venue {location} capacity address events"
    result = web_search_tool(query, max_results=5)
    
    if result["success"]:
        return {
            "success": True,
            "venue_name": venue_name,
            "location": location,
            "search_results": result["results"]
        }
    else:
        return result


@tool("search_artist_info")  
def search_artist_info_tool(artist_name: str, genre: str = "") -> Dict[str, Any]:
    """
    Search for information about a specific artist or band.
    
    This specialized tool searches for artist information including genre,
    recent releases, tour dates, and social media presence.
    
    Args:
        artist_name: Name of the artist or band
        genre: Optional genre for more specific results
        
    Returns:
        Dictionary containing artist information
    """
    query = f"{artist_name} {genre} music artist tour dates albums"
    result = web_search_tool(query, max_results=5)
    
    if result["success"]:
        return {
            "success": True,
            "artist_name": artist_name,
            "genre": genre,
            "search_results": result["results"]
        }
    else:
        return result
