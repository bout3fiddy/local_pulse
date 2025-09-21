"""
Tavily API Extractor - Web Search and Information Retrieval

Purpose:
    Standalone utility for querying the Tavily API to retrieve web search results
    and structured information. Provides a simple interface for web research tasks
    with comprehensive error handling and response validation.

Critical Components:
    - TavilyExtractor: Main class handling API communication and response processing
    - extract_information(): Primary method for executing search queries
    - Response validation and error handling for network and API failures
    - Environment-based configuration using python-dotenv

Navigation Guide:
    1. Start with TavilyExtractor.extract_information() for main functionality
    2. Configuration loaded from .env file (TAVILY_API_KEY required)
    3. Error handling in _handle_api_error() for different failure modes
    4. Response structure documented in extract_information() docstring

Design Decisions:
    - Simple functional approach over complex OOP patterns
    - Synchronous API calls for simplicity (async not required for this use case)
    - Comprehensive logging for debugging and monitoring
    - Graceful error handling with informative error messages
    - Environment-based configuration for security
    - Lightweight core with optional Rich display via utilities

Dependencies:
    - Used by: Research agents, information gathering workflows
    - Depends on: tavily-python, python-dotenv, logging
    - External: Tavily API service (requires API key)

Example Usage:
    from de_onderbuik.tavily_extractor import TavilyExtractor
    
    extractor = TavilyExtractor()
    results = extractor.extract_information("Python web scraping best practices")
    print(f"Found {len(results.get('results', []))} results")

Performance Notes:
    - API response time: ~1-3 seconds depending on query complexity
    - Rate limits: Depends on Tavily API plan (typically 100-1000 requests/month)
    - Memory usage: ~1-5MB per request depending on result size
"""

import logging
import os
import json
import time
from typing import Dict, List, Optional, Any, Union
from dotenv import load_dotenv

from tavily import TavilyClient
from de_onderbuik.utils.cost_calculator import (
    get_global_cost_tracker, 
    APIProvider, 
    CostCalculationError
)

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_MAX_RESULTS = 20  # Maximum allowed by Tavily
DEFAULT_SEARCH_DEPTH = "advanced"  # Use advanced for maximum information
DEFAULT_CHUNKS_PER_SOURCE = 5  # More chunks for comprehensive content
API_TIMEOUT_SECONDS = 60


class TavilyAPIError(Exception):
    """Base exception for Tavily API related errors."""
    pass


class TavilyConfigurationError(TavilyAPIError):
    """Raised when Tavily API configuration is invalid."""
    pass


class TavilyExtractor:
    """
    Tavily API client for web search and information extraction.
    
    Provides a simple interface to query the Tavily API and retrieve
    structured web search results with proper error handling.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Tavily extractor with API configuration.
        
        @param api_key: Tavily API key (defaults to TAVILY_API_KEY env var)
        @type api_key: Optional[str]
        @raises: TavilyConfigurationError if API key is not provided
        """
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")
        
        if not self.api_key:
            raise TavilyConfigurationError(
                "Tavily API key is required. Set TAVILY_API_KEY environment variable "
                "or pass api_key parameter."
            )
        
        try:
            self.client = TavilyClient(api_key=self.api_key)
            
            # Initialize cost tracking
            self.cost_tracker = get_global_cost_tracker()
            
            logger.info("Tavily client initialized successfully")
        except Exception as e:
            logger.exception(f"Failed to initialize Tavily client: {e}")
            raise TavilyConfigurationError(f"Failed to initialize Tavily client: {e}") from e
    
    def extract_maximum_information(
        self,
        query: str,
        max_results: int = DEFAULT_MAX_RESULTS,
        search_depth: str = DEFAULT_SEARCH_DEPTH,
        topic: str = "general",
        chunks_per_source: int = DEFAULT_CHUNKS_PER_SOURCE,
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None,
        country: Optional[str] = None,
        days: Optional[int] = None,
        time_range: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract MAXIMUM information from web using ALL Tavily API parameters.
        
        @param query: Search query string
        @type query: str
        @param max_results: Maximum number of results (0-20)
        @type max_results: int
        @param search_depth: Search depth ("basic" or "advanced")
        @type search_depth: str
        @param topic: Search category ("general", "news", "finance")
        @type topic: str
        @param chunks_per_source: Max relevant chunks per source (advanced only)
        @type chunks_per_source: int
        @param include_domains: Domains to specifically include
        @type include_domains: Optional[List[str]]
        @param exclude_domains: Domains to specifically exclude
        @type exclude_domains: Optional[List[str]]
        @param country: Country to boost results from
        @type country: Optional[str]
        @param days: Days back for news results
        @type days: Optional[int]
        @param time_range: Time range ("day", "week", "month", "year")
        @type time_range: Optional[str]
        @param start_date: Start date (YYYY-MM-DD)
        @type start_date: Optional[str]
        @param end_date: End date (YYYY-MM-DD)
        @type end_date: Optional[str]
        @return: Comprehensive structured search results with ALL available data
        @rtype: Dict[str, Any]
        @raises: TavilyAPIError for API-related failures
        """
        if not query or not query.strip():
            raise TavilyAPIError("Query cannot be empty")
        
        logger.info(
            f"Executing comprehensive Tavily search",
            extra={
                "query": query,
                "max_results": max_results,
                "search_depth": search_depth,
                "topic": topic,
                "chunks_per_source": chunks_per_source,
                "include_domains": include_domains,
                "exclude_domains": exclude_domains
            }
        )
        
        try:
            import time
            start_time = time.time()
            
            # Build search parameters with ALL available options
            search_params = {
                "query": query,
                "max_results": max_results,
                "search_depth": search_depth,
                "topic": topic,
                "include_answer": "advanced",  # Most detailed answer
                "include_raw_content": "markdown",  # Full content in markdown
                "include_images": True,
                "include_favicon": True,
                "timeout": API_TIMEOUT_SECONDS
            }
            
            # Add advanced search parameters if using advanced depth
            if search_depth == "advanced":
                search_params["chunks_per_source"] = chunks_per_source
            
            # Add optional parameters if provided
            if include_domains:
                search_params["include_domains"] = include_domains
            if exclude_domains:
                search_params["exclude_domains"] = exclude_domains
            if country:
                search_params["country"] = country
            if topic == "news":
                if days:
                    search_params["days"] = days
                if time_range:
                    search_params["time_range"] = time_range
                if start_date:
                    search_params["start_date"] = start_date
                if end_date:
                    search_params["end_date"] = end_date
            
            # Execute comprehensive search
            response = self.client.search(**search_params)
            response_time = time.time() - start_time
            
            # Calculate and track cost for search operation
            try:
                cost = self.cost_tracker.calculate_tavily_cost(
                    operation="search",
                    search_depth=search_depth,
                    plan="researcher_plan"  # Default plan
                )
                
                # Track the API call
                self.cost_tracker.track_api_call(
                    provider=APIProvider.TAVILY,
                    cost=cost,
                    metadata={
                        "operation": "search",
                        "query": query[:100],  # Truncate for privacy
                        "search_depth": search_depth,
                        "max_results": max_results,
                        "topic": topic
                    },
                    duration_ms=response_time * 1000,
                    success=True
                )
                
                logger.info(f"Tavily search completed (cost: ${cost:.6f}, {response_time:.2f}s)")
                
            except CostCalculationError as e:
                logger.warning(f"Failed to calculate Tavily search cost: {e}")
            
            # Enhance response with metadata and consolidation
            consolidated_data = self._consolidate_information(response, query, response_time)
            
            logger.info(
                f"Comprehensive Tavily search completed",
                extra={
                    "query": query,
                    "results_count": len(consolidated_data.get("search_results", [])),
                    "response_time_ms": int(response_time * 1000),
                    "total_urls": len(consolidated_data.get("all_urls", [])),
                    "total_images": len(consolidated_data.get("all_images", [])),
                    "has_answer": bool(consolidated_data.get("ai_answer")),
                    "raw_content_size": sum(len(r.get("raw_content") or "") for r in consolidated_data.get("search_results", []))
                }
            )
            
            return consolidated_data
            
        except Exception as e:
            logger.exception(
                f"Comprehensive Tavily API request failed",
                extra={
                    "query": query,
                    "error_type": type(e).__name__,
                    "search_params": search_params
                }
            )
            raise TavilyAPIError(f"Failed to execute comprehensive Tavily search: {e}") from e
    
    def get_search_context(
        self,
        query: str,
        max_results: int = 3
    ) -> str:
        """
        Get a concise text summary for a search query.
        
        @param query: Search query string
        @type query: str
        @param max_results: Maximum number of sources to use
        @type max_results: int
        @return: Concatenated text context from search results
        @rtype: str
        @raises: TavilyAPIError for API-related failures
        """
        try:
            response = self.client.get_search_context(
                query=query,
                max_tokens=4000,
                max_results=max_results
            )
            
            logger.info(
                f"Retrieved search context",
                extra={
                    "query": query,
                    "context_length": len(response) if response else 0,
                    "max_results": max_results
                }
            )
            
            return response or ""
            
        except Exception as e:
            logger.exception(
                f"Failed to get search context",
                extra={
                    "query": query,
                    "error_type": type(e).__name__
                }
            )
            raise TavilyAPIError(f"Failed to get search context: {e}") from e

    def _consolidate_information(self, response: Dict[str, Any], query: str, response_time: float) -> Dict[str, Any]:
        """
        Consolidate all information from Tavily response into comprehensive JSON.
        
        @param response: Raw Tavily API response
        @param query: Original search query
        @param response_time: Time taken for the request
        @return: Consolidated information dictionary
        """
        consolidated = {
            "query": query,
            "response_time": response_time,
            "search_metadata": {
                "timestamp": self._get_current_timestamp(),
                "api_version": "tavily",
                "search_depth": response.get("search_depth", "unknown"),
                "total_results": len(response.get("results", [])),
                "has_ai_answer": bool(response.get("answer")),
                "has_images": bool(response.get("images")),
                "has_follow_up_questions": bool(response.get("follow_up_questions"))
            }
        }
        
        # AI-generated answer
        if response.get("answer"):
            consolidated["ai_answer"] = {
                "content": response["answer"],
                "type": "advanced" if isinstance(response.get("answer"), str) else "basic",
                "word_count": len(response["answer"].split()) if response["answer"] else 0
            }
        
        # Process search results with full information
        consolidated["search_results"] = []
        all_urls = set()
        all_images = set()
        all_domains = set()
        total_content_length = 0
        
        for result in response.get("results", []):
            processed_result = {
                "title": result.get("title", ""),
                "url": result.get("url", ""),
                "content": result.get("content", ""),
                "raw_content": result.get("raw_content", ""),
                "score": result.get("score", 0.0),
                "published_date": result.get("published_date"),
                "favicon": result.get("favicon"),
                "metadata": {
                    "content_length": len(result.get("content") or ""),
                    "raw_content_length": len(result.get("raw_content") or ""),
                    "domain": self._extract_domain(result.get("url", "")),
                    "has_raw_content": bool(result.get("raw_content")),
                    "content_type": "markdown" if result.get("raw_content") else "snippet"
                }
            }
            
            consolidated["search_results"].append(processed_result)
            
            # Collect unique information
            if result.get("url"):
                all_urls.add(result["url"])
                all_domains.add(self._extract_domain(result["url"]))
            
            total_content_length += len(result.get("content") or "") + len(result.get("raw_content") or "")
        
        # Process images with descriptions
        if response.get("images"):
            consolidated["images"] = []
            for img in response["images"]:
                if isinstance(img, dict):
                    consolidated["images"].append({
                        "url": img.get("url", ""),
                        "description": img.get("description", ""),
                        "alt_text": img.get("alt_text", "")
                    })
                    all_images.add(img.get("url", ""))
                else:
                    consolidated["images"].append({"url": str(img), "description": "", "alt_text": ""})
                    all_images.add(str(img))
        
        # Additional images from regular images field
        for img_url in response.get("images", []):
            if isinstance(img_url, str):
                all_images.add(img_url)
        
        # Follow-up questions
        consolidated["follow_up_questions"] = response.get("follow_up_questions", [])
        
        # Consolidated unique information
        consolidated["consolidated_data"] = {
            "all_urls": sorted(list(all_urls)),
            "all_images": sorted(list(all_images)),
            "unique_domains": sorted(list(all_domains)),
            "total_content_length": total_content_length,
            "statistics": {
                "unique_urls": len(all_urls),
                "unique_images": len(all_images),
                "unique_domains": len(all_domains),
                "avg_score": sum(r.get("score", 0) for r in response.get("results", [])) / len(response.get("results", [])) if response.get("results") else 0,
                "content_sources_with_raw": sum(1 for r in response.get("results", []) if r.get("raw_content")),
                "total_words": sum(len((r.get("content") or "").split()) + len((r.get("raw_content") or "").split()) for r in response.get("results", []))
            }
        }
        
        # Raw API response for reference
        consolidated["raw_api_response"] = response
        
        return consolidated

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        if not url:
            return ""
        try:
            from urllib.parse import urlparse
            return urlparse(url).netloc
        except Exception:
            return ""

    def _get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format."""
        from datetime import datetime
        return datetime.now().isoformat()

    def extract_information(
        self,
        query: str,
        max_results: int = 5,
        search_depth: str = "basic",
        include_answer: bool = True,
        include_raw_content: bool = False
    ) -> Dict[str, Any]:
        """
        Backward compatibility method - calls extract_maximum_information with basic params.
        """
        return self.extract_maximum_information(
            query=query,
            max_results=max_results,
            search_depth=search_depth
        )
    
    def extract_url_content(
        self,
        urls: Union[str, List[str]],
        extract_depth: str = "advanced",
        format_type: str = "markdown",
        include_images: bool = False,
        include_favicon: bool = True,
        timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Extract content from specific URLs using Tavily Extract API.
        
        Perfect for extracting detailed content from event websites found in posters.
        
        @param urls: Single URL string or list of URLs to extract content from
        @type urls: Union[str, List[str]]
        @param extract_depth: Extraction depth ("basic" or "advanced")
        @type extract_depth: str
        @param format_type: Content format ("markdown" or "text")
        @type format_type: str
        @param include_images: Whether to include extracted images
        @type include_images: bool
        @param include_favicon: Whether to include favicon URLs
        @type include_favicon: bool
        @param timeout: Timeout in seconds (1-60, defaults based on depth)
        @type timeout: Optional[float]
        @return: Extracted content with success/failure results
        @rtype: Dict[str, Any]
        @raises: TavilyAPIError for API-related failures
        """
        # Normalize input to list
        if isinstance(urls, str):
            url_list = [urls]
        else:
            url_list = urls
        
        if not url_list:
            raise TavilyAPIError("No URLs provided for extraction")
        
        logger.info(f"Extracting content from {len(url_list)} URLs using Tavily Extract API")
        
        try:
            import time
            start_time = time.time()
            
            # Build extraction parameters
            extract_params = {
                "urls": url_list,
                "extract_depth": extract_depth,
                "format": format_type,
                "include_images": include_images,
                "include_favicon": include_favicon
            }
            
            # Add timeout if specified
            if timeout is not None:
                if not (1.0 <= timeout <= 60.0):
                    raise TavilyAPIError("Timeout must be between 1.0 and 60.0 seconds")
                extract_params["timeout"] = timeout
            
            # Make API call
            response = self.client.extract(**extract_params)
            
            end_time = time.time()
            processing_time = end_time - start_time
            
            # Process and validate response
            if not isinstance(response, dict):
                raise TavilyAPIError(f"Invalid API response format: {type(response)}")
            
            results = response.get("results", [])
            failed_results = response.get("failed_results", [])
            
            # Calculate and track cost
            try:
                cost = self.cost_tracker.calculate_tavily_cost(
                    operation="extract",
                    search_depth=extract_depth,
                    url_count=len(results),  # Use successful extractions
                    plan="researcher_plan"
                )
                
                # Track the API call
                self.cost_tracker.track_api_call(
                    provider=APIProvider.TAVILY,
                    cost=cost,
                    metadata={
                        "operation": "extract",
                        "extract_depth": extract_depth,
                        "url_count": len(url_list),
                        "successful_extractions": len(results),
                        "failed_extractions": len(failed_results),
                        "format": format_type
                    },
                    duration_ms=processing_time * 1000,
                    success=True
                )
                
                logger.info(
                    f"URL extraction completed (cost: ${cost:.6f})",
                    extra={
                        "successful_extractions": len(results),
                        "failed_extractions": len(failed_results),
                        "processing_time_seconds": processing_time,
                        "total_content_chars": sum(len(r.get("raw_content", "")) for r in results),
                        "cost": cost
                    }
                )
                
            except CostCalculationError as e:
                logger.warning(f"Failed to calculate Tavily cost: {e}")
                
                logger.info(
                    f"URL extraction completed",
                    extra={
                        "successful_extractions": len(results),
                        "failed_extractions": len(failed_results),
                        "processing_time_seconds": processing_time,
                        "total_content_chars": sum(len(r.get("raw_content", "")) for r in results)
                    }
                )
            
            return {
                "results": results,
                "failed_results": failed_results,
                "successful_count": len(results),
                "failed_count": len(failed_results),
                "processing_time": processing_time,
                "request_id": response.get("request_id"),
                "response_time": response.get("response_time", processing_time)
            }
            
        except Exception as e:
            error_msg = f"Failed to extract URL content: {e}"
            logger.error(error_msg)
            raise TavilyAPIError(error_msg) from e
    
    def crawl_website(
        self,
        base_url: str,
        instructions: Optional[str] = None,
        max_depth: int = 1,
        max_breadth: int = 10,
        limit: int = 20,
        extract_depth: str = "advanced",
        format_type: str = "markdown",
        include_images: bool = False,
        include_favicon: bool = True,
        select_paths: Optional[List[str]] = None,
        exclude_paths: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Crawl a website comprehensively using Tavily Crawl API.
        
        Perfect for exploring event websites to find all relevant pages and content.
        
        @param base_url: Root URL to begin crawling
        @type base_url: str
        @param instructions: Natural language instructions for focused crawling
        @type instructions: Optional[str]
        @param max_depth: Maximum crawl depth from base URL
        @type max_depth: int
        @param max_breadth: Maximum links to follow per page
        @type max_breadth: int
        @param limit: Total number of pages to process
        @type limit: int
        @param extract_depth: Extraction depth ("basic" or "advanced")
        @type extract_depth: str
        @param format_type: Content format ("markdown" or "text")
        @type format_type: str
        @param include_images: Whether to include images in results
        @type include_images: bool
        @param include_favicon: Whether to include favicon URLs
        @type include_favicon: bool
        @param select_paths: Regex patterns for path inclusion
        @type select_paths: Optional[List[str]]
        @param exclude_paths: Regex patterns for path exclusion
        @type exclude_paths: Optional[List[str]]
        @return: Comprehensive crawl results with all discovered content
        @rtype: Dict[str, Any]
        @raises: TavilyAPIError for API-related failures
        """
        if not base_url or not base_url.strip():
            raise TavilyAPIError("Base URL is required for crawling")
        
        logger.info(f"Crawling website: {base_url} with instructions: {instructions}")
        
        try:
            import time
            start_time = time.time()
            
            # Build crawl parameters
            crawl_params = {
                "url": base_url,
                "max_depth": max_depth,
                "max_breadth": max_breadth,
                "limit": limit,
                "extract_depth": extract_depth,
                "format": format_type,
                "include_images": include_images,
                "include_favicon": include_favicon,
                "allow_external": False  # Focus on the target website
            }
            
            # Add optional parameters
            if instructions:
                crawl_params["instructions"] = instructions
            if select_paths:
                crawl_params["select_paths"] = select_paths
            if exclude_paths:
                crawl_params["exclude_paths"] = exclude_paths
            
            # Make API call
            response = self.client.crawl(**crawl_params)
            
            end_time = time.time()
            processing_time = end_time - start_time
            
            # Process and validate response
            if not isinstance(response, dict):
                raise TavilyAPIError(f"Invalid API response format: {type(response)}")
            
            results = response.get("results", [])
            base_url_result = response.get("base_url", base_url)
            
            logger.info(
                f"Website crawl completed",
                extra={
                    "pages_crawled": len(results),
                    "processing_time_seconds": processing_time,
                    "total_content_chars": sum(len(r.get("raw_content", "")) for r in results),
                    "base_url": base_url_result
                }
            )
            
            return {
                "base_url": base_url_result,
                "results": results,
                "pages_crawled": len(results),
                "processing_time": processing_time,
                "request_id": response.get("request_id"),
                "response_time": response.get("response_time", processing_time),
                "instructions_used": instructions
            }
            
        except Exception as e:
            error_msg = f"Failed to crawl website: {e}"
            logger.error(error_msg)
            raise TavilyAPIError(error_msg) from e


def display_rich_results(consolidated_data: Dict[str, Any]) -> None:
    """
    Display comprehensive results using rich formatting.
    
    @param consolidated_data: Consolidated information dictionary
    """
    from de_onderbuik.utils.rich_utils import get_console, print_panel, print_table
    
    console = get_console()
    if not console:
        # Fallback to simple display
        query = consolidated_data.get("query", "")
        stats = consolidated_data.get("consolidated_data", {}).get("statistics", {})
        print(f"\nSearch Results for: '{query}'")
        print(f"Response Time: {consolidated_data.get('response_time', 0):.2f}s")
        print(f"Results: {stats.get('unique_urls', 0)} URLs, {stats.get('unique_images', 0)} Images")
        
        if consolidated_data.get("ai_answer"):
            print(f"\nAI Answer:\n{consolidated_data['ai_answer']['content']}")
        
        return
    
    # Rich display
    from rich.table import Table
    from rich.panel import Panel
    
    query = consolidated_data.get("query", "")
    stats = consolidated_data.get("consolidated_data", {}).get("statistics", {})
    
    # Main summary panel
    summary_text = (
        f"🎯 [bold]Query:[/bold] {query}\n"
        f"⚡ [bold]Response Time:[/bold] {consolidated_data.get('response_time', 0):.2f}s\n"
        f"📊 [bold]Results:[/bold] {stats.get('unique_urls', 0)} URLs, "
        f"{stats.get('unique_images', 0)} Images, {stats.get('unique_domains', 0)} Domains\n"
        f"📝 [bold]Content:[/bold] {stats.get('total_words', 0):,} words, "
        f"{stats.get('content_sources_with_raw', 0)} with full content\n"
        f"🎯 [bold]Avg Score:[/bold] {stats.get('avg_score', 0):.3f}"
    )
    
    console.print(Panel(summary_text, title="📋 Search Summary", border_style="green"))
    
    # AI Answer
    if consolidated_data.get("ai_answer"):
        ai_answer = consolidated_data["ai_answer"]
        console.print(Panel(
            f"[bold blue]{ai_answer['content']}[/bold blue]\n\n"
            f"[dim]Type: {ai_answer['type']} | Words: {ai_answer['word_count']}[/dim]",
            title="🤖 AI Generated Answer",
            border_style="blue"
        ))
    
    # Search Results Table
    if consolidated_data.get("search_results"):
        table = Table(title="🔍 Search Results", show_header=True, header_style="bold magenta")
        table.add_column("#", style="dim", width=3)
        table.add_column("Title", style="bold", min_width=20)
        table.add_column("Domain", style="cyan", width=20)
        table.add_column("Score", justify="right", width=6)
        table.add_column("Content", width=15)
        table.add_column("Raw", justify="center", width=4)
        
        for i, result in enumerate(consolidated_data["search_results"][:10], 1):  # Show top 10
            title = result.get("title", "")[:50] + "..." if len(result.get("title", "")) > 50 else result.get("title", "")
            domain = result.get("metadata", {}).get("domain", "")[:18]
            score = f"{result.get('score', 0):.3f}"
            content_len = f"{result.get('metadata', {}).get('content_length', 0)}"
            has_raw = "✓" if result.get("metadata", {}).get("has_raw_content") else "✗"
            
            table.add_row(str(i), title, domain, score, content_len, has_raw)
        
        console.print(table)
    
    # Follow-up Questions
    if consolidated_data.get("follow_up_questions"):
        questions_text = "\n".join([
            f"❓ {q}" for q in consolidated_data["follow_up_questions"]
        ])
        console.print(Panel(questions_text, title="🤔 Follow-up Questions", border_style="magenta"))
    
    # Statistics Panel
    stats_text = (
        f"📈 [bold]Unique URLs:[/bold] {stats.get('unique_urls', 0)}\n"
        f"🌐 [bold]Unique Domains:[/bold] {stats.get('unique_domains', 0)}\n"
        f"🖼️  [bold]Unique Images:[/bold] {stats.get('unique_images', 0)}\n"
        f"📝 [bold]Total Words:[/bold] {stats.get('total_words', 0):,}\n"
        f"📄 [bold]Full Content Sources:[/bold] {stats.get('content_sources_with_raw', 0)}\n"
        f"📊 [bold]Average Relevance:[/bold] {stats.get('avg_score', 0):.3f}"
    )
    
    console.print(Panel(stats_text, title="📊 Detailed Statistics", border_style="cyan"))


def main():
    """
    Enhanced command-line interface for comprehensive Tavily extraction.
    
    Usage: python tavily_extractor.py [query]
           python tavily_extractor.py --json [query]  # JSON output only
    """
    import sys
    from de_onderbuik.utils.rich_utils import setup_rich_logging, print_panel, print_error
    
    # Configure logging for CLI usage
    setup_rich_logging()
    
    try:
        extractor = TavilyExtractor()
        
        # Check for JSON-only flag
        json_only = "--json" in sys.argv
        if json_only:
            sys.argv.remove("--json")
        
        # Interactive mode or command line argument
        if len(sys.argv) > 1:
            query = " ".join(sys.argv[1:])
        else:
            if not json_only:
                print_panel(
                    "🔍 [bold blue]Enhanced Tavily Information Extractor[/bold blue]\n"
                    "Extract maximum information from web searches with beautiful formatting",
                    title="Welcome to Tavily Extractor"
                )
            query = input("Enter your search query: ").strip() if not json_only else ""
        
        if not query:
            if not json_only:
                print_error("No query provided. Exiting.")
            return
        
        # Execute comprehensive search
        results = extractor.extract_maximum_information(
            query=query,
            max_results=20,  # Maximum information
            search_depth="advanced"  # Most comprehensive
        )
        
        # JSON output for programmatic use
        if json_only:
            print(json.dumps(results, indent=2, ensure_ascii=False))
        else:
            # Display rich results
            display_rich_results(results)
            
            # Also save JSON to file
            import tempfile
            import os
            
            json_filename = f"tavily_results_{query.replace(' ', '_')[:50]}.json"
            json_path = os.path.join(tempfile.gettempdir(), json_filename)
            
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            
            print_panel(
                f"💾 [bold green]Complete JSON saved to:[/bold green]\n"
                f"[cyan]{json_path}[/cyan]\n\n"
                f"📊 [bold]Total Data Points:[/bold]\n"
                f"• URLs: {len(results.get('consolidated_data', {}).get('all_urls', []))}\n"
                f"• Images: {len(results.get('consolidated_data', {}).get('all_images', []))}\n"
                f"• Words: {results.get('consolidated_data', {}).get('statistics', {}).get('total_words', 0):,}\n"
                f"• Raw Content Sources: {results.get('consolidated_data', {}).get('statistics', {}).get('content_sources_with_raw', 0)}",
                title="🎯 Extraction Complete",
                style="green"
            )
        
    except TavilyConfigurationError as e:
        if json_only:
            print(json.dumps({"error": "configuration", "message": str(e)}, indent=2))
        else:
            print_error(f"Configuration Error: {e}")
            print_error("Please ensure TAVILY_API_KEY is set in your .env file")
        sys.exit(1)
    except TavilyAPIError as e:
        if json_only:
            print(json.dumps({"error": "api", "message": str(e)}, indent=2))
        else:
            print_error(f"API Error: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        if not json_only:
            print_error("Search cancelled by user")
        sys.exit(0)
    except Exception as e:
        if json_only:
            print(json.dumps({"error": "unexpected", "message": str(e)}, indent=2))
        else:
            print_error(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()