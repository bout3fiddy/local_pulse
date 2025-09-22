"""
Fallback Scraper - Alternative to Firecrawl for Unsupported URLs

Purpose:
    Provides scraping functionality for URLs that Firecrawl cannot handle.
    Designed as a fallback when Firecrawl fails or reports URLs as unsupported.
    Handles social media platforms and other sites with custom extraction logic.

Critical Components:
    - FallbackScraper: Main scraper class with platform-specific handling
    - Platform-specific extraction methods for Instagram, Reddit, Facebook
    - Generic HTML extraction for other sites
    - Content filtering and cleaning utilities
    - Error handling with graceful degradation

Navigation Guide:
    1. FallbackScraper.scrape_url() for single page extraction
    2. _extract_instagram_content() for Instagram-specific handling
    3. _extract_reddit_content() for Reddit-specific handling
    4. _extract_facebook_content() for Facebook-specific handling
    5. _extract_generic_html() for other sites
    6. _clean_content() for content processing

Design Decisions:
    - Platform-specific extraction for better content quality
    - Generic HTML fallback for unknown sites
    - No external API dependencies (uses requests/beautifulsoup4)
    - Consistent interface with Firecrawl scraper
    - Graceful degradation when extraction fails
    - Minimal content filtering to preserve event information

Dependencies:
    - requests: For HTTP requests
    - beautifulsoup4: For HTML parsing
    - lxml: For robust HTML parsing
    - Cost calculator: For tracking API usage (optional)

Example Usage:
    scraper = FallbackScraper()
    result = scraper.scrape_url("https://www.instagram.com/example/")

Performance Notes:
    - Single HTTP request per URL
    - ~0.5-2 seconds per page
    - Memory efficient HTML parsing
    - No LLM calls for content filtering
"""

import logging
import re
import requests
from typing import Dict, Any, Optional, List
from datetime import datetime
from urllib.parse import urlparse, urljoin

try:
    from bs4 import BeautifulSoup
    import lxml
    BEAUTIFULSOUP_AVAILABLE = True
except ImportError:
    BEAUTIFULSOUP_AVAILABLE = False

from de_onderbuik.utils.cost_calculator import CostTracker, APIProvider

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# EXCEPTIONS
# ============================================================================

class FallbackScraperError(Exception):
    """Base exception for fallback scraper operations."""
    pass

class FallbackScraperConfigError(FallbackScraperError):
    """Raised when fallback scraper configuration is invalid."""
    pass

# ============================================================================
# FALLBACK SCRAPER
# ============================================================================

class FallbackScraper:
    """
    Fallback web scraper for URLs unsupported by Firecrawl.

    Provides platform-specific and generic HTML extraction for sites that
    Firecrawl cannot handle, including social media platforms.
    """

    def __init__(self, cost_calculator: Optional[CostTracker] = None):
        """
        Initialize fallback scraper.

        @param cost_calculator: Cost tracking instance (uses global if None)
        @type cost_calculator: Optional[CostTracker]
        """
        if not BEAUTIFULSOUP_AVAILABLE:
            raise FallbackScraperConfigError(
                "beautifulsoup4 and lxml packages not installed. Run: poetry add requests beautifulsoup4 lxml"
            )

        # Cost tracking
        if cost_calculator is not None:
            self.cost_calculator = cost_calculator
        else:
            # Use global cost tracker if no specific instance provided
            from de_onderbuik.utils.cost_calculator import get_global_cost_tracker
            self.cost_calculator = get_global_cost_tracker()

        # Configure requests session
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })

        # Basic content filtering patterns
        self.noise_patterns = [
            r'cookie.*policy',
            r'privacy.*policy',
            r'terms.*service',
            r'subscribe.*newsletter',
            r'follow.*social',
            r'advertisement',
            r'sponsored.*content',
            r'©.*copyright',
            r'all.*rights.*reserved',
            r'log.*in',
            r'sign.*up',
            r'create.*account'
        ]

        # Platform-specific selectors
        self.platform_selectors = {
            'instagram': {
                'content': 'meta[property="og:description"], meta[name="description"], .Caption, .post-content',
                'title': 'meta[property="og:title"], meta[name="twitter:title"], title'
            },
            'reddit': {
                'content': '.post-content, .md, .link-post-content, [data-testid="post-content"]',
                'title': 'h1, [data-testid="post-title"], .post-title'
            },
            'facebook': {
                'content': '[data-ad-preview="message"], .post-content, .userContent',
                'title': 'h1, h2, h3, .post-title'
            }
        }

        logger.info("Fallback scraper initialized successfully")

    def scrape_url(
        self,
        url: str,
        query: Optional[str] = None,
        min_content_length: int = 50,
        timeout: int = 10
    ) -> Dict[str, Any]:
        """
        Scrape a single URL using fallback methods.

        @param url: URL to scrape
        @type url: str
        @param query: Optional search query for relevance context
        @type query: Optional[str]
        @param min_content_length: Minimum content length to consider valid
        @type min_content_length: int
        @param timeout: Request timeout in seconds
        @type timeout: int
        @return: Scraped content with metadata
        @rtype: Dict[str, Any]
        """
        logger.info(f"Scraping URL with fallback scraper: {url}")
        start_time = datetime.now()

        try:
            # Determine platform and extraction method
            platform = self._classify_url(url)
            logger.debug(f"Classified URL {url} as platform: {platform}")

            # Make HTTP request
            response = self.session.get(url, timeout=timeout, allow_redirects=True)
            response.raise_for_status()

            # Track cost (fallback scraper has minimal cost)
            duration = (datetime.now() - start_time).total_seconds() * 1000

            cost = self.cost_calculator.calculate_firecrawl_cost(
                operation_type="scrape",
                pages=1,
                has_pdf=False,
                pdf_pages=0,
                stealth_mode=False
            ) * 0.1  # 10% of normal cost for fallback

            self.cost_calculator.track_api_call(
                provider=APIProvider.FIRECRAWL,  # Use Firecrawl provider for consistency
                cost=cost,
                success=True,
                duration_ms=duration
            )

            # Parse HTML
            soup = BeautifulSoup(response.content, 'lxml')

            # Extract content based on platform
            title = self._extract_title(soup, platform)
            content = self._extract_content(soup, platform, url)

            if not content:
                logger.debug(f"No content extracted from URL: {url}")
                return self._empty_result(url, "No content extracted", query)

            # Clean content
            cleaned_content = self._clean_content(content)

            # Quality check
            if len(cleaned_content.strip()) < min_content_length:
                logger.debug(f"Content too short after cleaning: {url}")
                return self._empty_result(url, "Content too short after cleaning", query)

            # Build result
            scrape_result = {
                'url': url,
                'title': title,
                'content': cleaned_content,
                'raw_content': content,
                'word_count': len(cleaned_content.split()),
                'char_count': len(cleaned_content),
                'extraction_time': duration,
                'success': True,
                'metadata': {
                    'platform': platform,
                    'extraction_method': 'fallback_scraper',
                    'http_status': response.status_code,
                    'final_url': response.url
                },
                'query_context': query
            }

            logger.info(f"Successfully scraped {len(cleaned_content)} characters from: {url}")
            return scrape_result

        except requests.exceptions.RequestException as e:
            # Track failed API call
            duration = (datetime.now() - start_time).total_seconds() * 1000

            cost = self.cost_calculator.calculate_firecrawl_cost(
                operation_type="scrape",
                pages=1,
                has_pdf=False,
                pdf_pages=0,
                stealth_mode=False
            ) * 0.05  # 5% cost for failed requests

            self.cost_calculator.track_api_call(
                provider=APIProvider.FIRECRAWL,
                cost=cost,
                success=False,
                duration_ms=duration
            )

            error_msg = f"HTTP error scraping URL {url}: {e}"
            logger.error(error_msg)
            return self._empty_result(url, f"HTTP error: {str(e)}", query)

        except Exception as e:
            # Track failed API call
            duration = (datetime.now() - start_time).total_seconds() * 1000

            cost = self.cost_calculator.calculate_firecrawl_cost(
                operation_type="scrape",
                pages=1,
                has_pdf=False,
                pdf_pages=0,
                stealth_mode=False
            ) * 0.05  # 5% cost for failed requests

            self.cost_calculator.track_api_call(
                provider=APIProvider.FIRECRAWL,
                cost=cost,
                success=False,
                duration_ms=duration
            )

            error_msg = f"Unexpected error scraping URL {url}: {e}"
            logger.error(error_msg)
            return self._empty_result(url, f"Unexpected error: {str(e)}", query)

    def scrape_multiple_urls(
        self,
        urls: List[str],
        query: Optional[str] = None,
        max_urls: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Scrape multiple URLs efficiently.

        @param urls: List of URLs to scrape
        @type urls: List[str]
        @param query: Optional search query for relevance context
        @type query: Optional[str]
        @param max_urls: Maximum number of URLs to scrape
        @type max_urls: int
        @return: List of scraping results
        @rtype: List[Dict[str, Any]]
        """
        if not urls:
            return []

        # Limit URLs to process
        urls_to_process = urls[:max_urls]
        logger.info(f"Scraping {len(urls_to_process)} URLs with fallback scraper")

        results = []
        failed_urls = []

        for url in urls_to_process:
            try:
                result = self.scrape_url(url, query=query)
                if result['success']:
                    results.append(result)
                else:
                    failed_urls.append(url)
                    error_reason = result.get('error_reason', 'Unknown error')
                    logger.debug(f"Failed to scrape {url}: {error_reason}")
            except Exception as e:
                failed_urls.append(url)
                logger.exception(f"Unexpected error scraping {url}: {e}")
                continue

        # Log summary of failures
        if failed_urls:
            logger.warning(f"Failed to scrape {len(failed_urls)}/{len(urls_to_process)} URLs: {', '.join(failed_urls)}")

        logger.info(f"Successfully scraped {len(results)}/{len(urls_to_process)} URLs with fallback scraper")
        return results

    def _classify_url(self, url: str) -> str:
        """
        Classify URL by platform for specialized extraction.

        @param url: URL to classify
        @type url: str
        @return: Platform name
        @rtype: str
        """
        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        if 'instagram.com' in domain:
            return 'instagram'
        elif 'reddit.com' in domain:
            return 'reddit'
        elif 'facebook.com' in domain:
            return 'facebook'
        elif any(site in domain for site in ['wikipedia.org', 'wikipedia.com']):
            return 'wikipedia'
        elif 'setlist.fm' in domain:
            return 'setlist'
        elif 'songkick.com' in domain:
            return 'songkick'
        elif 'gigantic.com' in domain:
            return 'gigantic'
        elif 'hollywoodbowl.com' in domain:
            return 'hollywoodbowl'
        elif 'variety.com' in domain:
            return 'variety'
        else:
            return 'generic'

    def _extract_title(self, soup: BeautifulSoup, platform: str) -> str:
        """
        Extract page title based on platform.

        @param soup: BeautifulSoup object
        @type soup: BeautifulSoup
        @param platform: Platform name
        @type platform: str
        @return: Extracted title
        @rtype: str
        """
        selectors = self.platform_selectors.get(platform, {
            'title': 'meta[property="og:title"], meta[name="twitter:title"], title'
        })

        # Try platform-specific selectors first
        for selector in selectors['title'].split(', '):
            title_elem = soup.select_one(selector.strip())
            if title_elem:
                title_text = title_elem.get('content') if title_elem.get('content') else title_elem.get_text()
                if title_text and title_text.strip():
                    return title_text.strip()

        # Fallback to generic title extraction
        title_elem = soup.find('title')
        if title_elem:
            return title_elem.get_text().strip()

        return ""

    def _extract_content(self, soup: BeautifulSoup, platform: str, url: str) -> str:
        """
        Extract content based on platform-specific logic.

        @param soup: BeautifulSoup object
        @type soup: BeautifulSoup
        @param platform: Platform name
        @type platform: str
        @param url: Original URL
        @type url: str
        @return: Extracted content
        @rtype: str
        """
        if platform == 'instagram':
            return self._extract_instagram_content(soup, url)
        elif platform == 'reddit':
            return self._extract_reddit_content(soup, url)
        elif platform == 'facebook':
            return self._extract_facebook_content(soup, url)
        else:
            return self._extract_generic_html(soup, url)

    def _extract_instagram_content(self, soup: BeautifulSoup, url: str) -> str:
        """
        Extract content from Instagram pages.

        @param soup: BeautifulSoup object
        @type soup: BeautifulSoup
        @param url: Original URL
        @type url: str
        @return: Extracted content
        @rtype: str
        """
        content_parts = []

        # Try to extract post caption/description
        selectors = [
            'meta[property="og:description"]',
            'meta[name="description"]',
            '.Caption',
            '.post-content',
            '[data-testid="post-content"]',
            '.post-description'
        ]

        for selector in selectors:
            elem = soup.select_one(selector)
            if elem:
                content = elem.get('content') if elem.get('content') else elem.get_text()
                if content and content.strip():
                    content_parts.append(content.strip())

        # Try to extract username and post info
        username_elem = soup.select_one('meta[property="og:title"]') or soup.select_one('h2')
        if username_elem:
            username = username_elem.get('content') if username_elem.get('content') else username_elem.get_text()
            if username and username.strip():
                content_parts.append(f"Instagram user/post: {username.strip()}")

        # Extract hashtags if present
        hashtags = soup.find_all('a', href=re.compile(r'/explore/tags/'))
        if hashtags:
            hashtag_list = [tag.get_text().strip() for tag in hashtags[:5]]  # Limit to 5 hashtags
            if hashtag_list:
                content_parts.append(f"Hashtags: {' '.join(hashtag_list)}")

        return '\n\n'.join(content_parts) if content_parts else ""

    def _extract_reddit_content(self, soup: BeautifulSoup, url: str) -> str:
        """
        Extract content from Reddit pages.

        @param soup: BeautifulSoup object
        @type soup: BeautifulSoup
        @param url: Original URL
        @type url: str
        @return: Extracted content
        @rtype: str
        """
        content_parts = []

        # Extract post title
        title_elem = soup.select_one('h1') or soup.select_one('[data-testid="post-title"]')
        if title_elem:
            title = title_elem.get_text().strip()
            if title:
                content_parts.append(f"Post Title: {title}")

        # Extract post content
        content_selectors = [
            '.post-content',
            '.md',
            '.link-post-content',
            '[data-testid="post-content"]',
            '.post-body',
            '.usertext-body'
        ]

        for selector in content_selectors:
            elem = soup.select_one(selector)
            if elem:
                content = elem.get_text()
                if content and content.strip():
                    content_parts.append(content.strip())
                    break

        # Extract subreddit info
        subreddit_elem = soup.select_one('a[href*="/r/"]')
        if subreddit_elem:
            subreddit = subreddit_elem.get_text().strip()
            if subreddit:
                content_parts.append(f"Subreddit: {subreddit}")

        # Extract author info
        author_elem = soup.select_one('a[href*="/u/"]') or soup.select_one('.author')
        if author_elem:
            author = author_elem.get_text().strip()
            if author:
                content_parts.append(f"Author: {author}")

        return '\n\n'.join(content_parts) if content_parts else ""

    def _extract_facebook_content(self, soup: BeautifulSoup, url: str) -> str:
        """
        Extract content from Facebook pages.

        @param soup: BeautifulSoup object
        @type soup: BeautifulSoup
        @param url: Original URL
        @type url: str
        @return: Extracted content
        @rtype: str
        """
        content_parts = []

        # Try to extract post content
        content_selectors = [
            '[data-ad-preview="message"]',
            '.post-content',
            '.userContent',
            '.post-message',
            '[data-testid="post_message"]',
            '.post-body'
        ]

        for selector in content_selectors:
            elem = soup.select_one(selector)
            if elem:
                content = elem.get_text()
                if content and content.strip():
                    content_parts.append(content.strip())
                    break

        # Try to extract page/post title
        title_elem = soup.select_one('h1') or soup.select_one('h2') or soup.select_one('h3')
        if title_elem:
            title = title_elem.get_text().strip()
            if title:
                content_parts.append(f"Title: {title}")

        # Extract page name if available
        page_name_elem = soup.select_one('meta[property="og:title"]')
        if page_name_elem:
            page_name = page_name_elem.get('content')
            if page_name and page_name.strip():
                content_parts.append(f"Facebook page: {page_name.strip()}")

        return '\n\n'.join(content_parts) if content_parts else ""

    def _extract_generic_html(self, soup: BeautifulSoup, url: str) -> str:
        """
        Extract content from generic HTML pages.

        @param soup: BeautifulSoup object
        @type soup: BeautifulSoup
        @param url: Original URL
        @type url: str
        @return: Extracted content
        @rtype: str
        """
        content_parts = []

        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.extract()

        # Try to find main content areas
        content_selectors = [
            'main',
            'article',
            '[role="main"]',
            '.content',
            '.post-content',
            '.entry-content',
            '.post-body',
            '.article-body',
            '.main-content',
            '#content',
            '#main'
        ]

        for selector in content_selectors:
            elem = soup.select_one(selector)
            if elem:
                content = elem.get_text()
                if content and content.strip():
                    # Clean up whitespace
                    content = re.sub(r'\n{3,}', '\n\n', content)
                    content = content.strip()
                    if len(content) > 100:  # Must be substantial content
                        content_parts.append(content)
                        break

        # If no main content found, try to extract from body
        if not content_parts:
            body = soup.find('body')
            if body:
                content = body.get_text()
                if content and content.strip():
                    # Clean up whitespace
                    content = re.sub(r'\n{3,}', '\n\n', content)
                    content = content.strip()
                    if len(content) > 200:  # Must be substantial content
                        content_parts.append(content)

        # Try to extract structured data (JSON-LD)
        json_scripts = soup.find_all('script', type='application/ld+json')
        for script in json_scripts:
            try:
                import json
                data = json.loads(script.string)
                if isinstance(data, dict):
                    # Extract event-related information
                    if data.get('@type') == 'Event':
                        event_info = []
                        if data.get('name'):
                            event_info.append(f"Event: {data['name']}")
                        if data.get('description'):
                            event_info.append(f"Description: {data['description']}")
                        if event_info:
                            content_parts.append('\n'.join(event_info))
                    elif data.get('@type') == 'MusicEvent':
                        event_info = []
                        if data.get('name'):
                            event_info.append(f"Music Event: {data['name']}")
                        if data.get('description'):
                            event_info.append(f"Description: {data['description']}")
                        if event_info:
                            content_parts.append('\n'.join(event_info))
            except (json.JSONDecodeError, KeyError):
                continue

        return '\n\n'.join(content_parts) if content_parts else ""

    def _clean_content(self, content: str) -> str:
        """
        Clean extracted content by removing common noise patterns.

        @param content: Raw content to clean
        @type content: str
        @return: Cleaned content
        @rtype: str
        """
        if not content:
            return ""

        # Remove noise patterns
        cleaned = content
        for pattern in self.noise_patterns:
            cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE | re.MULTILINE)

        # Clean up markdown formatting issues
        cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)  # Reduce excessive newlines
        cleaned = re.sub(r'^\s*[-*+]\s*$', '', cleaned, flags=re.MULTILINE)  # Empty list items
        cleaned = re.sub(r'^\s*#{1,6}\s*$', '', cleaned, flags=re.MULTILINE)  # Empty headers

        # Remove very short lines that are likely navigation or noise
        lines = cleaned.split('\n')
        filtered_lines = []
        for line in lines:
            line = line.strip()
            if len(line) > 10 or not line:  # Keep longer lines or empty lines
                filtered_lines.append(line)

        cleaned = '\n'.join(filtered_lines)

        # Final cleanup
        cleaned = cleaned.strip()

        return cleaned

    def _empty_result(self, url: str, reason: str, query: Optional[str] = None) -> Dict[str, Any]:
        """
        Create an empty result structure.

        @param url: URL that was attempted
        @type url: str
        @param reason: Reason for empty result
        @type reason: str
        @param query: Optional search query
        @type query: Optional[str]
        @return: Empty result structure
        @rtype: Dict[str, Any]
        """
        return {
            'url': url,
            'title': '',
            'content': '',
            'raw_content': '',
            'word_count': 0,
            'char_count': 0,
            'extraction_time': 0,
            'success': False,
            'error_reason': reason,
            'metadata': {
                'extraction_method': 'fallback_scraper',
                'platform': 'unknown'
            },
            'query_context': query
        }
