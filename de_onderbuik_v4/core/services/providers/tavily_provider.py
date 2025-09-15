"""
Tavily Provider - Deep Web Research for Events

Purpose:
    Performs deep web research to find additional information
    about events, artists, and venues following Tavily best practices.

Critical Components:
    - TavilyProvider: Main search client with async support
    - QueryBuilder: Optimizes search queries (≤400 chars)
    - ResultFilter: Filters relevant results using scores
    - ContentExtractor: Extracts key information with regex

Navigation Guide:
    1. Start with research_event() for event-specific searches
    2. See search() for general Tavily search operations
    3. Check build_event_query() for query optimization
    4. Review extract_relevant_content() for data processing

Design Decisions:
    - Advanced search for better relevance (2 credits vs 1)
    - Query length optimization (≤400 chars per Tavily best practices)
    - Score-based filtering for relevance
    - Two-step process: search then extract for full content
    - Trade-off: Depth vs. cost/latency

Dependencies:
    - Used by: EnrichmentPipeline
    - Depends on: aiohttp, service_config
    - External: Tavily Search API

Example Usage:
    provider = TavilyProvider(tavily_config)
    event_data = await provider.research_event(
        event_title="Jazz at Lincoln Center",
        date="2024-12-20",
        venue="Lincoln Center"
    )

Performance Notes:
    - Search latency: 2-8 seconds (external API)
    - Query optimization: <5ms
    - Content extraction: <50ms
    - Rate limit: 2 requests/second
"""

import asyncio
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

import aiohttp

from ...observability.rich_logger import get_rich_logger, ComprehensiveLogger, set_correlation_id
from ...resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from ..service_config import TavilyConfig, TavilySearchDepth, TavilyTopic

logger = get_rich_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

@dataclass
class TavilySearchRequest:
    """Tavily search request following best practices."""
    query: str
    search_depth: TavilySearchDepth = TavilySearchDepth.BASIC
    topic: TavilyTopic = TavilyTopic.GENERAL
    days: Optional[int] = None
    max_results: int = 5
    include_answer: bool = True
    include_raw_content: bool = False
    include_domains: list[str] = field(default_factory=list)
    exclude_domains: list[str] = field(default_factory=list)
    auto_parameters: bool = True

    def __post_init__(self):
        """Validate request parameters following Tavily best practices."""
        if len(self.query) > 400:
            raise ValueError(f"Query too long ({len(self.query)} chars). Max 400 chars per Tavily best practices.")

        if self.max_results > 10:
            logger.warning("max_results > 10 may reduce relevance (Tavily best practice: ≤10)")

        if len(self.include_domains) > 5:
            logger.warning("include_domains list is large (Tavily best practice: ≤5 domains)")

@dataclass
class TavilySearchResult:
    """Processed Tavily search result."""
    title: str
    url: str
    content: str
    score: float
    published_date: Optional[str] = None
    raw_content: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)

@dataclass
class EventResearchResult:
    """Comprehensive event research result."""
    event_title: str
    research_summary: str
    ticket_links: list[str] = field(default_factory=list)
    reviews: list[dict[str, str]] = field(default_factory=list)
    artist_info: dict[str, Any] = field(default_factory=dict)
    venue_details: dict[str, Any] = field(default_factory=dict)
    similar_events: list[str] = field(default_factory=list)
    confidence: float = 0.0
    sources: list[str] = field(default_factory=list)
    cost_usd: float = 0.0

# ============================================================================
# TAVILY PROVIDER
# ============================================================================

class TavilyProvider:
    """
    Tavily search provider implementing best practices.

    Provides deep web research capabilities for event enrichment
    following Tavily's recommended patterns for optimal results.
    """

    def __init__(self, config: TavilyConfig):
        """
        Initialize Tavily provider.

        @param config: Tavily configuration
        @type config: TavilyConfig
        """
        self.config = config
        self.api_url = "https://api.tavily.com"

        # Circuit breaker for resilience
        cb_config = CircuitBreakerConfig(
            failure_threshold=3,
            recovery_timeout=60,
            timeout=config.timeout
        )
        self.circuit_breaker = CircuitBreaker("tavily_provider", cb_config)

        # Rate limiting
        self._last_request_time = 0.0
        self._request_interval = 1.0 / config.rate_limit

        # Usage tracking
        self.usage_stats = {
            "requests_made": 0,
            "total_cost": 0.0,
            "cache_hits": 0,
            "errors": 0
        }

    async def research_event(self,
                           event_title: str,
                           date: str,
                           venue: str = "",
                           location: str = "Netherlands",
                           search_query: Optional[str] = None) -> EventResearchResult:
        """
        Deep research for event information.

        @param event_title: Event title
        @type event_title: str
        @param date: Event date
        @type date: str
        @param venue: Venue name
        @type venue: str
        @param location: Event location
        @type location: str
        @return: Comprehensive event research
        @rtype: EventResearchResult
        """
        research_start = time.time()
        
        logger.info(
            "🔍 Starting Tavily event research",
            extra={
                "event_title": event_title,
                "date": date,
                "venue": venue,
                "location": location,
                "custom_query": search_query is not None,
                "search_depth": self.config.search_depth.value,
                "max_results": self.config.max_results
            }
        )
        
        if not self.config.enabled:
            logger.warning("⚠️ Tavily provider disabled", 
                          extra={"event_title": event_title})
            return EventResearchResult(event_title=event_title, research_summary="Service disabled")

        # Build optimized search query following best practices or use provided override
        query_start = time.time()
        query = (search_query or self.build_event_query(event_title, date, venue, location)).strip()
        query_duration = (time.time() - query_start) * 1000
        
        logger.info("🎯 Search query built", 
                   extra={
                       "event_title": event_title,
                       "original_query": search_query,
                       "optimized_query": query,
                       "query_length": len(query),
                       "query_build_duration_ms": query_duration
                   })

        # Create search request
        request = TavilySearchRequest(
            query=query,
            search_depth=self.config.search_depth,
            max_results=self.config.max_results,
            include_answer=True,
            auto_parameters=self.config.auto_parameters,
            exclude_domains=self.config.exclude_domains
        )
        
        logger.info("📋 Tavily search request prepared", 
                   extra={
                       "event_title": event_title,
                       "search_request": {
                           "query": request.query,
                           "search_depth": request.search_depth.value,
                           "max_results": request.max_results,
                           "include_answer": request.include_answer,
                           "auto_parameters": request.auto_parameters,
                           "exclude_domains": request.exclude_domains
                       },
                       "estimated_cost": self._calculate_request_cost(request)
                   })

        try:
            # Execute search with comprehensive logging
            search_start = time.time()
            
            # Log the API request
            ComprehensiveLogger.log_api_request(
                logger, "POST", "https://api.tavily.com/search",
                headers={"Authorization": "Bearer ***"},
                payload=request.__dict__
            )
            
            search_results = await self.search(request)
            search_duration = (time.time() - search_start) * 1000
            
            logger.log_performance("tavily_search", search_duration)
            logger.info("📥 Tavily search results received", 
                       extra={
                           "event_title": event_title,
                           "results_count": len(search_results),
                           "search_duration_ms": search_duration,
                           "raw_results": [{"title": r.title, "url": r.url, "score": r.score} for r in search_results]
                       })

            # Extract relevant information
            extraction_start = time.time()
            research_result = self.extract_event_information(search_results, event_title)
            extraction_duration = (time.time() - extraction_start) * 1000
            
            logger.log_performance("tavily_extraction", extraction_duration)
            
            research_result.cost_usd = self._calculate_request_cost(request)

            # Update usage stats
            self.usage_stats["requests_made"] += 1
            self.usage_stats["total_cost"] += research_result.cost_usd

            total_duration = (time.time() - research_start) * 1000
            logger.log_performance("tavily_total_research", total_duration)
            
            # Log comprehensive research results
            logger.info(
                "🎉 Tavily event research completed",
                extra={
                    "event_title": event_title,
                    "results_count": len(search_results),
                    "confidence": research_result.confidence,
                    "cost_usd": research_result.cost_usd,
                    "total_duration_ms": total_duration,
                    "research_summary": research_result.research_summary,
                    "ticket_links": research_result.ticket_links,
                    "reviews_count": len(research_result.reviews),
                    "artist_info": research_result.artist_info,
                    "venue_details": research_result.venue_details,
                    "similar_events": research_result.similar_events,
                    "sources": research_result.sources
                }
            )
            
            logger.log_cost("tavily_research", research_result.cost_usd)

            return research_result

        except Exception as e:
            total_duration = (time.time() - research_start) * 1000
            logger.error(
                f"❌ Tavily event research failed: {e}",
                extra={
                    "event_title": event_title,
                    "date": date,
                    "venue": venue,
                    "location": location,
                    "query": query,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "total_duration_ms": total_duration
                },
                exc_info=True
            )
            self.usage_stats["errors"] += 1

            return EventResearchResult(
                event_title=event_title,
                research_summary=f"Research failed: {str(e)}",
                confidence=0.0
            )

    async def search(self, request: TavilySearchRequest) -> list[TavilySearchResult]:
        """
        Execute Tavily search following best practices.

        @param request: Search request parameters
        @type request: TavilySearchRequest
        @return: Search results
        @rtype: List[TavilySearchResult]
        """
        # Rate limiting
        await self._enforce_rate_limit()

        # Prepare request payload
        payload = {
            "query": request.query,
            "search_depth": request.search_depth.value,
            "max_results": request.max_results,
            "include_answer": request.include_answer,
            "include_raw_content": request.include_raw_content,
            "auto_parameters": request.auto_parameters
        }

        # Add optional parameters
        if request.topic != TavilyTopic.GENERAL:
            payload["topic"] = request.topic.value
            if request.days:
                payload["days"] = request.days

        if request.include_domains:
            payload["include_domains"] = request.include_domains[:5]  # Best practice: ≤5

        if request.exclude_domains:
            payload["exclude_domains"] = request.exclude_domains

        # Execute with circuit breaker
        async def _make_request():
            async with aiohttp.ClientSession() as session:
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.config.api_key}"
                }

                async with session.post(
                    f"{self.api_url}/search",
                    json=payload,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=self.config.timeout)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        return self._parse_search_response(data)
                    else:
                        error_text = await response.text()
                        raise aiohttp.ClientError(f"Tavily API error {response.status}: {error_text}")

        return await self.circuit_breaker.call(_make_request)

    def build_event_query(self,
                         event_title: str,
                         date: str,
                         venue: str = "",
                         location: str = "") -> str:
        """
        Build optimized search query for events (≤400 chars).

        @param event_title: Event title
        @type event_title: str
        @param date: Event date
        @type date: str
        @param venue: Venue name
        @type venue: str
        @param location: Event location
        @type location: str
        @return: Optimized search query
        @rtype: str
        """
        # Start with event title
        query_parts = [event_title.strip()]

        # Add venue if available and not too long
        if venue and len(venue) < 50:
            query_parts.append(venue.strip())

        # Add date context
        if date:
            try:
                # Parse date and add year for context
                if isinstance(date, str):
                    # Extract year from date string
                    year_match = re.search(r'20\d{2}', date)
                    if year_match:
                        query_parts.append(year_match.group())
                    else:
                        query_parts.append("2024")  # Default current year
            except Exception:
                pass

        # Add location if available and specific
        if location and location.lower() not in ['netherlands', 'holland']:
            query_parts.append(location.strip())

        # Join and ensure within 400 character limit
        query = " ".join(query_parts)

        # Truncate if too long (Tavily best practice)
        if len(query) > 400:
            query = query[:397] + "..."
            logger.warning(f"Query truncated to 400 chars: {query}")

        return query

    def extract_event_information(self,
                                search_results: list[TavilySearchResult],
                                event_title: str) -> EventResearchResult:
        """
        Extract relevant information from search results.

        @param search_results: Tavily search results
        @type search_results: List[TavilySearchResult]
        @param event_title: Original event title
        @type event_title: str
        @return: Extracted event information
        @rtype: EventResearchResult
        """
        if not search_results:
            return EventResearchResult(
                event_title=event_title,
                research_summary="No search results found"
            )

        # Filter by score (Tavily best practice)
        min_score = 0.5  # Adjust based on use case
        relevant_results = [r for r in search_results if r.score >= min_score]

        if not relevant_results:
            # Fallback to lower score threshold
            min_score = 0.3
            relevant_results = [r for r in search_results if r.score >= min_score]

        # Extract information using regex and content analysis
        ticket_links = self._extract_ticket_links(relevant_results)
        reviews = self._extract_reviews(relevant_results)
        artist_info = self._extract_artist_info(relevant_results, event_title)
        venue_details = self._extract_venue_details(relevant_results)

        # Create research summary
        summary_parts = []
        for result in relevant_results[:3]:  # Top 3 results
            summary_parts.append(f"• {result.title}: {result.content[:100]}...")

        research_summary = "\n".join(summary_parts) if summary_parts else "Limited information found"

        # Calculate confidence based on result quality
        confidence = self._calculate_research_confidence(relevant_results)

        return EventResearchResult(
            event_title=event_title,
            research_summary=research_summary,
            ticket_links=ticket_links,
            reviews=reviews,
            artist_info=artist_info,
            venue_details=venue_details,
            confidence=confidence,
            sources=[r.url for r in relevant_results],
            cost_usd=self._calculate_request_cost(
                TavilySearchRequest(query="", search_depth=self.config.search_depth)
            )
        )

    async def search_with_extract(self, query: str, urls: list[str]) -> dict[str, Any]:
        """
        Two-step process: search then extract (Tavily best practice).

        @param query: Search query
        @type query: str
        @param urls: URLs to extract content from
        @type urls: List[str]
        @return: Combined search and extraction results
        @rtype: Dict[str, Any]
        """
        # Step 1: Search
        search_request = TavilySearchRequest(
            query=query,
            search_depth=self.config.search_depth,
            max_results=self.config.max_results,
            include_raw_content=False  # Don't include raw content in search
        )

        search_results = await self.search(search_request)

        # Step 2: Extract content from specific URLs
        extracted_content = {}

        for url in urls[:3]:  # Limit to 3 URLs to control costs
            try:
                content = await self._extract_url_content(url)
                extracted_content[url] = content
            except Exception as e:
                logger.warning(f"Failed to extract content from {url}: {e}")

        return {
            "search_results": [self._result_to_dict(r) for r in search_results],
            "extracted_content": extracted_content,
            "total_cost": len(urls) * 0.008 + self._calculate_request_cost(search_request)
        }

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    async def _enforce_rate_limit(self) -> None:
        """Enforce rate limiting between requests."""
        current_time = asyncio.get_event_loop().time()
        time_since_last = current_time - self._last_request_time

        if time_since_last < self._request_interval:
            sleep_time = self._request_interval - time_since_last
            await asyncio.sleep(sleep_time)

        self._last_request_time = asyncio.get_event_loop().time()

    def _parse_search_response(self, response_data: dict[str, Any]) -> list[TavilySearchResult]:
        """Parse Tavily API response into structured results."""
        results = []

        for item in response_data.get("results", []):
            result = TavilySearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                content=item.get("content", ""),
                score=item.get("score", 0.0),
                published_date=item.get("published_date"),
                raw_content=item.get("raw_content"),
                metadata=item
            )
            results.append(result)

        # Sort by score (higher is better)
        results.sort(key=lambda x: x.score, reverse=True)

        return results

    def _extract_ticket_links(self, results: list[TavilySearchResult]) -> list[str]:
        """Extract ticket purchase links using regex."""
        ticket_patterns = [
            r'https?://[^\s]*(?:ticket|book|buy|purchase)[^\s]*',
            r'https?://[^\s]*(?:eventbrite|ticketmaster|stubhub)[^\s]*',
            r'https?://[^\s]*(?:tickets|booking)[^\s]*'
        ]

        ticket_links = []

        for result in results:
            content = result.content + " " + (result.raw_content or "")

            for pattern in ticket_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                ticket_links.extend(matches)

        # Deduplicate and validate
        unique_links = list(set(ticket_links))
        valid_links = [link for link in unique_links if self._is_valid_url(link)]

        return valid_links[:5]  # Limit to top 5

    def _extract_reviews(self, results: list[TavilySearchResult]) -> list[dict[str, str]]:
        """Extract reviews and previews from results."""
        review_patterns = [
            r'(?:review|preview|rating):\s*(.{50,200})',
            r'(?:★|⭐|stars?).*?(\d+(?:\.\d+)?)',
            r'(?:critic|audience|user)\s+(?:says?|review):\s*(.{30,150})'
        ]

        reviews = []

        for result in results:
            content = result.content

            for pattern in review_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE | re.DOTALL)
                for match in matches:
                    if isinstance(match, tuple):
                        match = match[0]

                    reviews.append({
                        "text": match.strip(),
                        "source": result.url,
                        "score": result.score
                    })

        # Return top reviews sorted by score
        reviews.sort(key=lambda x: x["score"], reverse=True)
        return reviews[:3]

    def _extract_artist_info(self, results: list[TavilySearchResult], event_title: str) -> dict[str, Any]:
        """Extract entity information from results."""
        artist_info = {
            "name": "",
            "genre": "",
            "description": "",
            "notable_works": [],
            "social_media": []
        }

        # Simple entity name extraction from event title
        # This could be enhanced with NLP
        potential_artists = []

        # Look for patterns like "Entity Name at Venue" or "Entity Name - Event"
        artist_patterns = [
            r'^([^-]+?)\s+(?:at|@)\s+',
            r'^([^-]+?)\s+-\s+',
            r'(?:featuring|with)\s+([^,\-]+)',
        ]

        for pattern in artist_patterns:
            match = re.search(pattern, event_title, re.IGNORECASE)
            if match:
                potential_artists.append(match.group(1).strip())

        if potential_artists:
            artist_info["name"] = potential_artists[0]

            # Look for genre information in results
            for result in results:
                content = result.content.lower()
                genres = ["jazz", "rock", "pop", "classical", "electronic", "folk", "blues"]

                for genre in genres:
                    if genre in content:
                        artist_info["genre"] = genre
                        break

                if artist_info["genre"]:
                    break

        return artist_info

    def _extract_venue_details(self, results: list[TavilySearchResult]) -> dict[str, Any]:
        """Extract venue details from results."""
        venue_info = {
            "capacity": "",
            "address": "",
            "accessibility": "",
            "parking": "",
            "public_transport": ""
        }

        # Extract capacity information
        capacity_pattern = r'(?:capacity|seats?|holds?)\s*:?\s*(\d{2,5})'

        for result in results:
            content = result.content

            capacity_match = re.search(capacity_pattern, content, re.IGNORECASE)
            if capacity_match:
                venue_info["capacity"] = capacity_match.group(1)
                break

        return venue_info

    def _calculate_research_confidence(self, results: list[TavilySearchResult]) -> float:
        """Calculate confidence based on result quality."""
        if not results:
            return 0.0

        # Factors for confidence calculation
        avg_score = sum(r.score for r in results) / len(results)
        result_count_factor = min(len(results) / 5, 1.0)  # Max at 5 results

        # Bonus for recent content
        recent_bonus = 0.0
        for result in results:
            if result.published_date:
                try:
                    pub_date = datetime.fromisoformat(result.published_date.replace('Z', '+00:00'))
                    days_old = (datetime.now() - pub_date.replace(tzinfo=None)).days
                    if days_old < 30:  # Recent content
                        recent_bonus += 0.1
                except Exception:
                    pass

        confidence = (avg_score * 0.6) + (result_count_factor * 0.3) + min(recent_bonus, 0.1)
        return min(confidence, 1.0)

    def _calculate_request_cost(self, request: TavilySearchRequest) -> float:
        """Calculate cost for Tavily request."""
        base_cost = self.config.cost_per_request

        # Advanced search costs 2 credits vs 1 for basic
        if request.search_depth == TavilySearchDepth.ADVANCED:
            return base_cost * 2

        return base_cost

    async def _extract_url_content(self, url: str) -> dict[str, Any]:
        """Extract content from specific URL using Tavily Extract API."""
        async with aiohttp.ClientSession() as session:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}"
            }

            payload = {"urls": [url]}

            async with session.post(
                f"{self.api_url}/extract",
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=self.config.timeout)
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get("results", [{}])[0] if data.get("results") else {}
                else:
                    raise aiohttp.ClientError(f"Extract API error {response.status}")

    def _is_valid_url(self, url: str) -> bool:
        """Validate URL format."""
        url_pattern = r'^https?://[^\s<>"{}|\\^`\[\]]+$'
        return bool(re.match(url_pattern, url))

    def _result_to_dict(self, result: TavilySearchResult) -> dict[str, Any]:
        """Convert result to dictionary for serialization."""
        return {
            "title": result.title,
            "url": result.url,
            "content": result.content,
            "score": result.score,
            "published_date": result.published_date
        }

    def get_usage_stats(self) -> dict[str, Any]:
        """
        Get provider usage statistics.

        @return: Usage statistics
        @rtype: Dict[str, Any]
        """
        return {
            **self.usage_stats,
            "rate_limit": self.config.rate_limit,
            "circuit_breaker_state": self.circuit_breaker.state,
            "average_cost_per_request": (
                self.usage_stats["total_cost"] / max(self.usage_stats["requests_made"], 1)
            )
        }
