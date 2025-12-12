"""
Google Custom Search Extractor - Web Search and Information Retrieval

Purpose:
    Standalone utility for querying the Google Custom Search API to retrieve web search results
    and structured information. Provides a simple interface for web research tasks
    with comprehensive error handling and response validation.

Critical Components:
    - GoogleCustomSearchExtractor: Main class handling API communication and response processing
    - search(): Primary method for executing search queries
    - Response validation and error handling for network and API failures
    - Environment-based configuration using python-dotenv
    - Cost tracking integration with global cost tracker

Navigation Guide:
    1. Start with GoogleCustomSearchExtractor.search() for main functionality
    2. Configuration loaded from .env file (GOOGLE_CSE_API_KEY and GOOGLE_CSE_ID required)
    3. Error handling in _handle_api_error() for different failure modes
    4. Response structure documented in search() docstring

Design Decisions:
    - Simple functional approach over complex OOP patterns
    - Synchronous API calls for simplicity (async not required for this use case)
    - Comprehensive logging for debugging and monitoring
    - Graceful error handling with informative error messages
    - Environment-based configuration for security
    - Lightweight core with optional Rich display via utilities
    - Cost tracking integration for budget management

Dependencies:
    - Used by: Research agents, information gathering workflows
    - Depends on: google-api-python-client, python-dotenv, logging
    - External: Google Custom Search API service (requires API key and CSE ID)

Example Usage:
    from apps.enrichment.extractors.google_custom_search_extractor import GoogleCustomSearchExtractor

    extractor = GoogleCustomSearchExtractor()
    results = extractor.search("Python web scraping best practices")
    print(f"Found {len(results.get('items', []))} results")

Performance Notes:
    - API response time: ~0.5-2 seconds depending on query complexity
    - Rate limits: 100 queries per day (free tier), 10k queries per day (paid)
    - Memory usage: ~1-3MB per request depending on result size
    - Cost: Free for 100 queries/day, $5 per 1000 queries after that
"""

import json
import logging
import os
import re
import time
from typing import Any, Optional

from dotenv import load_dotenv
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.extractors.base import (
    WebSearchExtractor,
    SearchResult,
    SearchResponse,
    EntityEnrichmentResult,
)
from apps.enrichment.utils.cost_calculator import (
    APIProvider,
    CostCalculationError,
    get_global_cost_tracker,
)

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_MAX_RESULTS = 10  # Google CSE allows up to 10 results per query
API_TIMEOUT_SECONDS = 30
GOOGLE_CSE_VERSION = "v1"



class GoogleCustomSearchAPIError(Exception):
    """Base exception for Google Custom Search API related errors."""
    pass


class GoogleCustomSearchConfigurationError(GoogleCustomSearchAPIError):
    """Raised when Google Custom Search API configuration is invalid."""
    pass


class GoogleCustomSearchExtractor(WebSearchExtractor):
    """
    Google Custom Search API client for web search and information extraction.

    Provides a simple interface to query the Google Custom Search API and retrieve
    structured web search results with proper error handling and cost tracking.
    
    Implements WebSearchExtractor interface for interchangeability with ExaExtractor.
    """

    def __init__(self, api_key: Optional[str] = None, cse_id: Optional[str] = None):
        """
        Initialize Google Custom Search extractor with API configuration.

        @param api_key: Google API key (defaults to GOOGLE_CSE_API_KEY env var)
        @type api_key: Optional[str]
        @param cse_id: Custom Search Engine ID (defaults to GOOGLE_CSE_ID env var)
        @type cse_id: Optional[str]
        @raises: GoogleCustomSearchConfigurationError if API key or CSE ID not provided
        """
        self.api_key = api_key or os.getenv("GOOGLE_CSE_API_KEY")
        self.cse_id = cse_id or os.getenv("GOOGLE_CSE_ID")

        if not self.api_key:
            raise GoogleCustomSearchConfigurationError(
                "Google API key is required. Set GOOGLE_CSE_API_KEY environment variable "
                "or pass api_key parameter."
            )

        if not self.cse_id:
            raise GoogleCustomSearchConfigurationError(
                "Google Custom Search Engine ID is required. Set GOOGLE_CSE_ID environment variable "
                "or pass cse_id parameter."
            )

        try:
            self.service = build("customsearch", GOOGLE_CSE_VERSION, developerKey=self.api_key)

            # Initialize cost tracking
            self.cost_tracker = get_global_cost_tracker()

            # Initialize OpenRouter client for AI synthesis with Gemini 2.5 Flash Lite Preview
            try:
                self.openrouter_client = OpenRouterClient(model="google/gemini-2.5-flash-lite-preview-09-2025")
                self.ai_synthesis_available = True
                logger.info("OpenRouter client initialized for AI synthesis with Gemini 2.5 Flash Lite Preview")
            except Exception as e:
                self.openrouter_client = None
                self.ai_synthesis_available = False
                logger.warning(f"OpenRouter client not available for AI synthesis: {e}")

            logger.info("Google Custom Search client initialized successfully")
        except Exception as e:
            logger.exception(f"Failed to initialize Google Custom Search client: {e}")
            raise GoogleCustomSearchConfigurationError(f"Failed to initialize Google Custom Search client: {e}") from e

    @property
    def provider_name(self) -> str:
        """Return provider identifier."""
        return "google_cse"

    @property
    def is_available(self) -> bool:
        """Check if provider is properly configured."""
        return bool(self.api_key and self.cse_id and self.service)

    def search(
        self,
        query: str,
        num_results: int = DEFAULT_MAX_RESULTS,
        start_index: int = 1,
        language: Optional[str] = None,
        country: Optional[str] = None,
        site_search: Optional[str] = None,
        exclude_terms: Optional[str] = None,
        file_type: Optional[str] = None,
        date_restrict: Optional[str] = None,
        safe_search: str = "active",
        search_type: Optional[str] = None,
        location_hint: Optional[str] = None,  # NEW: For gl parameter extraction
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None
    ) -> SearchResponse:
        """
        Execute comprehensive Google Custom Search query with all available parameters.

        @param query: Search query string
        @type query: str
        @param num_results: Number of results to return (1-10)
        @type num_results: int
        @param start_index: Starting index for results (1-based)
        @type start_index: int
        @param language: Language for results (e.g., 'en', 'es', 'fr')
        @type language: Optional[str]
        @param country: Country for results (e.g., 'us', 'uk', 'ca')
        @type country: Optional[str]
        @param site_search: Restrict search to specific site
        @type site_search: Optional[str]
        @param exclude_terms: Terms to exclude from search
        @type exclude_terms: Optional[str]
        @param file_type: File type to search for (e.g., 'pdf', 'doc')
        @type file_type: Optional[str]
        @param date_restrict: Date restriction (e.g., 'd1' for past day, 'w1' for past week)
        @type date_restrict: Optional[str]
        @param safe_search: Safe search setting ('active', 'off')
        @type safe_search: str
        @param search_type: Search type ('image' for image search)
        @type search_type: Optional[str]
        @return: SearchResponse with standardized results
        @rtype: SearchResponse
        @raises: GoogleCustomSearchAPIError for API-related failures
        """
        if not query or not query.strip():
            raise GoogleCustomSearchAPIError("Query cannot be empty")

        # Validate num_results
        if not (1 <= num_results <= 10):
            raise GoogleCustomSearchAPIError("num_results must be between 1 and 10")

        logger.info(
            "Executing Google Custom Search",
            extra={
                "query": query,
                "num_results": num_results,
                "start_index": start_index,
                "language": language,
                "country": country,
                "site_search": site_search
            }
        )

        try:
            start_time = time.time()

            # Build search parameters
            search_params = {
                "q": query,
                "cx": self.cse_id,
                "num": num_results,
                "start": start_index,
                "safe": safe_search
            }

            # Add optional parameters
            if language:
                search_params["lr"] = f"lang_{language}"
            if country:
                search_params["cr"] = f"country{country.upper()}"
            if site_search:
                search_params["siteSearch"] = site_search
            if exclude_terms:
                search_params["excludeTerms"] = exclude_terms
            if file_type:
                search_params["fileType"] = file_type
            if date_restrict:
                search_params["dateRestrict"] = date_restrict
            if search_type:
                search_params["searchType"] = search_type
            
            # Extract geolocation code from location_hint (LLM-based, no hardcoded lists)
            if location_hint:
                gl_code = self._extract_country_code(location_hint, poster_id=poster_id, run_id=run_id, stage=stage)
                if gl_code:
                    search_params["gl"] = gl_code
                    logger.debug(f"Using geolocation gl={gl_code} from location_hint: {location_hint}")

            # Execute search
            response = self.service.cse().list(**search_params).execute()
            response_time = time.time() - start_time

            # Calculate and track cost using official pricing
            try:
                # Use the proper Google CSE cost calculation
                cost = self.cost_tracker.calculate_google_cse_cost(
                    queries=1,
                    daily_usage=0  # In production, you'd track daily usage
                )

                # Track the API call
                self.cost_tracker.track_api_call(
                    provider=APIProvider.GOOGLE_CSE,
                    cost=cost,
                    metadata={
                        "operation": "custom_search",
                        "query": query,  # Full query for debugging
                        "num_results": num_results,
                        "start_index": start_index,
                        "language": language,
                        "country": country,
                        "queries": 1  # Track query count
                    },
                    duration_ms=response_time * 1000,
                    success=True,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage
                )

                logger.info(f"Google Custom Search completed (cost: ${cost:.6f}, {response_time:.2f}s)")

            except CostCalculationError as e:
                logger.warning(f"Failed to calculate Google Custom Search cost: {e}")

            # Process and enhance response
            processed_response = self._process_search_response(response, query, response_time)

            logger.info(
                "Google Custom Search completed",
                extra={
                    "query": query,
                    "results_count": len(processed_response.get("items", [])),
                    "response_time_ms": int(response_time * 1000),
                    "total_results": processed_response.get("search_information", {}).get("total_results", 0),
                    "search_time": processed_response.get("search_information", {}).get("search_time", 0)
                }
            )

            # Convert to standardized SearchResponse
            standardized_results = [
                SearchResult(
                    url=item.get("link", ""),
                    title=item.get("title", ""),
                    snippet=item.get("snippet", ""),
                    domain=item.get("display_link", ""),
                    published_date=item.get("published_date"),
                    author=item.get("author"),
                )
                for item in processed_response.get("items", [])
            ]

            return SearchResponse(
                query=query,
                provider=self.provider_name,
                results=standardized_results,
                total_results=processed_response.get("search_information", {}).get("total_results", 0),
                response_time=response_time,
                cost=cost,
                raw_response=processed_response,
            )

        except HttpError as e:
            error_details = self._extract_error_details(e)
            logger.error(
                "Google Custom Search API HTTP error",
                extra={
                    "query": query,
                    "error_code": e.resp.status,
                    "error_details": error_details
                }
            )
            raise GoogleCustomSearchAPIError(f"Google Custom Search API error: {error_details}") from e

        except Exception as e:
            logger.exception(
                "Google Custom Search request failed",
                extra={
                    "query": query,
                    "error_type": type(e).__name__,
                    "search_params": search_params
                }
            )
            raise GoogleCustomSearchAPIError(f"Failed to execute Google Custom Search: {e}") from e

    def search_images(
        self,
        query: str,
        num_results: int = DEFAULT_MAX_RESULTS,
        image_size: Optional[str] = None,
        image_type: Optional[str] = None,
        image_color_type: Optional[str] = None,
        image_dominant_color: Optional[str] = None,
        safe_search: str = "active"
    ) -> dict[str, Any]:
        """
        Execute image search using Google Custom Search.

        @param query: Search query string
        @type query: str
        @param num_results: Number of results to return (1-10)
        @type num_results: int
        @param image_size: Image size ('huge', 'icon', 'large', 'medium', 'small', 'xlarge', 'xxlarge')
        @type image_size: Optional[str]
        @param image_type: Image type ('clipart', 'face', 'lineart', 'stock', 'photo', 'animated')
        @type image_type: Optional[str]
        @param image_color_type: Color type ('color', 'gray', 'mono', 'trans')
        @type image_color_type: Optional[str]
        @param image_dominant_color: Dominant color ('black', 'blue', 'brown', 'gray', 'green', 'orange', 'pink', 'purple', 'red', 'teal', 'white', 'yellow')
        @type image_dominant_color: Optional[str]
        @param safe_search: Safe search setting ('active', 'off')
        @type safe_search: str
        @return: Image search results
        @rtype: Dict[str, Any]
        """

        # Add image-specific parameters to the base search call
        result = self.search(
            query=query,
            num_results=num_results,
            safe_search=safe_search,
            search_type="image"
        )

        # Add image-specific metadata
        result["search_type"] = "image"
        result["image_search_params"] = {
            "image_size": image_size,
            "image_type": image_type,
            "image_color_type": image_color_type,
            "image_dominant_color": image_dominant_color
        }

        return result

    def search_with_ai_synthesis(
        self,
        query: str,
        entity_name: str,
        entity_type: str = "Unknown",
        num_results: int = DEFAULT_MAX_RESULTS,
        location_hint: Optional[str] = None,  # NEW: For gl parameter
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        **search_kwargs
    ) -> EntityEnrichmentResult:
        """
        Search with Google CSE and synthesize results using Gemini 2.5 Flash Lite.

        Returns standardized EntityEnrichmentResult compatible with entity enrichment analysis format.

        @param query: Search query string
        @type query: str
        @param entity_name: Name of the entity being enriched
        @type entity_name: str
        @param entity_type: Type of entity (Artist, Venue, Event, etc.)
        @type entity_type: str
        @param num_results: Number of results to return
        @type num_results: int
        @param search_kwargs: Additional search parameters
        @return: EntityEnrichmentResult with enriched entity data
        @rtype: EntityEnrichmentResult
        """
        if not self.ai_synthesis_available:
            raise GoogleCustomSearchAPIError("AI synthesis not available - OpenRouter client not initialized")

        logger.info(f"Performing AI-enhanced search for entity: {entity_name} ({entity_type})")

        # Perform Google Custom Search with location_hint for gl parameter
        search_response = self.search(
            query=query,
            num_results=num_results,
            location_hint=location_hint,  # Pass location_hint for geolocation
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            **search_kwargs
        )

        # Extract snippets for AI processing
        snippets = []
        urls = []
        for result in search_response.results:
            if result.snippet:
                snippets.append(result.snippet)
                urls.append(result.url)

        if not snippets:
            raise GoogleCustomSearchAPIError(f"No snippets found for entity {entity_name} - this indicates a search quality issue")

        # Synthesize with Gemini 2.5 Flash Lite - no fallbacks, failures are bugs
        ai_response = self._synthesize_with_gemini(
            entity_name=entity_name,
            entity_type=entity_type,
            snippets=snippets,
            urls=urls,
            query=query,
            location_hint=location_hint,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage
        )

        # Combine search results with AI synthesis
        enhanced_response = self._create_entity_enrichment_response(
            entity_name=entity_name,
            entity_type=entity_type,
            search_results=search_response.raw_response,
            ai_synthesis=ai_response,
            query=query
        )

        logger.info(f"AI-enhanced search completed for {entity_name}")
        
        # Convert to standardized EntityEnrichmentResult
        return EntityEnrichmentResult(
            query=query,
            entity_name=entity_name,
            provider=self.provider_name,
            entity=enhanced_response.get("entity", {}),
            search_metadata=enhanced_response.get("search_metadata", {}),
            ai_generated_summary=enhanced_response.get("ai_generated_summary", {}),
            raw_search_results=enhanced_response.get("raw_search_results", {}),
            cost_breakdown=enhanced_response.get("cost_breakdown", {}),
        )

    def search_with_multi_query_ai_synthesis(
        self,
        entity_name: str,
        entity_type: str = "Unknown",
        location: str = "Utrecht",
        base_query: str = None,  # NEW: Vision-generated query with context
        num_results: int = DEFAULT_MAX_RESULTS,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        **search_kwargs
    ) -> dict[str, Any]:
        """
        Enhanced search using multiple targeted queries for better results.
        
        Uses vision-generated query (if available) plus targeted searches:
        1. Base query (e.g., "FARER musician doom metal") - from vision
        2. Exact name + website  
        3. Exact name + Instagram
        
        @param entity_name: Name of the entity being enriched
        @param entity_type: Type of entity (Artist, Venue, Event, etc.)
        @param location: Location context for search
        @param base_query: Vision-generated context-aware query (NEW!)
        @param num_results: Number of results per query
        @return: Entity enrichment compatible JSON with improved accuracy
        """
        if not self.ai_synthesis_available:
            raise GoogleCustomSearchAPIError("AI synthesis not available - OpenRouter client not initialized")

        logger.info(f"Performing multi-query AI-enhanced search for entity: {entity_name} ({entity_type})")

        # Define targeted search queries
        # NEW: Use vision-generated base query first (most context-aware)
        search_queries = []
        
        if base_query:
            search_queries.append(base_query)  # E.g., "FARER musician doom metal"
            logger.info(f"Using vision-generated base query: '{base_query}'")
        
        # Add targeted social media queries
        search_queries.extend([
            f'"{entity_name}" website',  # Official websites
            f'"{entity_name}" instagram',  # Social media
            f'"{entity_name}" site:instagram.com OR site:*.nl OR site:*.com',  # Domain-specific
        ])
        
        # Collect all search results
        all_snippets = []
        all_urls = []
        combined_search_results = {"items": []}
        
        for i, search_query in enumerate(search_queries, 1):
            try:
                logger.info(f"Multi-query search {i}/{len(search_queries)}: '{search_query}'")
                
                # Perform individual search
                search_response = self.search(
                    query=search_query,
                    num_results=num_results,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                    **search_kwargs
                )
                
                # Collect snippets and URLs
                for result in search_response.results:
                    if result.snippet and result.url:
                        # Avoid duplicates
                        if result.url not in all_urls:
                            all_snippets.append(result.snippet)
                            all_urls.append(result.url)
                            # Add to combined results dict for backward compatibility
                            combined_search_results["items"].append({
                                "link": result.url,
                                "title": result.title,
                                "snippet": result.snippet,
                                "display_link": result.domain,
                            })
                
                logger.info(f"Query {i} found {len(search_response.results)} results")
                
            except Exception as e:
                logger.warning(f"Multi-query search {i} failed: {e}")
                continue

        if not all_snippets:
            raise GoogleCustomSearchAPIError(f"No snippets found across all queries for entity {entity_name}")

        logger.info(f"Multi-query search completed: {len(all_snippets)} unique snippets from {len(search_queries)} queries")

        # Synthesize with Gemini using combined results
        ai_response = self._synthesize_with_gemini(
            entity_name=entity_name,
            entity_type=entity_type,
            snippets=all_snippets,
            urls=all_urls,
            query=f"Multi-query search: {', '.join(search_queries)}",
            location_hint=location,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage
        )

        # Create enhanced response with combined search results
        enhanced_response = self._create_entity_enrichment_response(
            entity_name=entity_name,
            entity_type=entity_type,
            search_results=combined_search_results,
            ai_synthesis=ai_response,
            query=f"Multi-query: {entity_name}"
        )

        # Add multi-query metadata
        enhanced_response["search_metadata"]["multi_query"] = True
        enhanced_response["search_metadata"]["queries_used"] = search_queries
        enhanced_response["search_metadata"]["unique_results"] = len(all_snippets)

        logger.info(f"Multi-query AI-enhanced search completed for {entity_name}")
        
        # Convert to standardized EntityEnrichmentResult
        return EntityEnrichmentResult(
            query=f"Multi-query: {entity_name}",
            entity_name=entity_name,
            provider=self.provider_name,
            entity=enhanced_response.get("entity", {}),
            search_metadata=enhanced_response.get("search_metadata", {}),
            ai_generated_summary=enhanced_response.get("ai_generated_summary", {}),
            raw_search_results=enhanced_response.get("raw_search_results", {}),
            cost_breakdown=enhanced_response.get("cost_breakdown", {}),
        )

    def _synthesize_with_gemini(
        self,
        entity_name: str,
        entity_type: str,
        snippets: list[str],
        urls: list[str],
        query: str,
        location_hint: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None
    ) -> dict[str, Any]:
        """
        Use Gemini 2.5 Flash Lite to synthesize search snippets into structured entity information.
        """
        # Combine snippets into context
        context = "\n\n".join([f"Source {i+1}: {snippet}" for i, snippet in enumerate(snippets)])

        # Create comprehensive prompt for entity enrichment with strict social media matching
        prompt = f"""CRITICAL: You must respond with ONLY valid JSON. No explanations, no markdown, no extra text.

Analyze ONLY information specifically about "{entity_name}" from these search results.

CRITICAL EXTRACTION RULES:
- URLs must clearly belong to the entity (name appears in URL or content)
- Reject URLs about different people/entities
- Personal websites preferred over article pages
- If uncertain, leave empty rather than guess

ENTITY FOCUS: Only extract information that is clearly and directly about "{entity_name}".
EXCLUDE: Information about other people, even if mentioned in the same articles/pages.

LOCATION CONTEXT: This entity is associated with an event in {location_hint or "Unknown location"}.
CRITICAL: Use this location to disambiguate between people with the same or similar names.
- Prioritize information about entities active in or near this location
- If search results contain multiple people with similar names in different locations, 
  select ONLY the one geographically closest to the event location
- REJECT websites/profiles clearly belonging to different people in unrelated countries/cities
  (e.g., if event is in Utrecht/Netherlands, REJECT websites for people based in Paris/France, NYC/USA, or other distant locations)
- For website extraction: Only extract websites that belong to the person active near the event location
- If location context is "{location_hint}", prioritize entities mentioned in connection with Netherlands, Amsterdam, Utrecht, Rotterdam, or nearby Dutch cities

WRITING STYLE (CRITICAL):
- Be direct and declarative: "X is a Y" not "X is identified as a Y"
- Avoid hedging language: no "is identified as", "is considered", "is known for", "appears to be", "is listed as", "is mentioned in"
- State facts confidently when evidence supports them
- If information is uncertain, omit it rather than hedge
- Write descriptions in active, definitive voice
- NEVER include meta-commentary about the search process (e.g., "No information found", "could not be confirmed", "in the provided results", "No direct association...is confirmed")
- NEVER mention what was NOT found - only state what WAS found
- Keep descriptions focused on positive facts only

Search Results:
{context}

{{
    "entity_analysis": {{
        "name": "{entity_name}",
        "entity_type": "Determine the most accurate type (Artist, Venue, Event, Organization, Person, Group, etc.)",
        "confidence": 0.0-1.0,
        "insights": "Brief insights about what {entity_name} specifically is and does",
        "description": "Comprehensive 2-3 sentence description about {entity_name} only, synthesizing verified information including location, specialization, notable work, dates, and context. Use direct, declarative language (e.g., '{entity_name} is a Producer & DJ' not '{entity_name} is identified as a Producer & DJ'). Avoid hedging phrases.",
        "key_facts": [
            "List of 3-5 key factual points specifically about {entity_name}"
        ],
        "location_info": {{
            "city": "City name if mentioned for {entity_name}",
            "country": "Country if mentioned for {entity_name}",
            "venue_address": "Full address if {entity_name} is a venue"
        }},
        "temporal_info": {{
            "founding_year": "Year if mentioned for {entity_name}",
            "event_dates": ["List of event dates if mentioned for {entity_name}"],
            "active_period": "Time period if mentioned for {entity_name}"
        }},
        "specialization": [
            "List of {entity_name}'s specializations, genres, or focus areas"
        ],
        "notable_associations": [
            "List of people, organizations, or events specifically associated with {entity_name}"
        ],
        "social_media": {{
            "instagram": "Full profile URL or empty",
            "tiktok": "Full profile URL or empty",
            "youtube": "Full channel URL or empty",
            "facebook": "Full profile URL or empty",
            "website": "Personal/official website URL or empty"
        }},
        "articles": [
            {{
                "url": "Article URL",
                "title": "Article title",
                "source": "Domain name"
            }}
        ]
    }},
    "search_quality": {{
        "sources_analyzed": {len(snippets)},
        "information_richness": "low/medium/high",
        "confidence_level": "low/medium/high",
        "gaps_identified": ["List any information gaps about {entity_name}"],
        "entity_specific_results": "How many search results actually contain information about {entity_name} specifically"
    }}
}}

SOCIAL MEDIA EXTRACTION TASK:
Your job is to extract social media and website URLs for {entity_name} from the search results above.

WHAT TO EXTRACT:
- Personal/official website (domain matching entity name)
- Social media profiles (Instagram, TikTok, YouTube, Facebook)
- Relevant articles or features about the entity

URL FORMAT:
- Complete URLs with protocol (https://...)
- Profile pages, not individual posts
- Personal domains, not third-party aggregators

WEBSITE SELECTION PRINCIPLES:
1. Prefer domains containing the entity name (personal/official sites)
2. Reject file downloads (PDFs, documents)
3. Reject third-party article aggregators unless no personal site exists
4. Check first search result - often the primary online presence

EXTRACTION PRIORITIES:
1. Personal websites: Domains matching the entity name
2. Social profiles: Direct profile URLs (not posts or groups)
3. Related articles: Features, interviews, or significant coverage

FORMAT REQUIREMENTS:
- URLs must be complete (https://...)
- Profiles not posts (profile pages, not individual content)
- Articles separate from official website
- Include article metadata when available"""

        # Call Gemini 2.5 Flash Lite using generate_text method
        ai_content = self.openrouter_client.generate_text(
            query=prompt,
            temperature=0.3,  # Moderate temperature for comprehensive extraction while maintaining consistency
            poster_id=poster_id,
            run_id=run_id,
            stage=stage
        )

        if not ai_content:
            raise GoogleCustomSearchAPIError(f"Empty response from Gemini for entity: {entity_name}")

        # Clean up the response - remove markdown code blocks if present
        cleaned_content = ai_content.strip()
        if cleaned_content.startswith("```json"):
            cleaned_content = cleaned_content[7:]  # Remove ```json
        if cleaned_content.startswith("```"):
            cleaned_content = cleaned_content[3:]   # Remove ```
        if cleaned_content.endswith("```"):
            cleaned_content = cleaned_content[:-3]  # Remove trailing ```
        cleaned_content = cleaned_content.strip()

        try:
            llm_response = json.loads(cleaned_content)
            return llm_response
        except json.JSONDecodeError as e:
            logger.error(f"Gemini returned invalid JSON for entity '{entity_name}': {cleaned_content[:200]}...")
            raise GoogleCustomSearchAPIError(f"Gemini JSON parsing failed for {entity_name}: {e}") from e

    def _create_entity_enrichment_response(
        self,
        entity_name: str,
        entity_type: str,
        search_results: dict[str, Any],
        ai_synthesis: dict[str, Any],
        query: str
    ) -> dict[str, Any]:
        """
        Create entity enrichment response compatible with your analysis format.
        """
        entity_analysis = ai_synthesis.get("entity_analysis", {})
        search_quality = ai_synthesis.get("search_quality", {})

        # HYBRID APPROACH: Use LLM for verification + URL extraction for completeness
        # LLM social media extraction is too conservative, so we combine both approaches
        social_media_from_llm = entity_analysis.get("social_media", {})
        social_media_from_urls = self._extract_social_media_from_results(search_results, entity_name)
        
        # Merge: Prefer LLM's extraction but fall back to URL extraction if LLM returned empty/invalid
        social_media = {}
        for platform in ['instagram', 'tiktok', 'youtube', 'facebook', 'website']:
            llm_value = social_media_from_llm.get(platform, "")
            url_value = social_media_from_urls.get(platform, "")
            
            # Check if LLM value is actually a URL (not explanatory text or generic domain)
            is_valid_url = (
                llm_value and 
                llm_value.strip() and
                llm_value.lower() not in ['', 'n/a', 'none', 'unknown'] and
                ('http://' in llm_value.lower() or 'https://' in llm_value.lower()) and
                len(llm_value) < 200  # URLs shouldn't be super long
            )
            
            # Reject generic homepage URLs (no profile/path component)
            if is_valid_url:
                url_lower = llm_value.lower()
                # Check if URL is just the domain without a path (invalid for social media)
                generic_patterns = [
                    'instagram.com/', 'instagram.com',
                    'facebook.com/', 'facebook.com',
                    'tiktok.com/', 'tiktok.com',
                    'youtube.com/', 'youtube.com'
                ]
                # URL must have something after the domain (username, handle, etc.)
                for pattern in generic_patterns:
                    if url_lower.endswith(pattern) or url_lower == f'https://{pattern}' or url_lower == f'http://{pattern}':
                        is_valid_url = False
                        break
            
            # Use LLM value if it's a valid URL
            if is_valid_url:
                social_media[platform] = llm_value
            # Fall back to URL extraction if LLM returned empty/invalid but URL extractor found something
            elif url_value:
                social_media[platform] = url_value
        
        # Add articles from both LLM and URL extraction
        articles = []
        
        # Get articles from LLM
        llm_articles = entity_analysis.get("articles", [])
        if isinstance(llm_articles, list):
            articles.extend(llm_articles)
        
        # Get articles from URL fallback
        url_articles = social_media_from_urls.get("articles", [])
        if isinstance(url_articles, list):
            # Avoid duplicates
            existing_urls = {a.get("url") for a in articles if isinstance(a, dict)}
            for article in url_articles:
                if article.get("url") not in existing_urls:
                    articles.append(article)
        
        # Add articles to social_media if any found
        if articles:
            social_media["articles"] = articles[:5]  # Limit to 5

        return {
            "query": query,
            "entity_name": entity_name,
            "search_metadata": {
                "timestamp": self._get_current_timestamp(),
                "provider": "google_cse_with_gemini",
                "model_used": "google/gemini-2.5-flash-lite-preview-09-2025",
                "sources_analyzed": search_quality.get("sources_analyzed", 0),
                "information_richness": search_quality.get("information_richness", "unknown"),
                "confidence_level": search_quality.get("confidence_level", "unknown")
            },
            "entity": {
                "name": entity_analysis.get("name", entity_name),
                "entity_type": entity_analysis.get("entity_type", entity_type),
                "confidence": entity_analysis.get("confidence", 0.8),
                "insights": entity_analysis.get("insights", ""),
                "social_media": social_media,
                "description": entity_analysis.get("description", ""),
                "enrichment_data": {
                    "key_facts": entity_analysis.get("key_facts", []),
                    "location_info": entity_analysis.get("location_info", {}),
                    "temporal_info": entity_analysis.get("temporal_info", {}),
                    "specialization": entity_analysis.get("specialization", []),
                    "notable_associations": entity_analysis.get("notable_associations", [])
                }
            },
            "ai_generated_summary": {
                "content": entity_analysis.get("description", ""),
                "type": "gemini_synthesis",
                "word_count": len(entity_analysis.get("description", "").split()),
                "quality_indicators": search_quality
            },
            "raw_search_results": search_results,
            "cost_breakdown": {
                "google_cse_cost": search_results.get("cost", 0.0),
                "gemini_synthesis_cost": 0.0001,  # Estimated
                "total_cost": search_results.get("cost", 0.0) + 0.0001
            }
        }

    def _extract_social_media_from_results(self, search_results: dict[str, Any], entity_name: str = "") -> dict[str, str]:
        """
        Extract relevant social media links from search results with entity verification.

        Focus on: Instagram, TikTok, YouTube, Snapchat, Facebook profiles, and official websites.
        Exclude: LinkedIn, Facebook groups, generic pages.
        
        ENHANCEMENT: Verify that social media URLs likely belong to the searched entity
        to prevent cross-contamination (e.g., PATZ VAN DER SLOOT getting BOB MOLLEMA's Instagram).
        """
        social_media = {}

        for item in search_results.get("items", []):
            url = item.get("link", "")
            url_lower = url.lower()

            # Instagram profiles
            if "instagram.com" in url_lower and "/p/" not in url_lower:
                # ENHANCEMENT: Basic verification for Instagram URLs
                if self._is_social_url_likely_for_entity(url, entity_name, "instagram"):
                    social_media["instagram"] = url
            # TikTok profiles
            elif "tiktok.com" in url_lower and "/@" in url_lower:
                if self._is_social_url_likely_for_entity(url, entity_name, "tiktok"):
                    social_media["tiktok"] = url
            # YouTube channels (not individual videos)
            elif "youtube.com" in url_lower and ("/c/" in url_lower or "/channel/" in url_lower or "/@" in url_lower):
                if self._is_social_url_likely_for_entity(url, entity_name, "youtube"):
                    social_media["youtube"] = url
            # Snapchat profiles
            elif "snapchat.com" in url_lower and "/add/" in url_lower:
                if self._is_social_url_likely_for_entity(url, entity_name, "snapchat"):
                    social_media["snapchat"] = url
            # Facebook profiles (not groups or posts)
            elif "facebook.com" in url_lower and "/groups/" not in url_lower and "/posts/" not in url_lower and "/photo.php" not in url_lower:
                # Only include if it looks like a profile/page
                if any(indicator in url_lower for indicator in ["/people/", "/profile.php"]) or url_lower.endswith("facebook.com/"):
                    if self._is_social_url_likely_for_entity(url, entity_name, "facebook"):
                        social_media["facebook"] = url
            # Official websites and articles
            elif any(domain in url_lower for domain in [".com", ".nl", ".be", ".de"]) and not any(platform in url_lower for platform in ["instagram", "facebook", "twitter", "tiktok", "youtube", "linkedin"]):
                # Categorize URLs into personal sites vs articles
                entity_name_clean = entity_name.lower().replace(" ", "").replace("-", "")
                url_domain = url_lower.split('/')[2] if len(url_lower.split('/')) > 2 else url_lower
                
                # Check if entity name is in the domain (personal website)
                has_entity_name = any(
                    part in url_domain 
                    for part in entity_name.lower().split() 
                    if len(part) > 3  # Skip short words
                )
                
                # Also check concatenated name
                if not has_entity_name:
                    has_entity_name = entity_name_clean in url_domain.replace("www.", "").replace("-", "").replace("_", "")
                
                # Personal website - highest priority (domain matches entity name)
                if has_entity_name and not '.pdf' in url_lower:
                    if not social_media.get("website"):
                        social_media["website"] = url
                
                # Collect articles - URLs that don't match entity name but are about them
                elif not has_entity_name and '.pdf' not in url_lower:
                    # Article if it's not a social media platform and not the personal site
                    if "articles" not in social_media:
                        social_media["articles"] = []
                    
                    # Limit to 5 most relevant articles
                    if len(social_media["articles"]) < 5:
                        title = item.get('title', 'Article')
                        social_media["articles"].append({
                            "url": url,
                            "title": title,
                            "source": url_domain
                        })

        return social_media

    def _is_social_url_likely_for_entity(self, url: str, entity_name: str, platform: str) -> bool:
        """
        Check if a social media URL likely belongs to the searched entity.
        
        This prevents cross-contamination where search results contain mentions
        of other people's social media accounts.
        
        @param url: Social media URL to check
        @param entity_name: Name of entity being searched for
        @param platform: Social media platform (instagram, tiktok, etc.)
        @return: True if URL likely belongs to entity, False otherwise
        """
        if not entity_name or not url:
            return True  # Default to accepting if no entity name provided
        
        url_lower = url.lower()
        
        # Extract potential username from URL
        username = ""
        if platform == "instagram":
            # Extract Instagram username: instagram.com/username or instagram.com/username/
            match = re.search(r'instagram\.com/([^/?&#]+)', url_lower)
            if match:
                username = match.group(1)
        elif platform == "tiktok":
            # Extract TikTok username: tiktok.com/@username
            match = re.search(r'tiktok\.com/@([^/?&#]+)', url_lower)
            if match:
                username = match.group(1)
        elif platform == "youtube":
            # Extract YouTube username: youtube.com/@username or youtube.com/c/username
            match = re.search(r'youtube\.com/(?:@|c/)([^/?&#]+)', url_lower)
            if match:
                username = match.group(1)
        elif platform == "facebook":
            # Extract Facebook username: facebook.com/username
            match = re.search(r'facebook\.com/([^/?&#]+)', url_lower)
            if match:
                username = match.group(1)
        
        if not username:
            return True  # Accept if we can't extract username
        
        # Clean entity name for comparison
        entity_clean = entity_name.lower().replace(" ", "").replace("-", "").replace("_", "")
        username_clean = username.replace("-", "").replace("_", "").replace(".", "")
        
        # Check for obvious mismatches
        # If the username contains the entity name or vice versa, it's likely correct
        if entity_clean in username_clean or username_clean in entity_clean:
            return True
        
        # Check for common variations
        entity_parts = entity_name.lower().split()
        for part in entity_parts:
            if len(part) > 3 and part in username_clean:  # Skip very short words
                return True
        
        # If username is completely different from entity name, it's likely wrong
        # This catches cases like "bobmollema" when searching for "PATZ VAN DER SLOOT"
        logger.warning(f"🚫 Rejecting {platform} URL {url} for entity '{entity_name}' - username '{username}' doesn't match")
        return False


    def _process_search_response(self, response: dict[str, Any], query: str, response_time: float) -> dict[str, Any]:
        """
        Process and enhance Google Custom Search API response.

        @param response: Raw API response
        @type response: Dict[str, Any]
        @param query: Original search query
        @type query: str
        @param response_time: Time taken for the request
        @type response_time: float
        @return: Processed response with additional metadata
        @rtype: Dict[str, Any]
        """
        processed = {
            "query": query,
            "response_time": response_time,
            "search_metadata": {
                "timestamp": self._get_current_timestamp(),
                "api_version": GOOGLE_CSE_VERSION,
                "total_results": response.get("searchInformation", {}).get("totalResults", "0"),
                "search_time": response.get("searchInformation", {}).get("searchTime", 0.0),
                "formatted_total_results": response.get("searchInformation", {}).get("formattedTotalResults", "0"),
                "formatted_search_time": response.get("searchInformation", {}).get("formattedSearchTime", "0")
            }
        }

        # Process search information
        search_info = response.get("searchInformation", {})
        processed["search_information"] = {
            "total_results": int(search_info.get("totalResults", "0")),
            "search_time": float(search_info.get("searchTime", 0.0)),
            "formatted_total_results": search_info.get("formattedTotalResults", "0"),
            "formatted_search_time": search_info.get("formattedSearchTime", "0")
        }

        # Process search results
        items = response.get("items", [])
        processed["items"] = []
        processed["urls"] = []
        processed["domains"] = set()

        for item in items:
            processed_item = {
                "title": item.get("title", ""),
                "link": item.get("link", ""),
                "snippet": item.get("snippet", ""),
                "display_link": item.get("displayLink", ""),
                "formatted_url": item.get("formattedUrl", ""),
                "html_formatted_url": item.get("htmlFormattedUrl", ""),
                "html_snippet": item.get("htmlSnippet", ""),
                "html_title": item.get("htmlTitle", ""),
                "cache_id": item.get("cacheId"),
                "mime": item.get("mime"),
                "file_format": item.get("fileFormat")
            }

            # Add pagemap data if available (structured data)
            if "pagemap" in item:
                processed_item["pagemap"] = item["pagemap"]

            # Add image data if available
            if "image" in item:
                processed_item["image"] = item["image"]

            processed["items"].append(processed_item)

            # Collect URLs and domains
            url = item.get("link", "")
            if url:
                processed["urls"].append(url)
                domain = self._extract_domain(url)
                if domain:
                    processed["domains"].add(domain)

        # Convert domains set to sorted list
        processed["domains"] = sorted(processed["domains"])

        # Add statistics
        processed["statistics"] = {
            "results_returned": len(processed["items"]),
            "unique_domains": len(processed["domains"]),
            "has_images": any("image" in item for item in items),
            "has_structured_data": any("pagemap" in item for item in items),
            "avg_snippet_length": sum(len(item.get("snippet", "")) for item in items) / len(items) if items else 0
        }

        # Add raw response for reference
        processed["raw_api_response"] = response

        return processed

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        if not url:
            return ""
        try:
            from urllib.parse import urlparse
            return urlparse(url).netloc
        except Exception:
            return ""

    def _extract_error_details(self, http_error: HttpError) -> str:
        """Extract detailed error information from HttpError."""
        try:
            error_content = json.loads(http_error.content.decode('utf-8'))
            error_details = error_content.get("error", {})

            message = error_details.get("message", str(http_error))
            code = error_details.get("code", http_error.resp.status)

            # Add specific error guidance
            if code == 403:
                if "quota" in message.lower():
                    message += " (Check your daily quota limits)"
                elif "key" in message.lower():
                    message += " (Verify your API key is valid and enabled for Custom Search API)"
            elif code == 400:
                message += " (Check your search parameters and CSE ID)"

            return f"[{code}] {message}"

        except Exception:
            return str(http_error)

    def _get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format."""
        from datetime import datetime
        return datetime.now().isoformat()
    
    def _extract_country_code(
        self, 
        location_hint: str,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None
    ) -> Optional[str]:
        """
        Extract ISO 3166-1 alpha-2 country code from location string using LLM.
        
        Works for any language, city name, or location format:
        - "Utrecht, Netherlands" -> "NL"
        - "Berlin" -> "DE"
        - "東京" -> "JP"
        - "São Paulo, Brasil" -> "BR"
        
        No hardcoded lists - LLM understands context and languages.
        
        @param location_hint: Location string from user input
        @type location_hint: str
        @param poster_id: Poster ID for telemetry tracking
        @type poster_id: Optional[str]
        @param run_id: Run ID for telemetry tracking
        @type run_id: Optional[str]
        @param stage: Stage identifier for telemetry tracking
        @type stage: Optional[str]
        @return: ISO country code (2 letters) or None if extraction fails
        @rtype: Optional[str]
        """
        if not location_hint or not location_hint.strip():
            return None
        
        # Use OpenRouter client if available (for LLM extraction)
        if not hasattr(self, 'openrouter_client') or not self.openrouter_client:
            logger.debug("OpenRouter client not available for country code extraction")
            return None
        
        try:
            prompt = f"""Extract the ISO 3166-1 alpha-2 country code for this location.
Return ONLY the 2-letter code (e.g., NL, DE, JP, US) or "UNKNOWN" if unclear.

Location: {location_hint}

Country code:"""
            
            response = self.openrouter_client.generate_text(
                query=prompt,
                temperature=0.0,  # Deterministic
                max_tokens=10,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage
            )
            
            code = response.strip().upper()[:2]
            
            # Validate it looks like a country code (2 uppercase letters, not "UN")
            if len(code) == 2 and code.isalpha() and code != "UN":
                logger.debug(f"Extracted country code: {code} from '{location_hint}'")
                return code
            else:
                logger.debug(f"Invalid country code extracted: '{code}' from '{location_hint}'")
                
        except Exception as e:
            logger.warning(f"Country code extraction failed for '{location_hint}': {e}")
        
        return None  # Let Google infer from query context


def display_rich_results(search_data: dict[str, Any]) -> None:
    """
    Display comprehensive search results using rich formatting.

    @param search_data: Processed search data dictionary
    @type search_data: Dict[str, Any]
    """
    from apps.enrichment.utils.rich_utils import get_console

    console = get_console()
    if not console:
        # Fallback to simple display
        query = search_data.get("query", "")
        stats = search_data.get("statistics", {})
        search_info = search_data.get("search_information", {})

        print(f"\nGoogle Custom Search Results for: '{query}'")
        print(f"Response Time: {search_data.get('response_time', 0):.2f}s")
        print(f"Total Results: {search_info.get('formatted_total_results', '0')}")
        print(f"Search Time: {search_info.get('formatted_search_time', '0')}")
        print(f"Results Returned: {stats.get('results_returned', 0)}")
        print(f"Unique Domains: {stats.get('unique_domains', 0)}")

        for i, item in enumerate(search_data.get("items", []), 1):
            print(f"\n{i}. {item.get('title', '')}")
            print(f"   {item.get('link', '')}")
            print(f"   {item.get('snippet', '')}")

        return

    # Rich display
    from rich.panel import Panel
    from rich.table import Table

    query = search_data.get("query", "")
    stats = search_data.get("statistics", {})
    search_info = search_data.get("search_information", {})

    # Main summary panel
    summary_text = (
        f"🎯 [bold]Query:[/bold] {query}\n"
        f"⚡ [bold]Response Time:[/bold] {search_data.get('response_time', 0):.2f}s\n"
        f"📊 [bold]Total Results:[/bold] {search_info.get('formatted_total_results', '0')}\n"
        f"🔍 [bold]Search Time:[/bold] {search_info.get('formatted_search_time', '0')}\n"
        f"📝 [bold]Results Returned:[/bold] {stats.get('results_returned', 0)}\n"
        f"🌐 [bold]Unique Domains:[/bold] {stats.get('unique_domains', 0)}\n"
        f"🖼️  [bold]Has Images:[/bold] {'Yes' if stats.get('has_images') else 'No'}\n"
        f"📋 [bold]Structured Data:[/bold] {'Yes' if stats.get('has_structured_data') else 'No'}"
    )

    console.print(Panel(summary_text, title="📋 Google Custom Search Summary", border_style="blue"))

    # Search Results Table
    if search_data.get("items"):
        table = Table(title="🔍 Search Results", show_header=True, header_style="bold magenta")
        table.add_column("#", style="dim", width=3)
        table.add_column("Title", style="bold", min_width=25)
        table.add_column("Domain", style="cyan", width=20)
        table.add_column("Snippet", min_width=30)

        for i, item in enumerate(search_data["items"], 1):
            title = item.get("title", "")  # No truncation
            domain = item.get("display_link", "")
            snippet = item.get("snippet", "")  # No truncation

            table.add_row(str(i), title, domain, snippet)

        console.print(table)

    # Domains Panel
    if search_data.get("domains"):
        domains_text = "\n".join([f"🌐 {domain}" for domain in search_data["domains"]])
        console.print(Panel(domains_text, title="🌍 Unique Domains", border_style="green"))


def main():
    """
    Command-line interface for Google Custom Search extraction.

    Usage: python google_custom_search_extractor.py [query]
           python google_custom_search_extractor.py --json [query]  # JSON output only
    """
    import sys

    from apps.enrichment.utils.rich_utils import print_error, print_panel, setup_rich_logging

    # Configure logging for CLI usage
    setup_rich_logging()

    try:
        extractor = GoogleCustomSearchExtractor()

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
                    "🔍 [bold blue]Google Custom Search Extractor[/bold blue]\n"
                    "Search the web using Google's Custom Search API with comprehensive formatting",
                    title="Welcome to Google Custom Search"
                )
            query = input("Enter your search query: ").strip() if not json_only else ""

        if not query:
            if not json_only:
                print_error("No query provided. Exiting.")
            return

        # Execute search
        results = extractor.search(
            query=query,
            num_results=10  # Maximum results
        )

        # JSON output for programmatic use
        if json_only:
            print(json.dumps(results, indent=2, ensure_ascii=False))
        else:
            # Display rich results
            display_rich_results(results)

            # Also save JSON to file
            import os
            import tempfile

            json_filename = f"google_cse_results_{query.replace(' ', '_')[:50]}.json"
            json_path = os.path.join(tempfile.gettempdir(), json_filename)

            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)

            print_panel(
                f"💾 [bold green]Complete JSON saved to:[/bold green]\n"
                f"[cyan]{json_path}[/cyan]\n\n"
                f"📊 [bold]Search Statistics:[/bold]\n"
                f"• Total Results: {results.get('search_information', {}).get('formatted_total_results', '0')}\n"
                f"• Results Returned: {results.get('statistics', {}).get('results_returned', 0)}\n"
                f"• Unique Domains: {results.get('statistics', {}).get('unique_domains', 0)}\n"
                f"• Response Time: {results.get('response_time', 0):.2f}s",
                title="🎯 Search Complete",
                style="green"
            )

    except GoogleCustomSearchConfigurationError as e:
        if json_only:
            print(json.dumps({"error": "configuration", "message": str(e)}, indent=2))
        else:
            print_error(f"Configuration Error: {e}")
            print_error("Please ensure GOOGLE_CSE_API_KEY and GOOGLE_CSE_ID are set in your .env file")
        sys.exit(1)
    except GoogleCustomSearchAPIError as e:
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
