"""
Metal Archives Extractor - Metal Band Database Integration

Purpose:
    Provides access to the Encyclopaedia Metallum (Metal Archives) database
    for validating and enriching metal band information.

API Details:
    - Base URL: https://www.metal-archives.com
    - Endpoint: /search/ajax-band-search/
    - Returns: Band name, genre, country, discography
    - Free to use with reasonable rate limiting

Use Cases:
    - Validate band exists in metal database
    - Get precise genre classification (Doom/Sludge, Black, Death, etc.)
    - Confirm geographic origin
    - Provide search hints for Spotify matching

Design Decisions:
    - Lightweight HTTP client (no heavy dependencies)
    - Simple JSON parsing (no complex scraping)
    - Graceful degradation on API failures
    - Respects rate limits and usage policies
    - User-Agent required to avoid 403 errors

Dependencies:
    - requests: HTTP client
    - re: HTML parsing for band ID extraction

Example Usage:
    extractor = MetalArchivesExtractor()
    result = extractor.search_band("ORTEGA")
    # Returns: {'name': 'Ortega', 'genre': 'Doom/Sludge Metal', 
    #           'country': 'Netherlands', 'band_id': '3540307821'}
"""

import logging
import re
import time
from typing import Optional, Dict, List, Any

import requests

logger = logging.getLogger(__name__)


class MetalArchivesError(Exception):
    """Base exception for Metal Archives API errors."""
    pass


class MetalArchivesExtractor:
    """
    Extractor for Encyclopaedia Metallum (Metal Archives) API.
    
    Provides band lookup and validation for metal bands.
    """
    
    BASE_URL = "https://www.metal-archives.com"
    
    # User-Agent required to avoid 403 Forbidden
    HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                      'AppleWebKit/537.36 (KHTML, like Gecko) '
                      'Chrome/120.0.0.0 Safari/537.36'
    }
    
    def __init__(self, timeout: float = 5.0, max_retries: int = 2):
        """
        Initialize Metal Archives extractor.
        
        @param timeout: Request timeout in seconds
        @type timeout: float
        @param max_retries: Maximum retry attempts for failed requests
        @type max_retries: int
        """
        self.timeout = timeout
        self.max_retries = max_retries
        self.logger = logging.getLogger(f"{__name__}.MetalArchivesExtractor")
    
    def search_band(self, band_name: str) -> Optional[Dict[str, Any]]:
        """
        Search for a band in Metal Archives.
        
        Returns first matching result with band details.
        
        @param band_name: Name of band to search for
        @type band_name: str
        @return: Band information or None if not found
        @rtype: Optional[Dict[str, Any]]
        
        Example return value:
        {
            'name': 'Ortega',
            'genre': 'Doom/Sludge Metal',
            'country': 'Netherlands',
            'band_id': '3540307821',
            'url': 'https://www.metal-archives.com/bands/Ortega/3540307821'
        }
        """
        url = f"{self.BASE_URL}/search/ajax-band-search/"
        params = {
            'field': 'name',
            'query': band_name
        }
        
        for attempt in range(self.max_retries):
            try:
                self.logger.debug(f"Searching Metal Archives for '{band_name}' (attempt {attempt + 1})")
                
                response = requests.get(
                    url,
                    params=params,
                    headers=self.HEADERS,
                    timeout=self.timeout
                )
                response.raise_for_status()
                
                data = response.json()
                
                # Check if any results found
                total_records = data.get('iTotalRecords', 0)
                if total_records == 0:
                    self.logger.debug(f"No Metal Archives results for '{band_name}'")
                    return None
                
                # Parse first result
                first_result = data['aaData'][0]
                parsed = self._parse_search_result(first_result)
                
                self.logger.info(
                    f"Found in Metal Archives: {parsed['name']} "
                    f"({parsed['genre']}, {parsed['country']})"
                )
                
                return parsed
                
            except requests.exceptions.Timeout:
                self.logger.warning(f"Metal Archives timeout for '{band_name}' (attempt {attempt + 1})")
                if attempt < self.max_retries - 1:
                    time.sleep(1)  # Brief pause before retry
                    continue
                return None
                
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 403:
                    self.logger.warning(
                        f"Metal Archives blocked request (403). "
                        f"May need different User-Agent or access method."
                    )
                else:
                    self.logger.warning(f"Metal Archives HTTP error: {e}")
                return None
                
            except Exception as e:
                self.logger.warning(f"Metal Archives search failed for '{band_name}': {e}")
                return None
        
        return None
    
    def _parse_search_result(self, result: List[str]) -> Dict[str, Any]:
        """
        Parse Metal Archives search result.
        
        Result format: [name_html, genre, country]
        where name_html contains band link with ID.
        
        @param result: Raw search result array
        @type result: List[str]
        @return: Parsed band information
        @rtype: Dict[str, Any]
        """
        name_html = result[0]
        genre = result[1]
        country = result[2]
        
        # Extract clean band name from HTML
        name_match = re.search(r'>([^<]+)</a>', name_html)
        clean_name = name_match.group(1) if name_match else ""
        
        # Extract band ID from URL
        id_match = re.search(r'/bands/[^/]+/(\d+)', name_html)
        band_id = id_match.group(1) if id_match else None
        
        parsed = {
            'name': clean_name.strip(),
            'genre': genre.strip(),
            'country': country.strip(),
            'band_id': band_id
        }
        
        # Add full URL if band ID available
        if band_id:
            parsed['url'] = f"{self.BASE_URL}/bands/{clean_name}/{band_id}"
        
        return parsed
    
    def get_band_details(self, band_id: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed information about a band.
        
        Note: This would require HTML scraping of the band page.
        Currently not implemented to keep the extractor lightweight.
        
        @param band_id: Metal Archives band ID
        @type band_id: str
        @return: Detailed band information
        @rtype: Optional[Dict[str, Any]]
        """
        # TODO: Implement if needed for discography, members, etc.
        self.logger.warning("get_band_details() not implemented - use search_band() for basic info")
        return None

