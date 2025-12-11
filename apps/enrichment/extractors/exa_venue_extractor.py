"""
Exa Venue Extractor - Venue Resolution using Exa Search

Purpose:
    Resolves venue information (name, address, Google Maps URL) using Exa search
    when WEB_SEARCH_PROVIDER=exa. Cost-optimized to extract text from only 1 page.

Critical Components:
    - ExaVenueExtractor: Main class for venue resolution
    - search_venue(): Primary method for resolving venues
    - _find_official_website(): Identifies official venue website from search results
    - _extract_address_with_llm(): Uses LLM to parse address from website text
    - _construct_google_maps_url(): Builds Google Maps search URL

Design Decisions:
    - Cost-optimized: Only extracts text from 1 page (official website)
    - Uses Exa search (num_results=2) without text extraction initially
    - Then extracts text from only the official website URL
    - Uses LLM to parse address from website content
    - Constructs Google Maps search URL (not canonical place URL)

Dependencies:
    - exa-py: Exa.ai Python SDK
    - OpenRouter: For LLM address extraction
"""

import json
import logging
import os
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv

from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.utils.cost_calculator import (
    APIProvider,
    CostCalculationError,
    get_global_cost_tracker,
)

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)


class ExaVenueExtractorError(Exception):
    """Base exception for Exa venue extraction failures."""
    pass


class ExaVenueExtractor:
    """
    Exa-based venue resolution for when WEB_SEARCH_PROVIDER=exa.
    
    Extracts: name, address, Google Maps search URL
    Cost-optimized to only extract text from 1 page.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Exa venue extractor.
        
        @param api_key: Exa API key (defaults to EXA_API_KEY env var)
        @type api_key: Optional[str]
        @raises ExaVenueExtractorError: If API key not provided or client fails
        """
        self.api_key = api_key or os.getenv("EXA_API_KEY")
        self._client = None
        self._available = False
        
        if not self.api_key:
            logger.warning("Exa API key not configured. Set EXA_API_KEY environment variable.")
            return
        
        try:
            from exa_py import Exa
            self._client = Exa(self.api_key)
            self._available = True
            
            # Initialize cost tracking
            self.cost_tracker = get_global_cost_tracker()
            
            # Initialize OpenRouter for LLM address extraction
            try:
                self.openrouter_client = OpenRouterClient(
                    model="google/gemini-2.5-flash-lite-preview-09-2025"
                )
                self.llm_available = True
                logger.info("Exa venue extractor initialized with LLM support")
            except Exception as e:
                self.openrouter_client = None
                self.llm_available = False
                logger.warning(f"LLM not available for address extraction: {e}")
            
            logger.info("Exa venue extractor initialized successfully")
            
        except ImportError:
            logger.error("exa-py package not installed. Run: pip install exa-py")
            raise ExaVenueExtractorError("exa-py package not installed")
        except Exception as e:
            logger.exception(f"Failed to initialize Exa client: {e}")
            raise ExaVenueExtractorError(f"Failed to initialize Exa: {e}") from e
    
    def search_venue(
        self,
        venue_name: str,
        location_hint: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Resolve venue using Exa search.
        
        Cost-optimized flow:
        1. Search for venue (num_results=2, no text) - $0.005
        2. Find official website from results
        3. Extract text from that 1 page - $0.001
        4. Parse address with LLM - ~$0.0001
        5. Construct Google Maps search URL
        
        @param venue_name: Name of venue to resolve
        @type venue_name: str
        @param location_hint: Location hint for disambiguation (e.g., "Utrecht")
        @type location_hint: Optional[str]
        @param poster_id: Poster ID for cost tracking
        @type poster_id: Optional[str]
        @param run_id: Run ID for cost tracking
        @type run_id: Optional[str]
        @param stage: Stage name for cost tracking
        @type stage: Optional[str]
        @return: Venue data dict with name, address, google_maps_uri, or None if failed
        @rtype: Optional[Dict[str, Any]]
        """
        if not self.is_available:
            logger.warning("Exa client not available for venue resolution")
            return None
        
        if not self.llm_available:
            logger.warning("LLM not available for address extraction")
            return None
        
        # Build search query
        query = venue_name
        if location_hint:
            query = f"{venue_name} {location_hint}"
        
        logger.info(f"Searching for venue: {venue_name} (location: {location_hint or 'None'})")
        
        try:
            # Step 1: Search without text extraction ($0.005)
            search_result = self._client.search(
                query=query,
                num_results=2,  # Only need top 2 to find official site
                type="neural",
            )
            
            if not search_result.results:
                logger.warning(f"No search results found for venue: {venue_name}")
                return None
            
            # Track search cost
            try:
                search_cost = self.cost_tracker.calculate_exa_cost(
                    search_type="neural",
                    num_results=len(search_result.results),
                    include_text=False,
                    include_summary=False,
                )
                self.cost_tracker.track_api_call(
                    provider=APIProvider.EXA,
                    cost=search_cost,
                    metadata={
                        "operation": "venue_search",
                        "venue_name": venue_name,
                        "location_hint": location_hint,
                        "num_results": len(search_result.results),
                    },
                    success=True,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )
            except CostCalculationError as e:
                logger.warning(f"Failed to calculate Exa search cost: {e}")
            
            # Step 2: Find official website
            official_url = self._find_official_website(search_result.results, venue_name)
            if not official_url:
                logger.warning(f"Could not identify official website for venue: {venue_name}")
                return None
            
            logger.info(f"Found official website: {official_url}")
            
            # Step 3: Extract text from just that page ($0.001)
            try:
                content_result = self._client.get_contents([official_url], text=True)
                if not content_result.results:
                    logger.warning(f"No content extracted from {official_url}")
                    return None
                
                # Get text from first (and only) result
                website_text = getattr(content_result.results[0], 'text', '')
                if not website_text:
                    logger.warning(f"No text content found in {official_url}")
                    return None
                
                # Track content extraction cost
                try:
                    content_cost = self.cost_tracker.calculate_exa_cost(
                        search_type="neural",
                        num_results=1,
                        include_text=True,
                        include_summary=False,
                    )
                    self.cost_tracker.track_api_call(
                        provider=APIProvider.EXA,
                        cost=content_cost,
                        metadata={
                            "operation": "venue_content_extraction",
                            "venue_name": venue_name,
                            "url": official_url,
                        },
                        success=True,
                        poster_id=poster_id,
                        run_id=run_id,
                        stage=stage,
                    )
                except CostCalculationError as e:
                    logger.warning(f"Failed to calculate Exa content cost: {e}")
                
            except Exception as e:
                logger.error(f"Failed to extract content from {official_url}: {e}")
                return None
            
            # Step 4: Extract address with LLM
            address = self._extract_address_with_llm(
                website_text=website_text,
                venue_name=venue_name,
                location_hint=location_hint,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            
            if not address:
                logger.warning(f"Could not extract address for venue: {venue_name}")
                return None
            
            # Step 5: Construct Google Maps URL
            maps_url = self._construct_google_maps_url(venue_name, address)
            
            logger.info(f"✅ Successfully resolved venue: {venue_name} at {address}")
            
            return {
                'name': venue_name,
                'address': address,
                'google_maps_uri': maps_url,
                'website': official_url,
            }
            
        except Exception as e:
            logger.exception(f"Exa venue search failed for '{venue_name}': {e}")
            return None
    
    def _find_official_website(self, results: list, venue_name: str) -> Optional[str]:
        """
        Find official website by matching venue name in domain.
        
        @param results: List of Exa search results
        @type results: list
        @param venue_name: Name of venue
        @type venue_name: str
        @return: URL of official website or None
        @rtype: Optional[str]
        """
        venue_words = [w.lower() for w in venue_name.split() if len(w) > 3]
        
        for result in results:
            url = result.url
            domain = urlparse(url).netloc.lower()
            
            # Remove common TLDs and www
            domain_clean = domain.replace('www.', '').split('.')[0]
            
            # Check if venue name words appear in domain
            for word in venue_words:
                if word in domain_clean:
                    logger.debug(f"Matched venue word '{word}' in domain '{domain}'")
                    return url
        
        # Fallback: return first result if no match found
        if results:
            logger.debug(f"No domain match found, using first result: {results[0].url}")
            return results[0].url
        
        return None
    
    def _extract_address_with_llm(
        self,
        website_text: str,
        venue_name: str,
        location_hint: Optional[str],
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Optional[str]:
        """
        Extract venue address from website text using LLM.
        
        @param website_text: Full text content from venue website
        @type website_text: str
        @param venue_name: Name of venue
        @type venue_name: str
        @param location_hint: Location hint for disambiguation
        @type location_hint: Optional[str]
        @param poster_id: Poster ID for cost tracking
        @type poster_id: Optional[str]
        @param run_id: Run ID for cost tracking
        @type run_id: Optional[str]
        @param stage: Stage name for cost tracking
        @type stage: Optional[str]
        @return: Extracted address string or None
        @rtype: Optional[str]
        """
        if not self.llm_available:
            return None
        
        # Limit text length only if extremely large (most website text is <50K chars)
        MAX_WEBSITE_TEXT_CHARS = 50_000
        text_snippet = (
            website_text[:MAX_WEBSITE_TEXT_CHARS] 
            if len(website_text) > MAX_WEBSITE_TEXT_CHARS 
            else website_text
        )
        
        prompt = f"""Extract the full street address for "{venue_name}" from this website content.

Location context: {location_hint or "Unknown"}

Website content:
{text_snippet}

Return ONLY the full street address (street name, number, city, postal code, country if available).
If no address is found, return "NOT_FOUND".
Do not include any explanation, just the address."""

        try:
            response = self.openrouter_client.generate_text(
                query=prompt,
                temperature=0.1,  # Low temperature for factual extraction
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            
            address = response.strip()
            
            if address.upper() == "NOT_FOUND" or not address:
                logger.warning(f"LLM could not extract address for {venue_name}")
                return None
            
            logger.debug(f"Extracted address: {address}")
            return address
            
        except Exception as e:
            logger.error(f"LLM address extraction failed: {e}")
            return None
    
    def _construct_google_maps_url(self, venue_name: str, address: str) -> str:
        """
        Construct Google Maps search URL from venue name and address.
        
        @param venue_name: Name of venue
        @type venue_name: str
        @param address: Full address
        @type address: str
        @return: Google Maps search URL
        @rtype: str
        """
        # Combine name and address for search
        query = f"{venue_name} {address}".replace(" ", "+")
        return f"https://www.google.com/maps/search/{query}"
    
    @property
    def is_available(self) -> bool:
        """Check if extractor is properly configured."""
        return self._available and self._client is not None
