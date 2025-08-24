"""
Web search tools for the Local Pulse agent.

This module provides web search capabilities using the Tavily API,
following best practices for flexible, agent-driven search queries.
"""

from typing import Dict, Any, Optional, List
from langchain_core.tools import tool
from langchain_core.pydantic_v1 import BaseModel, Field
from tavily import TavilyClient
from ...utils.logger import get_logger
import os

logger = get_logger()


class WebSearchInput(BaseModel):
    """Input schema for web search tool."""
    query: str = Field(description="Search query for web information")
    max_results: int = Field(default=5, description="Maximum number of search results to return")


def create_tavily_client():
    """
    Create a Tavily client for web search.
    
    Returns:
        TavilyClient or None if API key not available
    """
    tavily_api_key = os.getenv("TAVILY_API_KEY")
    if not tavily_api_key:
        logger.warning("TAVILY_API_KEY not configured")
        return None
    
    return TavilyClient(api_key=tavily_api_key)


# Initialize the Tavily client
_tavily_client = create_tavily_client()


@tool("web_search", args_schema=WebSearchInput)
async def web_search_tool(query: str, max_results: int = 5) -> Dict[str, Any]:
    """
    Search the web for real-time information using the official Tavily integration.
    
    This tool provides access to current web information about events, venues, 
    artists, or any other topic. The agent can formulate its own search queries
    to find specific information like:
    - Venue addresses and details  
    - Artist genres and social media
    - Event announcements and details
    - General research about any topic
    
    The tool uses the official LangChain Tavily integration which provides
    better error handling, caching, and compatibility with LangGraph.
    
    Args:
        query: Search query - be specific and include relevant context
        max_results: Maximum number of results to return (default: 5)
        
    Returns:
        Dictionary containing:
            - success: Whether the search succeeded
            - query: The search query used
            - results: List of search results with title, content, URL
            - answer: AI-generated answer summarizing the results (if available)
            - count: Number of results returned
    """
    try:
        logger.info(f"TOOL: Web search for: '{query}'")
        
        if not _tavily_client:
            return {
                "success": False,
                "error": "Web search not configured (TAVILY_API_KEY missing)",
                "query": query,
                "results": [],
                "count": 0
            }
        
        # Perform the search using Tavily client
        # Using synchronous client in async context (Tavily doesn't have async support)
        import asyncio
        loop = asyncio.get_event_loop()
        raw_results = await loop.run_in_executor(
            None, 
            _tavily_client.search,
            query,
            {"max_results": max_results, "search_depth": "advanced", "include_answer": True}
        )
        
        # Format results for consistency
        formatted_results = []
        answer = raw_results.get("answer") if isinstance(raw_results, dict) else None
        
        if isinstance(raw_results, dict) and "results" in raw_results:
            # Extract search results
            for result in raw_results["results"][:max_results]:
                formatted_results.append({
                    "title": result.get("title", ""),
                    "content": result.get("content", ""),
                    "url": result.get("url", ""),
                    "score": result.get("score", 0.0)
                })
        
        response = {
            "success": True,
            "query": query,
            "results": formatted_results,
            "count": len(formatted_results)
        }
        
        if answer:
            response["answer"] = answer
        
        logger.info(f"✅ Web search returned {len(formatted_results)} results")
        return response
        
    except Exception as e:
        logger.error(f"Error in web_search_tool: {e}")
        return {
            "success": False,
            "error": str(e),
            "query": query,
            "results": [],
            "count": 0
        }


# Note: The specialized search_venue_info_tool and search_artist_info_tool have been
# deprecated in favor of the generic web_search_tool. The agent is intelligent enough
# to formulate its own specific queries for venues and artists, making these
# restrictive wrappers unnecessary and counterproductive.
#
# Instead of:
#   search_venue_info_tool("Paradiso", "Amsterdam")
# 
# The agent can now use:
#   web_search_tool("Paradiso venue Amsterdam address capacity opening hours")
#
# This gives the agent more flexibility to craft queries that get better results.