"""
Simple Website Scraper - Free Social Media Link Extraction

Purpose:
    Lightweight, cost-free website scraper using requests + BeautifulSoup
    to extract social media links directly from artist websites.
    Replaces expensive Firecrawl with simple HTTP requests.

Critical Components:
    - SimpleWebsiteScraper: Main scraping class with social media extraction
    - Social media link pattern matching (Instagram, Facebook, TikTok, etc.)
    - Robust error handling and timeout management
    - No external paid APIs - completely free

Navigation Guide:
    1. SimpleWebsiteScraper.scrape_social_media() for social link extraction
    2. _extract_social_links() for HTML parsing
    3. _normalize_social_url() for URL cleaning
    4. Error handling with graceful degradation

Design Decisions:
    - Free approach using requests + BeautifulSoup
    - Focus only on social media link extraction (not full content)
    - Fast timeouts to avoid hanging on slow sites
    - Robust error handling for network issues
    - Clean separation from expensive scraping solutions

Dependencies:
    - requests: HTTP requests
    - beautifulsoup4: HTML parsing
    - re: URL pattern matching

Example Usage:
    scraper = SimpleWebsiteScraper()
    social_links = scraper.scrape_social_media("https://artist-website.com")

Performance Notes:
    - ~1-3 seconds per website
    - Memory efficient HTML parsing
    - No API costs - completely free
    - Handles common website structures
"""

import logging
import re
import time
from typing import Dict, Optional, Any
from urllib.parse import urljoin, urlparse

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError as e:
    raise ImportError(f"Required packages not installed: {e}. Run: poetry add requests beautifulsoup4")

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# SOCIAL MEDIA URL PATTERNS
# ============================================================================

SOCIAL_MEDIA_PATTERNS = {
    'instagram': [
        r'https?://(?:www\.)?instagram\.com/([^/?#\s]+)',
        r'instagram\.com/([^/?#\s]+)',
    ],
    'facebook': [
        r'https?://(?:www\.)?facebook\.com/([^/?#\s]+)',
        r'facebook\.com/([^/?#\s]+)',
    ],
    'tiktok': [
        r'https?://(?:www\.)?tiktok\.com/@([^/?#\s]+)',
        r'tiktok\.com/@([^/?#\s]+)',
    ],
    'twitter': [
        r'https?://(?:www\.)?twitter\.com/([^/?#\s]+)',
        r'twitter\.com/([^/?#\s]+)',
        r'https?://(?:www\.)?x\.com/([^/?#\s]+)',
        r'x\.com/([^/?#\s]+)',
    ],
    'youtube': [
        r'https?://(?:www\.)?youtube\.com/(?:c/|channel/|@)([^/?#\s]+)',
        r'youtube\.com/(?:c/|channel/|@)([^/?#\s]+)',
    ],
    'linkedin': [
        r'https?://(?:www\.)?linkedin\.com/in/([^/?#\s]+)',
        r'linkedin\.com/in/([^/?#\s]+)',
    ]
}

# ============================================================================
# SIMPLE WEBSITE SCRAPER
# ============================================================================

class SimpleWebsiteScraper:
    """
    Free website scraper for extracting social media links from artist websites.
    
    Uses requests + BeautifulSoup to parse HTML and extract social media URLs
    without any external paid APIs.
    """
    
    def __init__(self, timeout: int = 10, max_content_size: int = 1024 * 1024):
        """
        Initialize the simple website scraper.
        
        @param timeout: Request timeout in seconds
        @type timeout: int
        @param max_content_size: Maximum content size to download (1MB default)
        @type max_content_size: int
        """
        self.timeout = timeout
        self.max_content_size = max_content_size
        
        # Setup requests session with reasonable defaults
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        })
    
    def scrape_social_media(self, url: str) -> Dict[str, str]:
        """
        Scrape social media links from a website.
        
        @param url: Website URL to scrape
        @type url: str
        @return: Dictionary of social media platform -> URL
        @rtype: Dict[str, str]
        """
        if not url or not url.strip():
            logger.warning("Empty URL provided for scraping")
            return {}
        
        url = url.strip()
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        
        logger.info(f"Scraping social media links from: {url}")
        start_time = time.time()
        
        try:
            # Make HTTP request with timeout
            response = self.session.get(
                url,
                timeout=self.timeout,
                stream=True,
                allow_redirects=True
            )
            
            # Check response status
            response.raise_for_status()
            
            # Check content size
            content_length = response.headers.get('content-length')
            if content_length and int(content_length) > self.max_content_size:
                logger.warning(f"Content too large ({content_length} bytes), skipping: {url}")
                return {}
            
            # Read content with size limit
            content = b''
            for chunk in response.iter_content(chunk_size=8192):
                content += chunk
                if len(content) > self.max_content_size:
                    logger.warning(f"Content size exceeded limit, truncating: {url}")
                    break
            
            # Parse HTML
            soup = BeautifulSoup(content, 'html.parser')
            
            # Extract social media links
            social_links = self._extract_social_links(soup, url)
            
            duration = time.time() - start_time
            logger.info(f"Successfully scraped {len(social_links)} social links from {url} in {duration:.2f}s")
            
            return social_links
            
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout scraping {url} after {self.timeout}s")
            return {}
        except requests.exceptions.ConnectionError:
            logger.warning(f"Connection error scraping {url}")
            return {}
        except requests.exceptions.HTTPError as e:
            logger.warning(f"HTTP error {e.response.status_code} scraping {url}")
            return {}
        except Exception as e:
            logger.error(f"Unexpected error scraping {url}: {e}")
            return {}
    
    def _extract_social_links(self, soup: BeautifulSoup, base_url: str) -> Dict[str, str]:
        """
        Extract social media links from parsed HTML.
        
        @param soup: BeautifulSoup parsed HTML
        @type soup: BeautifulSoup
        @param base_url: Base URL for resolving relative links
        @type base_url: str
        @return: Dictionary of platform -> URL
        @rtype: Dict[str, str]
        """
        social_links = {}
        
        # Find all links in the HTML
        links = soup.find_all('a', href=True)
        
        for link in links:
            href = link.get('href', '').strip()
            if not href:
                continue
            
            # Convert relative URLs to absolute
            if href.startswith('/'):
                href = urljoin(base_url, href)
            elif not href.startswith(('http://', 'https://')):
                continue
            
            # Check against social media patterns
            for platform, patterns in SOCIAL_MEDIA_PATTERNS.items():
                if platform in social_links:
                    continue  # Already found this platform
                
                for pattern in patterns:
                    match = re.search(pattern, href, re.IGNORECASE)
                    if match:
                        normalized_url = self._normalize_social_url(href, platform)
                        if normalized_url:
                            social_links[platform] = normalized_url
                            logger.debug(f"Found {platform}: {normalized_url}")
                        break
        
        return social_links
    
    def _normalize_social_url(self, url: str, platform: str) -> Optional[str]:
        """
        Normalize and validate social media URLs.
        
        @param url: Raw URL to normalize
        @type url: str
        @param platform: Social media platform name
        @type platform: str
        @return: Normalized URL or None if invalid
        @rtype: Optional[str]
        """
        try:
            # Parse URL
            parsed = urlparse(url.lower())
            
            # Basic validation
            if not parsed.netloc:
                return None
            
            # Platform-specific normalization
            if platform == 'instagram':
                if 'instagram.com' not in parsed.netloc:
                    return None
                # Remove query parameters and fragments
                path = parsed.path.rstrip('/')
                if path.startswith('/'):
                    return f"https://www.instagram.com{path}/"
            
            elif platform == 'facebook':
                if 'facebook.com' not in parsed.netloc:
                    return None
                # Skip Facebook groups, posts, photos
                if any(skip in parsed.path for skip in ['/groups/', '/posts/', '/photo.php', '/events/']):
                    return None
                path = parsed.path.rstrip('/')
                return f"https://www.facebook.com{path}"
            
            elif platform == 'tiktok':
                if 'tiktok.com' not in parsed.netloc:
                    return None
                path = parsed.path.rstrip('/')
                if path.startswith('/@'):
                    return f"https://www.tiktok.com{path}"
            
            elif platform == 'twitter':
                if parsed.netloc not in ['twitter.com', 'www.twitter.com', 'x.com', 'www.x.com']:
                    return None
                path = parsed.path.rstrip('/')
                if path.startswith('/'):
                    return f"https://twitter.com{path}"
            
            elif platform == 'youtube':
                if 'youtube.com' not in parsed.netloc:
                    return None
                path = parsed.path.rstrip('/')
                if any(prefix in path for prefix in ['/c/', '/channel/', '/@']):
                    return f"https://www.youtube.com{path}"
            
            elif platform == 'linkedin':
                if 'linkedin.com' not in parsed.netloc:
                    return None
                path = parsed.path.rstrip('/')
                if '/in/' in path:
                    return f"https://www.linkedin.com{path}"
            
            # Default: return cleaned URL
            return f"https://{parsed.netloc}{parsed.path.rstrip('/')}"
            
        except Exception as e:
            logger.debug(f"Error normalizing {platform} URL {url}: {e}")
            return None

# ============================================================================
# TESTING FUNCTIONS
# ============================================================================

def test_scraper():
    """Test the scraper with PATZ VAN DER SLOOT's website."""
    scraper = SimpleWebsiteScraper()
    
    # Test with PATZ VAN DER SLOOT's website
    test_url = "https://www.patzvanderslootphotography.com/"
    
    print(f"Testing scraper with: {test_url}")
    social_links = scraper.scrape_social_media(test_url)
    
    print(f"Found {len(social_links)} social media links:")
    for platform, url in social_links.items():
        print(f"  {platform}: {url}")
    
    return social_links

if __name__ == "__main__":
    # Configure logging for testing
    logging.basicConfig(level=logging.INFO)
    
    # Run test
    test_scraper()
