"""
Google Knowledge Graph API Extractor - Standalone Utility for Entity Information

Purpose:
    Extracts structured entity information from Google's Knowledge Graph API
    based on query strings. Provides rich entity details including descriptions,
    types, images, and related information for knowledge augmentation.

Critical Components:
    - GoogleKGExtractor: Main class handling API communication and response parsing
    - extract_entities(): Primary method for querying and extracting entity data
    - _build_request_url(): Constructs proper API request URLs with parameters
    - _parse_response(): Transforms raw API response into structured data

Navigation Guide:
    1. Start with GoogleKGExtractor.extract_entities() for main functionality
    2. API configuration and URL building in _build_request_url() (lines 45-65)
    3. Response parsing and data structuring in _parse_response() (lines 67-95)
    4. Error handling and logging throughout all methods

Design Decisions:
    - Synchronous requests for simplicity and reliability
    - Comprehensive error handling with graceful degradation
    - Structured response format for consistent downstream usage
    - Configurable result limits and language preferences
    - Lightweight core with optional Rich display via utilities

Dependencies:
    - Used by: Entity enrichment services, knowledge augmentation pipelines
    - Depends on: requests, python-dotenv, logging
    - External: Google Knowledge Graph API (requires API key)

Example Usage:
    extractor = GoogleKGExtractor()
    entities = extractor.extract_entities("Amsterdam music venues")
    # Returns list of structured entity dictionaries with names, descriptions, types

Performance Notes:
    - Average response time: 200-500ms per query
    - Rate limits: Google KG API standard limits (check quota)
    - Memory usage: <1MB per query response
    - Timeout: 10 seconds for API requests
"""

import os
import logging
import time
from typing import List, Dict, Optional, Any
from urllib.parse import urlencode, quote_plus

import requests
from dotenv import load_dotenv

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
GOOGLE_KG_BASE_URL = "https://kgsearch.googleapis.com/v1/entities:search"
DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_RESULT_LIMIT = 20
DEFAULT_LANGUAGES = ["en"]


class GoogleKGExtractorError(Exception):
    """Base exception for Google Knowledge Graph extraction failures."""
    pass


class APIKeyMissingError(GoogleKGExtractorError):
    """Raised when Google KG API key is not configured."""
    pass


class APIRequestError(GoogleKGExtractorError):
    """Raised when API request fails."""
    pass


class GoogleKGExtractor:
    """
    Google Knowledge Graph API extractor for entity information.
    
    Handles querying Google's Knowledge Graph API and parsing responses
    into structured entity data for downstream processing.
    """

    def __init__(self, api_key: Optional[str] = None, timeout: float = DEFAULT_TIMEOUT_SECONDS):
        """
        Initialize Google KG extractor.

        @param api_key: Google KG API key (defaults to GOOGLE_KG_API_KEY env var)
        @type api_key: Optional[str]
        @param timeout: Request timeout in seconds
        @type timeout: float
        @raises APIKeyMissingError: If API key is not provided or found in environment
        """
        self.api_key = api_key or os.getenv("GOOGLE_KG_API_KEY")
        if not self.api_key:
            raise APIKeyMissingError(
                "Google KG API key required. Set GOOGLE_KG_API_KEY environment variable "
                "or pass api_key parameter."
            )
        
        self.timeout = timeout
        self.session = requests.Session()
        
        # Initialize cost tracking
        self.cost_tracker = get_global_cost_tracker()
        
        logger.info(f"Initialized Google KG extractor with timeout: {timeout}s")

    def extract_entities(
        self, 
        query: str, 
        limit: int = DEFAULT_RESULT_LIMIT,
        languages: List[str] = None,
        types: List[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract entities from Google Knowledge Graph API.

        @param query: Search query string
        @type query: str
        @param limit: Maximum number of results to return
        @type limit: int
        @param languages: List of language codes for results (defaults to ['en'])
        @type languages: Optional[List[str]]
        @param types: List of entity types to filter by (e.g., ['Person', 'Place'])
        @type types: Optional[List[str]]
        @return: List of structured entity dictionaries
        @rtype: List[Dict[str, Any]]
        @raises APIRequestError: If API request fails
        """
        if not query or not query.strip():
            logger.warning("Empty query provided, returning empty results")
            return []

        languages = languages or DEFAULT_LANGUAGES
        
        try:
            url = self._build_request_url(query, limit, languages, types)
            logger.info(f"Querying Google KG API: {query[:50]}...")
            
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            
            data = response.json()
            entities = self._parse_response(data)
            
            # Calculate and track cost (Google KG is free within quota)
            try:
                cost = self.cost_tracker.calculate_google_kg_cost(queries=1)
                
                # Track the API call
                self.cost_tracker.track_api_call(
                    provider=APIProvider.GOOGLE_KG,
                    cost=cost,
                    metadata={
                        "query": query[:100],  # Truncate for privacy
                        "limit": limit,
                        "languages": languages,
                        "entities_found": len(entities)
                    },
                    success=True
                )
                
                logger.info(f"Successfully extracted {len(entities)} entities for query: {query[:30]}... (cost: ${cost:.6f})")
                
            except CostCalculationError as e:
                logger.warning(f"Failed to calculate Google KG cost: {e}")
                logger.info(f"Successfully extracted {len(entities)} entities for query: {query[:30]}...")
                
            return entities
            
        except requests.exceptions.Timeout:
            error_msg = f"API request timeout ({self.timeout}s) for query: {query}"
            logger.error(error_msg)
            raise APIRequestError(error_msg)
            
        except requests.exceptions.RequestException as e:
            error_msg = f"API request failed for query '{query}': {e}"
            logger.error(error_msg)
            raise APIRequestError(error_msg)
            
        except Exception as e:
            error_msg = f"Unexpected error extracting entities for query '{query}': {e}"
            logger.exception(error_msg)
            raise APIRequestError(error_msg)

    def _build_request_url(
        self, 
        query: str, 
        limit: int, 
        languages: List[str],
        types: Optional[List[str]]
    ) -> str:
        """
        Build Google KG API request URL with parameters.

        @param query: Search query string
        @param limit: Result limit
        @param languages: Language codes
        @param types: Entity types filter
        @return: Complete API request URL
        """
        params = {
            "query": query,
            "key": self.api_key,
            "limit": min(limit, 500),  # API maximum
            "languages": ",".join(languages)
        }
        
        if types:
            params["types"] = ",".join(types)
            
        return f"{GOOGLE_KG_BASE_URL}?{urlencode(params)}"

    def _parse_response(self, response_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Parse Google KG API response into comprehensive structured entity data.

        @param response_data: Raw API response data
        @return: List of structured entity dictionaries with all available fields
        """
        entities = []
        
        for item in response_data.get("itemListElement", []):
            try:
                result = item.get("result", {})
                
                # Core entity information
                entity = {
                    "id": result.get("@id", ""),
                    "name": result.get("name", ""),
                    "description": result.get("description", ""),
                    "types": result.get("@type", []),
                    "score": item.get("resultScore", 0.0)
                }
                
                # Detailed description with source attribution
                detailed_desc = result.get("detailedDescription", {})
                if detailed_desc:
                    entity["detailed_description"] = {
                        "article_body": detailed_desc.get("articleBody", ""),
                        "source_url": detailed_desc.get("url", ""),
                        "license": detailed_desc.get("license", "")
                    }
                else:
                    entity["detailed_description"] = {}
                
                # Image information
                image_info = result.get("image", {})
                if image_info:
                    entity["image"] = {
                        "url": image_info.get("contentUrl", ""),
                        "width": image_info.get("width", 0),
                        "height": image_info.get("height", 0)
                    }
                else:
                    entity["image"] = {}
                
                # Official URL
                entity["url"] = result.get("url", "")
                
                # Same-as links (Wikipedia, Wikidata, etc.)
                entity["same_as"] = result.get("sameAs", [])
                
                # Additional identifiers and properties
                if "identifier" in result:
                    entity["identifiers"] = result["identifier"]
                
                # Store raw result for debugging and future field discovery
                entity["_raw_fields"] = {k: v for k, v in result.items() 
                                       if k not in ["@id", "name", "description", "@type", 
                                                   "detailedDescription", "image", "url", "sameAs", "identifier"]}
                
                entities.append(entity)
                
            except Exception as e:
                logger.warning(f"Failed to parse entity from response item: {e}")
                continue
                
        return sorted(entities, key=lambda x: x["score"], reverse=True)

    def get_detailed_entity(self, query: str) -> Optional[Dict[str, Any]]:
        """
        Get the most detailed information for the top-scoring entity.

        @param query: Search query string
        @type query: str
        @return: Detailed entity information or None if no entities found
        @rtype: Optional[Dict[str, Any]]
        """
        entities = self.extract_entities(query, limit=1)
        if not entities:
            return None
            
        top_entity = entities[0]
        
        # Log all available raw fields for debugging
        logger.info(f"Raw fields available for '{top_entity['name']}': {list(top_entity['_raw_fields'].keys())}")
        
        return top_entity


def display_entity_rich(entity: Dict[str, Any], query: str, total_found: int) -> None:
    """
    Display entity information using Rich formatting.

    @param entity: Entity data dictionary
    @param query: Original search query
    @param total_found: Total number of entities found
    """
    from de_onderbuik.utils.rich_utils import get_console, print_panel, print_key_value_pairs
    
    console = get_console()
    if not console:
        # Fallback to simple display
        print(f"\n🔍 Knowledge Graph Result")
        print(f"Query: '{query}' • Found: {total_found} entities • Showing: Top Result")
        print(f"🏆 {entity['name']} (Score: {entity['score']:.2f})")
        print(f"📝 Description: {entity['description']}")
        return
    
    # Rich display
    from rich.text import Text
    from rich.table import Table
    from rich.panel import Panel
    from rich import box
    
    # Create main title
    title = Text(f"🔍 Knowledge Graph Result", style="bold magenta")
    subtitle = Text(f"Query: '{query}' • Found: {total_found} entities • Showing: Top Result", 
                   style="dim italic")
    
    # Entity header with name and score
    header_text = Text()
    header_text.append(f"🏆 {entity['name']}", style="bold cyan")
    header_text.append(f" (Score: {entity['score']:.2f})", style="bold yellow")
    
    # Create main info table
    info_table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
    info_table.add_column("Field", style="bold blue", width=18)
    info_table.add_column("Value", style="white")
    
    # Add basic information
    info_table.add_row("🆔 ID", entity['id'])
    info_table.add_row("📝 Description", entity['description'])
    info_table.add_row("🏷️ Types", ', '.join(entity['types']))
    
    if entity['url']:
        info_table.add_row("🌐 Official URL", entity['url'])
    
    if entity['image'].get('url'):
        info_table.add_row("🖼️ Image", entity['image']['url'])
    
    if entity['same_as']:
        same_as_text = ', '.join(entity['same_as'][:2])
        if len(entity['same_as']) > 2:
            same_as_text += f" +{len(entity['same_as']) - 2} more"
        info_table.add_row("🔗 Same As", same_as_text)
    
    if entity.get('identifiers'):
        info_table.add_row("🔍 Identifiers", str(entity['identifiers']))
    
    # Display everything
    console.print()
    console.print(Panel(title, subtitle=subtitle, border_style="magenta"))
    console.print()
    console.print(Panel(header_text, border_style="cyan"))
    console.print()
    console.print(Panel(info_table, title="📊 Entity Information", border_style="blue"))
    
    # Detailed description in separate panel
    if entity['detailed_description'].get('article_body'):
        desc_text = entity['detailed_description']['article_body']
        source_info = ""
        if entity['detailed_description'].get('source_url'):
            source_info = f"\n\n📚 Source: {entity['detailed_description']['source_url']}"
        
        console.print()
        console.print(Panel(
            desc_text + source_info,
            title="📖 Detailed Description",
            border_style="green"
        ))
    
    # Additional fields if any
    if entity['_raw_fields']:
        console.print()
        console.print(Panel(
            f"🔧 Additional Fields: {', '.join(entity['_raw_fields'].keys())}",
            title="🛠️ Raw Fields",
            border_style="yellow"
        ))
    
    console.print()


def main():
    """
    CLI entry point for standalone usage with Rich formatting.
    
    Usage: python google_kg_extractor.py "query string"
    """
    import sys
    from de_onderbuik.utils.rich_utils import setup_rich_logging, print_panel, print_error
    
    # Setup Rich logging for CLI
    setup_rich_logging()
    
    if len(sys.argv) != 2:
        print_error("Usage: python google_kg_extractor.py 'query string'")
        sys.exit(1)
    
    query = sys.argv[1]
    
    try:
        print_panel(f"Searching for: '{query}'", title="🔍 Google Knowledge Graph Search", style="blue")
        
        extractor = GoogleKGExtractor()
        entities = extractor.extract_entities(query)
        
        if not entities:
            print_error(f"No entities found for query: '{query}'")
            sys.exit(1)
        
        # Show only the top entity with Rich formatting
        top_entity = entities[0]
        display_entity_rich(top_entity, query, len(entities))
                
    except APIKeyMissingError as e:
        print_error(f"{e}\n\nPlease set GOOGLE_KG_API_KEY in your .env file.")
        sys.exit(1)
    except APIRequestError as e:
        print_error(str(e))
        sys.exit(1)
    except Exception as e:
        print_error(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()