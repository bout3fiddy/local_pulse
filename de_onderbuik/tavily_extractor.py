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
from typing import Dict, List, Optional, Any, Union
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from tavily import TavilyClient

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Rich console for beautiful output
console = Console()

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
            logger.info("Tavily client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Tavily client: {e}")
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
        end_date: Optional[str] = None,
        display_results: bool = True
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
        @param display_results: Whether to display rich formatted results
        @type display_results: bool
        @return: Comprehensive structured search results with ALL available data
        @rtype: Dict[str, Any]
        @raises: TavilyAPIError for API-related failures
        """
        if not query or not query.strip():
            raise TavilyAPIError("Query cannot be empty")
        
        if display_results:
            console.print(Panel.fit(
                f"🔍 [bold blue]Extracting Maximum Information[/bold blue]\n"
                f"Query: [yellow]{query}[/yellow]\n"
                f"Search Depth: [green]{search_depth}[/green] | "
                f"Max Results: [cyan]{max_results}[/cyan] | "
                f"Topic: [magenta]{topic}[/magenta]",
                title="Tavily Search Configuration"
            ))
        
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
            if display_results:
                with console.status("[bold green]Searching with Tavily API..."):
                    response = self.client.search(**search_params)
            else:
                response = self.client.search(**search_params)
            
            response_time = time.time() - start_time
            
            # Enhance response with metadata and consolidation
            consolidated_data = self._consolidate_information(response, query, response_time)
            
            if display_results:
                self._display_rich_results(consolidated_data)
            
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

    def _display_rich_results(self, consolidated_data: Dict[str, Any]) -> None:
        """
        Display comprehensive results using rich formatting.
        
        @param consolidated_data: Consolidated information dictionary
        """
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
        
        # Images
        if consolidated_data.get("images"):
            images_text = "\n".join([
                f"• [link={img.get('url', '')}]{img.get('url', '')}[/link]" + 
                (f"\n  [dim]{img.get('description', '')}[/dim]" if img.get('description') else "")
                for img in consolidated_data["images"][:5]  # Show first 5
            ])
            
            if len(consolidated_data["images"]) > 5:
                images_text += f"\n[dim]... and {len(consolidated_data['images']) - 5} more images[/dim]"
            
            console.print(Panel(images_text, title="🖼️  Related Images", border_style="yellow"))
        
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
            search_depth=search_depth,
            display_results=False
        )


def main():
    """
    Enhanced command-line interface for comprehensive Tavily extraction.
    
    Usage: python tavily_extractor.py [query]
           python tavily_extractor.py --json [query]  # JSON output only
    """
    import sys
    
    # Configure logging for CLI usage
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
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
                console.print(Panel.fit(
                    "🔍 [bold blue]Enhanced Tavily Information Extractor[/bold blue]\n"
                    "Extract maximum information from web searches with beautiful formatting",
                    title="Welcome to Tavily Extractor"
                ))
            query = input("Enter your search query: ").strip() if not json_only else ""
        
        if not query:
            if not json_only:
                console.print("[red]No query provided. Exiting.[/red]")
            return
        
        # Execute comprehensive search with rich display
        results = extractor.extract_maximum_information(
            query=query,
            max_results=20,  # Maximum information
            search_depth="advanced",  # Most comprehensive
            display_results=not json_only
        )
        
        # JSON output for programmatic use
        if json_only:
            print(json.dumps(results, indent=2, ensure_ascii=False))
        else:
            # Also save JSON to file
            import tempfile
            import os
            
            json_filename = f"tavily_results_{query.replace(' ', '_')[:50]}.json"
            json_path = os.path.join(tempfile.gettempdir(), json_filename)
            
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            
            console.print(Panel.fit(
                f"💾 [bold green]Complete JSON saved to:[/bold green]\n"
                f"[cyan]{json_path}[/cyan]\n\n"
                f"📊 [bold]Total Data Points:[/bold]\n"
                f"• URLs: {len(results.get('consolidated_data', {}).get('all_urls', []))}\n"
                f"• Images: {len(results.get('consolidated_data', {}).get('all_images', []))}\n"
                f"• Words: {results.get('consolidated_data', {}).get('statistics', {}).get('total_words', 0):,}\n"
                f"• Raw Content Sources: {results.get('consolidated_data', {}).get('statistics', {}).get('content_sources_with_raw', 0)}",
                title="🎯 Extraction Complete",
                border_style="green"
            ))
        
    except TavilyConfigurationError as e:
        if json_only:
            print(json.dumps({"error": "configuration", "message": str(e)}, indent=2))
        else:
            console.print(f"[red]Configuration Error: {e}[/red]")
            console.print("[yellow]Please ensure TAVILY_API_KEY is set in your .env file[/yellow]")
        sys.exit(1)
    except TavilyAPIError as e:
        if json_only:
            print(json.dumps({"error": "api", "message": str(e)}, indent=2))
        else:
            console.print(f"[red]API Error: {e}[/red]")
        sys.exit(1)
    except KeyboardInterrupt:
        if not json_only:
            console.print("\n[yellow]Search cancelled by user[/yellow]")
        sys.exit(0)
    except Exception as e:
        if json_only:
            print(json.dumps({"error": "unexpected", "message": str(e)}, indent=2))
        else:
            console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
