"""
Exa.ai Search Extractor - Semantic Web Search and Information Retrieval

Purpose:
    Primary web search provider using Exa.ai's semantic search capabilities.
    Provides full text extraction, built-in summaries, and neural search.

Critical Components:
    - ExaExtractor: Main class implementing WebSearchExtractor interface
    - search(): Basic search with optional text/summary extraction
    - search_with_ai_synthesis(): Entity enrichment with Gemini synthesis

Design Decisions:
    - Uses Exa's neural search (type="auto") for semantic matching
    - Leverages built-in text extraction (no separate scraping needed)
    - Optionally uses Exa's summary feature OR Gemini synthesis
    - Falls back to Google CSE if Exa is unavailable

Dependencies:
    - exa-py: Exa.ai Python SDK
    - OpenRouter: For Gemini synthesis (shared with Google CSE)
"""

import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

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
DEFAULT_MAX_RESULTS = 2  # Cost-optimized: reduced from 10 to limit content extraction costs


class ExaAPIError(Exception):
    """Base exception for Exa API related errors."""
    pass


class ExaConfigurationError(ExaAPIError):
    """Raised when Exa API configuration is invalid."""
    pass


class ExaExtractor(WebSearchExtractor):
    """
    Exa.ai search client for semantic web search and content extraction.
    
    Primary search provider with neural/semantic search capabilities.
    Implements WebSearchExtractor interface for interchangeability with Google CSE.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Exa extractor.
        
        @param api_key: Exa API key (defaults to EXA_API_KEY env var)
        @type api_key: Optional[str]
        @raises ExaConfigurationError: If API key not provided
        """
        self.api_key = api_key or os.getenv("EXA_API_KEY")
        self._client = None
        self._available = False
        
        if not self.api_key:
            logger.warning(
                "Exa API key not configured. Set EXA_API_KEY environment variable."
            )
            return
        
        try:
            from exa_py import Exa
            self._client = Exa(self.api_key)
            self._available = True
            
            # Initialize cost tracking
            self.cost_tracker = get_global_cost_tracker()
            
            # Initialize OpenRouter for Gemini synthesis
            try:
                self.openrouter_client = OpenRouterClient(
                    model="google/gemini-2.5-flash-lite-preview-09-2025"
                )
                self.ai_synthesis_available = True
                logger.info("Exa extractor initialized with Gemini synthesis")
            except Exception as e:
                self.openrouter_client = None
                self.ai_synthesis_available = False
                logger.warning(f"Gemini synthesis not available: {e}")
            
            logger.info("Exa search client initialized successfully")
            
        except ImportError:
            logger.error("exa-py package not installed. Run: pip install exa-py")
            raise ExaConfigurationError("exa-py package not installed")
        except Exception as e:
            logger.exception(f"Failed to initialize Exa client: {e}")
            raise ExaConfigurationError(f"Failed to initialize Exa: {e}") from e
    
    @property
    def provider_name(self) -> str:
        """Return provider identifier."""
        return "exa"
    
    @property
    def is_available(self) -> bool:
        """Check if provider is properly configured."""
        return self._available and self._client is not None
    
    def search(
        self,
        query: str,
        num_results: int = DEFAULT_MAX_RESULTS,
        location_hint: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        include_text: bool = True,
        include_summary: bool = False,
        search_type: str = "auto",
        category: Optional[str] = None,
        **kwargs
    ) -> SearchResponse:
        """
        Execute Exa search with optional content extraction.
        
        @param query: Search query string
        @param num_results: Number of results (max 100 for neural)
        @param location_hint: Location for user context
        @param poster_id: Poster ID for cost tracking
        @param run_id: Run ID for cost tracking
        @param stage: Stage name for cost tracking
        @param include_text: Extract full page text (costs extra)
        @param include_summary: Generate per-page summaries (costs extra)
        @param search_type: "auto", "neural", or "keyword"
        @param category: Filter by category (company, news, github, tweet, etc.)
        @return: SearchResponse with results
        @raises ExaAPIError: For API failures
        """
        if not self.is_available:
            raise ExaAPIError("Exa client not available")
        
        if not query or not query.strip():
            raise ExaAPIError("Query cannot be empty")
        
        logger.info(
            f"Executing Exa search: query='{query[:50]}...', "
            f"num_results={num_results}, type={search_type}"
        )
        
        try:
            start_time = time.time()
            
            # Build search parameters
            search_params = {
                "query": query,
                "num_results": min(num_results, 100),  # Exa max is 100
                "type": search_type,
            }
            
            # Add category filter if provided
            if category:
                search_params["category"] = category
            
            # Note: Exa Python SDK doesn't support userLocation parameter
            # Location context can be included in the query string if needed
            
            # Execute search with content extraction if needed
            if include_text or include_summary:
                # Use search_and_contents for text/summary extraction
                result = self._client.search_and_contents(
                    **search_params,
                    text=include_text,
                    summary={"query": f"Summarize this page about {query}"} if include_summary else None,
                )
            else:
                # Use basic search without content extraction
                result = self._client.search(**search_params)
            
            response_time = time.time() - start_time
            
            # Determine resolved search type
            resolved_type = getattr(result, 'resolved_search_type', search_type) if hasattr(result, 'resolved_search_type') else search_type
            
            # Calculate cost
            cost = self._calculate_search_cost(
                search_type=resolved_type,
                num_results=len(result.results) if result.results else 0,
                include_text=include_text,
                include_summary=include_summary,
            )
            
            # Track cost
            self.cost_tracker.track_api_call(
                provider=APIProvider.EXA,
                cost=cost,
                metadata={
                    "operation": "search",
                    "query": query[:100],
                    "num_results": len(result.results) if result.results else 0,
                    "search_type": search_type,
                    "resolved_search_type": resolved_type,
                    "include_text": include_text,
                    "include_summary": include_summary,
                },
                duration_ms=response_time * 1000,
                success=True,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            
            # Convert to standardized format
            standardized_results = []
            if result.results:
                for r in result.results:
                    # Extract text - Exa returns text as attribute
                    text_content = getattr(r, 'text', '') or ''
                    summary_content = getattr(r, 'summary', '') or ''
                    
                    standardized_results.append(SearchResult(
                        url=r.url,
                        title=r.title or "",
                        snippet=text_content[:500] if text_content else "",
                        published_date=getattr(r, 'published_date', None),
                        author=getattr(r, 'author', None),
                        domain=self._extract_domain(r.url),
                        score=getattr(r, 'score', None),
                        full_text=text_content if text_content else None,
                        summary=summary_content if summary_content else None,
                    ))
            
            logger.info(f"Exa search completed: {len(standardized_results)} results, ${cost:.6f}")
            
            return SearchResponse(
                query=query,
                provider=self.provider_name,
                results=standardized_results,
                total_results=len(standardized_results),
                response_time=response_time,
                cost=cost,
                raw_response={"results": [r.__dict__ for r in result.results]} if result.results else {},
            )
            
        except Exception as e:
            logger.exception(f"Exa search failed: {e}")
            raise ExaAPIError(f"Exa search failed: {e}") from e
    
    def search_with_ai_synthesis(
        self,
        query: str,
        entity_name: str,
        entity_type: str = "Unknown",
        num_results: int = DEFAULT_MAX_RESULTS,
        location_hint: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        **kwargs
    ) -> EntityEnrichmentResult:
        """
        Search and synthesize results into entity enrichment format.
        
        Uses Exa's full text extraction + Gemini for synthesis.
        
        @param query: Search query string
        @param entity_name: Name of entity being enriched
        @param entity_type: Type of entity
        @param num_results: Number of results
        @param location_hint: Location for disambiguation
        @param poster_id: Poster ID for cost tracking
        @param run_id: Run ID for cost tracking
        @param stage: Stage name for cost tracking
        @return: EntityEnrichmentResult with enriched entity
        """
        if not self.is_available:
            raise ExaAPIError("Exa client not available")
        
        if not self.ai_synthesis_available:
            raise ExaAPIError("AI synthesis not available - OpenRouter not configured")
        
        logger.info(f"Exa AI-enhanced search for: {entity_name} ({entity_type})")
        
        # Search with full text extraction
        search_response = self.search(
            query=query,
            num_results=num_results,
            location_hint=location_hint,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            include_text=True,
            include_summary=False,  # We'll use Gemini instead
            search_type="auto",
        )
        
        # Extract text snippets for synthesis
        snippets = []
        urls = []
        for r in search_response.results:
            text = r.full_text or r.snippet
            if text:
                snippets.append(text[:2000])  # Limit per-result text
                urls.append(r.url)
        
        if not snippets:
            raise ExaAPIError(f"No content found for entity {entity_name}")
        
        # Synthesize with Gemini (reuse Google CSE's synthesis logic)
        ai_response = self._synthesize_with_gemini(
            entity_name=entity_name,
            entity_type=entity_type,
            snippets=snippets,
            urls=urls,
            query=query,
            location_hint=location_hint,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        
        # Build response
        entity_analysis = ai_response.get("entity_analysis", {})
        search_quality = ai_response.get("search_quality", {})
        
        # Extract social media (combine LLM + URL extraction)
        social_media = self._extract_social_media(
            entity_analysis.get("social_media", {}),
            search_response.results,
            entity_name,
        )
        
        return EntityEnrichmentResult(
            query=query,
            entity_name=entity_name,
            provider=self.provider_name,
            entity={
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
                    "notable_associations": entity_analysis.get("notable_associations", []),
                },
            },
            search_metadata={
                "timestamp": self._get_timestamp(),
                "provider": "exa_with_gemini",
                "model_used": "google/gemini-2.5-flash-lite-preview-09-2025",
                "sources_analyzed": len(snippets),
                "information_richness": search_quality.get("information_richness", "medium"),
                "confidence_level": search_quality.get("confidence_level", "medium"),
            },
            ai_generated_summary={
                "content": entity_analysis.get("description", ""),
                "type": "gemini_synthesis",
                "word_count": len(entity_analysis.get("description", "").split()),
            },
            raw_search_results=search_response.raw_response,
            cost_breakdown={
                "exa_search_cost": search_response.cost,
                "gemini_synthesis_cost": 0.0001,  # Estimated
                "total_cost": search_response.cost + 0.0001,
            },
        )
    
    def _calculate_search_cost(
        self,
        search_type: str,
        num_results: int,
        include_text: bool,
        include_summary: bool,
    ) -> float:
        """Calculate Exa API cost based on usage."""
        try:
            cost = self.cost_tracker.calculate_exa_cost(
                search_type=search_type,
                num_results=num_results,
                include_text=include_text,
                include_summary=include_summary,
            )
            return cost
        except CostCalculationError:
            # Fallback calculation if cost tracker doesn't have method yet
            cost = 0.0
            
            # Search cost
            if search_type == "keyword":
                cost += 0.0025  # $2.50/1000
            else:  # neural or auto
                if num_results <= 25:
                    cost += 0.005  # $5/1000
                else:
                    cost += 0.025  # $25/1000
            
            # Content costs (per page)
            if include_text:
                cost += num_results * 0.001  # $1/1000 pages
            if include_summary:
                cost += num_results * 0.001  # $1/1000 pages
            
            return cost
    
    def _synthesize_with_gemini(
        self,
        entity_name: str,
        entity_type: str,
        snippets: List[str],
        urls: List[str],
        query: str,
        location_hint: Optional[str],
        poster_id: Optional[str],
        run_id: Optional[str],
        stage: Optional[str],
    ) -> Dict[str, Any]:
        """
        Synthesize search results using Gemini.
        
        Uses the same prompt as GoogleCustomSearchExtractor for consistency.
        """
        # Combine snippets into context
        context = "\n\n".join([f"Source {i+1}: {s}" for i, s in enumerate(snippets)])
        
        # Use same prompt as Google CSE (copy from google_custom_search_extractor.py lines 588-702)
        prompt = f"""CRITICAL: You must respond with ONLY valid JSON. No explanations, no markdown, no extra text.

Analyze ONLY information specifically about "{entity_name}" from these search results.

ENTITY FOCUS: Only extract information that is clearly and directly about "{entity_name}".
LOCATION CONTEXT: This entity is associated with an event in {location_hint or "Unknown location"}.

WRITING STYLE (CRITICAL):
- Be direct and declarative: "X is a Y" not "X is identified as a Y"
- Avoid hedging language
- State facts confidently when evidence supports them
- NEVER include meta-commentary about the search process

Search Results:
{context}

{{
    "entity_analysis": {{
        "name": "{entity_name}",
        "entity_type": "Determine the most accurate type",
        "confidence": 0.0-1.0,
        "insights": "Brief insights",
        "description": "2-3 sentence description",
        "key_facts": ["List of 3-5 key facts"],
        "location_info": {{"city": "", "country": "", "venue_address": ""}},
        "temporal_info": {{"founding_year": "", "event_dates": [], "active_period": ""}},
        "specialization": ["List of specializations"],
        "notable_associations": ["List of associations"],
        "social_media": {{
            "instagram": "",
            "tiktok": "",
            "youtube": "",
            "facebook": "",
            "website": ""
        }},
        "articles": []
    }},
    "search_quality": {{
        "sources_analyzed": {len(snippets)},
        "information_richness": "low/medium/high",
        "confidence_level": "low/medium/high"
    }}
}}"""
        
        ai_content = self.openrouter_client.generate_text(
            query=prompt,
            temperature=0.3,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        
        # Parse JSON response
        cleaned = ai_content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0]
        
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            logger.error(f"Gemini JSON parsing failed: {cleaned[:200]}...")
            raise ExaAPIError(f"JSON parsing failed: {e}") from e
    
    def _extract_social_media(
        self,
        llm_social: Dict[str, str],
        results: List[SearchResult],
        entity_name: str,
    ) -> Dict[str, Any]:
        """Extract social media URLs from LLM output and search results."""
        social = {}
        
        # Prefer LLM-extracted URLs
        for platform in ['instagram', 'tiktok', 'youtube', 'facebook', 'website']:
            llm_val = llm_social.get(platform, "")
            if llm_val and llm_val.startswith("http"):
                social[platform] = llm_val
        
        # Fall back to URL extraction from results
        for r in results:
            url = r.url.lower()
            if "instagram.com" in url and "instagram" not in social:
                social["instagram"] = r.url
            elif "tiktok.com" in url and "tiktok" not in social:
                social["tiktok"] = r.url
            elif "youtube.com" in url and "youtube" not in social:
                social["youtube"] = r.url
            elif "facebook.com" in url and "facebook" not in social:
                social["facebook"] = r.url
        
        return social
    
    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        try:
            from urllib.parse import urlparse
            return urlparse(url).netloc
        except Exception:
            return ""
    
    def _extract_country_code(self, location: str) -> str:
        """Extract country code from location hint."""
        # Simple mapping - could be enhanced with LLM
        location_lower = location.lower() if location else ""
        if any(x in location_lower for x in ["netherlands", "utrecht", "amsterdam", "rotterdam"]):
            return "NL"
        elif any(x in location_lower for x in ["germany", "berlin", "munich"]):
            return "DE"
        elif any(x in location_lower for x in ["belgium", "brussels", "antwerp"]):
            return "BE"
        return "NL"  # Default
    
    def _get_timestamp(self) -> str:
        """Get current ISO timestamp."""
        from datetime import datetime
        return datetime.now().isoformat()

