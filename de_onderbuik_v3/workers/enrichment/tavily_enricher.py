"""
Tavily search integration for entity enrichment.

This module integrates Tavily web search API for gathering additional
information about entities with cost optimization and rate limiting.

Key Features:
- Tavily API integration
- Entity-specific search queries
- Caching for cost optimization
- Built-in rate limiting
- Result synthesis

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
import json
import os
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

import aiohttp
import structlog

from ...core.config.settings import Settings
from .entity_extractor import Entity

logger = structlog.get_logger(__name__)


class RateLimitException(Exception):
    """Exception raised when rate limit is reached."""
    
    def __init__(self, message: str, retry_after: Optional[int] = None):
        """
        Initialize rate limit exception.
        
        @param message: Error message
        @type message: str
        @param retry_after: Seconds to wait before retry
        @type retry_after: Optional[int]
        """
        super().__init__(message)
        self.retry_after = retry_after


class TavilyEnricher:
    """
    Enrich entities using Tavily web search with cost optimization.
    
    This service uses Tavily's search API to gather additional information
    about entities, with built-in caching and rate limiting.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize Tavily enricher.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        """
        self.settings = settings or Settings()
        
        # Get Tavily API key from environment or settings
        self.api_key = os.getenv("TAVILY_API_KEY", "")
        if not self.api_key:
            logger.warning("TAVILY_API_KEY not found in environment")
        
        self.api_url = "https://api.tavily.com/search"
        
        # Rate limiting configuration
        self.max_retries = 3
        self.requests_per_minute = 60  # Tavily's rate limit
        self.last_request_time = None
        self.request_count = 0
        self.request_window_start = datetime.now()
        
        # Cache will be handled by EntityCache
        self.cache = None  # Will be injected
        
        self.logger = logger.bind(service="tavily_enricher")
    
    async def enrich_entity(self, entity: Entity) -> Optional[str]:
        """
        Search for additional information about entity with rate limiting.
        
        @param entity: Entity to enrich
        @type entity: Entity
        @return: Enrichment text or None
        @rtype: Optional[str]
        """
        self.logger.info(
            "Starting entity enrichment",
            entity_name=entity.name,
            category=entity.category
        )
        
        # Check cache first if available
        if self.cache:
            cached = await self.cache.get(entity.name, entity.category)
            if cached and cached.age_days < 7:
                self.logger.info(
                    "Using cached enrichment",
                    entity_name=entity.name,
                    age_days=cached.age_days
                )
                return cached.enrichment
        
        # Build search query
        query = self.build_query(entity)
        
        # Perform search with rate limiting and retries
        for attempt in range(self.max_retries):
            try:
                # Check and enforce rate limit
                await self._check_rate_limit()
                
                # Tavily search with specific parameters
                results = await self._search_tavily(query, entity.category)
                
                if not results:
                    self.logger.warning(
                        "No results from Tavily",
                        entity_name=entity.name,
                        query=query
                    )
                    return None
                
                # Synthesize findings into enrichment text
                enrichment = await self.synthesize_results(entity, results)
                
                # Cache result if cache is available
                if self.cache and enrichment:
                    await self.cache.store(entity.name, entity.category, enrichment)
                
                return enrichment
                
            except RateLimitException as e:
                if attempt < self.max_retries - 1:
                    delay = e.retry_after or (60 * (2 ** attempt))
                    self.logger.warning(
                        f"Rate limit hit, retry {attempt + 1}/{self.max_retries} after {delay}s",
                        entity_name=entity.name
                    )
                    await asyncio.sleep(delay)
                else:
                    # Max retries reached, propagate to worker for requeue
                    raise
                    
            except Exception as e:
                self.logger.error(
                    f"Tavily search error: {e}",
                    entity_name=entity.name,
                    attempt=attempt + 1
                )
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(10 * (attempt + 1))
                else:
                    return None
        
        return None
    
    def build_query(self, entity: Entity) -> str:
        """
        Create optimal search query for entity.
        
        @param entity: Entity to build query for
        @type entity: Entity
        @return: Search query string
        @rtype: str
        """
        if entity.category == "venue":
            # Include location context for venues
            return f'{entity.name} venue location capacity history Amsterdam Netherlands'
            
        elif entity.category == "artist":
            # Focus on music/performance context
            return f'{entity.name} musician artist genre albums spotify discography'
            
        elif entity.category == "organizer":
            # Focus on events and company info
            return f'{entity.name} events organizer promoter company Netherlands'
            
        else:
            # Generic query
            return f'{entity.name} {entity.category}'
    
    async def _check_rate_limit(self) -> None:
        """
        Check and enforce rate limiting.
        
        @raises: RateLimitException if rate limit exceeded
        """
        now = datetime.now()
        
        # Reset counter if window has passed
        if now - self.request_window_start > timedelta(minutes=1):
            self.request_count = 0
            self.request_window_start = now
        
        # Check if we've exceeded rate limit
        if self.request_count >= self.requests_per_minute:
            seconds_until_reset = 60 - (now - self.request_window_start).seconds
            raise RateLimitException(
                f"Rate limit exceeded: {self.requests_per_minute}/min",
                retry_after=seconds_until_reset
            )
        
        # Enforce minimum delay between requests (1 second)
        if self.last_request_time:
            elapsed = (now - self.last_request_time).total_seconds()
            if elapsed < 1:
                await asyncio.sleep(1 - elapsed)
        
        # Update counters
        self.request_count += 1
        self.last_request_time = datetime.now()
    
    async def _search_tavily(self, query: str, category: str) -> List[Dict[str, Any]]:
        """
        Perform Tavily search with appropriate parameters.
        
        @param query: Search query
        @type query: str
        @param category: Entity category for domain filtering
        @type category: str
        @return: Search results
        @rtype: List[Dict[str, Any]]
        """
        if not self.api_key:
            self.logger.error("Tavily API key not configured")
            return []
        
        # Configure search parameters based on category
        search_params = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": "advanced",  # Better results
            "max_results": 5,           # Limit for cost
            "include_answer": True,      # Get AI-generated answer
            "include_raw_content": False, # Save bandwidth
        }
        
        # Add domain filtering based on category
        if category == "venue":
            search_params["include_domains"] = [
                "wikipedia.org",
                "amsterdam.nl",
                "iamsterdam.com",
                "tripadvisor.com"
            ]
        elif category == "artist":
            search_params["include_domains"] = [
                "wikipedia.org",
                "last.fm",
                "spotify.com",
                "musicbrainz.org",
                "allmusic.com",
                "discogs.com"
            ]
        
        # Always exclude social media for quality
        search_params["exclude_domains"] = [
            "facebook.com",
            "instagram.com",
            "twitter.com",
            "x.com",
            "tiktok.com"
        ]
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    json=search_params,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 429:
                        # Rate limit error from API
                        retry_after = response.headers.get("Retry-After")
                        raise RateLimitException(
                            "Tavily API rate limit",
                            retry_after=int(retry_after) if retry_after else 60
                        )
                    
                    if response.status != 200:
                        error_text = await response.text()
                        self.logger.error(
                            f"Tavily API error {response.status}: {error_text}"
                        )
                        return []
                    
                    data = await response.json()
                    
                    # Extract results
                    results = []
                    
                    # Add AI answer if available
                    if data.get("answer"):
                        results.append({
                            "title": "AI Summary",
                            "snippet": data["answer"],
                            "score": 1.0
                        })
                    
                    # Add search results
                    for result in data.get("results", [])[:3]:
                        results.append({
                            "title": result.get("title", ""),
                            "snippet": result.get("content", ""),
                            "url": result.get("url", ""),
                            "score": result.get("score", 0.5)
                        })
                    
                    self.logger.info(
                        "Tavily search completed",
                        query=query[:50],
                        num_results=len(results)
                    )
                    
                    return results
                    
        except RateLimitException:
            raise
        except Exception as e:
            self.logger.error(
                f"Tavily API request failed: {e}",
                error_type=type(e).__name__
            )
            return []
    
    async def synthesize_results(
        self,
        entity: Entity,
        search_results: List[Dict[str, Any]]
    ) -> str:
        """
        Convert search results into contextual enrichment.
        
        @param entity: Entity being enriched
        @type entity: Entity
        @param search_results: Search results from Tavily
        @type search_results: List[Dict[str, Any]]
        @return: Synthesized enrichment text
        @rtype: str
        """
        if not search_results:
            return ""
        
        # Prepare findings summary
        findings = []
        for result in search_results[:3]:  # Top 3 results
            if result.get("snippet"):
                findings.append(result["snippet"][:200])  # Limit length
        
        if not findings:
            return ""
        
        # Create enrichment based on category
        if entity.category == "venue":
            enrichment = self._synthesize_venue_info(entity.name, findings)
        elif entity.category == "artist":
            enrichment = self._synthesize_artist_info(entity.name, findings)
        elif entity.category == "organizer":
            enrichment = self._synthesize_organizer_info(entity.name, findings)
        else:
            enrichment = self._synthesize_generic_info(entity.name, findings)
        
        return enrichment
    
    def _synthesize_venue_info(self, venue_name: str, findings: List[str]) -> str:
        """
        Synthesize venue information into enrichment text.
        
        @param venue_name: Name of the venue
        @type venue_name: str
        @param findings: Search result snippets
        @type findings: List[str]
        @return: Venue enrichment text
        @rtype: str
        """
        # Extract key information from findings
        info_parts = []
        
        for finding in findings:
            finding_lower = finding.lower()
            
            # Look for capacity information
            if "capacity" in finding_lower or "seats" in finding_lower:
                info_parts.append(finding)
            # Look for location details
            elif "located" in finding_lower or "address" in finding_lower:
                info_parts.append(finding)
            # Look for history
            elif "founded" in finding_lower or "opened" in finding_lower or "built" in finding_lower:
                info_parts.append(finding)
            # Look for venue type
            elif "venue" in finding_lower or "theater" in finding_lower or "club" in finding_lower:
                info_parts.append(finding)
        
        if info_parts:
            # Combine into natural text
            enrichment = f"{venue_name} is a notable venue. "
            enrichment += " ".join(info_parts[:2])  # Limit to 2 most relevant pieces
            return enrichment
        
        return ""
    
    def _synthesize_artist_info(self, artist_name: str, findings: List[str]) -> str:
        """
        Synthesize artist information into enrichment text.
        
        @param artist_name: Name of the artist
        @type artist_name: str
        @param findings: Search result snippets
        @type findings: List[str]
        @return: Artist enrichment text
        @rtype: str
        """
        info_parts = []
        
        for finding in findings:
            finding_lower = finding.lower()
            
            # Look for genre information
            if any(term in finding_lower for term in ["genre", "style", "music"]):
                info_parts.append(finding)
            # Look for discography
            elif any(term in finding_lower for term in ["album", "release", "single"]):
                info_parts.append(finding)
            # Look for background
            elif any(term in finding_lower for term in ["formed", "born", "origin"]):
                info_parts.append(finding)
        
        if info_parts:
            enrichment = f"{artist_name} is "
            enrichment += " ".join(info_parts[:2])
            return enrichment
        
        return ""
    
    def _synthesize_organizer_info(self, organizer_name: str, findings: List[str]) -> str:
        """
        Synthesize organizer information into enrichment text.
        
        @param organizer_name: Name of the organizer
        @type organizer_name: str
        @param findings: Search result snippets
        @type findings: List[str]
        @return: Organizer enrichment text
        @rtype: str
        """
        if findings:
            enrichment = f"{organizer_name} is known for organizing events. "
            enrichment += findings[0][:150]  # Use first finding, limited length
            return enrichment
        
        return ""
    
    def _synthesize_generic_info(self, entity_name: str, findings: List[str]) -> str:
        """
        Synthesize generic entity information.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param findings: Search result snippets
        @type findings: List[str]
        @return: Generic enrichment text
        @rtype: str
        """
        if findings:
            return f"Additional information about {entity_name}: {findings[0][:150]}"
        
        return ""
