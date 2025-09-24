"""
Firecrawl Scraper - Single Page Content Extraction

Purpose:
    Provides clean, focused web scraping functionality using Firecrawl API.
    Designed for single page extraction without crawling entire websites.
    Replaces the complex tavily_crawl module with a simpler, more efficient solution.

Critical Components:
    - FirecrawlScraper: Main scraping class with content extraction
    - Content filtering and cleaning utilities
    - Error handling and retry logic
    - Cost tracking integration

Navigation Guide:
    1. FirecrawlScraper.scrape_url() for single page extraction
    2. _clean_content() for content processing
    3. _assess_content_quality() for quality checks
    4. Error handling with graceful degradation

Design Decisions:
    - Single page focus (no website crawling)
    - Markdown format for structured content
    - Simple content filtering without complex LLM checks
    - Cost-effective approach with minimal API calls
    - Clean separation from tavily functionality

Dependencies:
    - firecrawl-py: Official Firecrawl Python SDK
    - OpenRouter: For optional content quality assessment
    - Cost calculator: For tracking API usage

Example Usage:
    scraper = FirecrawlScraper(api_key="your_key")
    result = scraper.scrape_url("https://example.com")
    
Performance Notes:
    - Single API call per URL
    - ~1-3 seconds per page
    - Memory efficient markdown processing
    - No redundant LLM calls for content filtering
"""

import logging
import os
import re
from typing import Dict, Any, Optional, List
from datetime import datetime

try:
    from firecrawl import FirecrawlApp
except ImportError:
    FirecrawlApp = None

from de_onderbuik.utils.cost_calculator import CostTracker, APIProvider
from de_onderbuik.core.openrouter import OpenRouterClient

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# EXCEPTIONS
# ============================================================================

class FirecrawlError(Exception):
    """Base exception for Firecrawl operations."""
    pass

class FirecrawlAPIError(FirecrawlError):
    """Raised when Firecrawl API calls fail."""
    pass

class FirecrawlConfigError(FirecrawlError):
    """Raised when Firecrawl configuration is invalid."""
    pass

# ============================================================================
# FIRECRAWL SCRAPER
# ============================================================================

class FirecrawlScraper:
    """
    Single page web scraper using Firecrawl API.
    
    Provides clean, efficient web scraping without the complexity of
    multi-page crawling or redundant content filtering.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        cost_calculator: Optional[CostTracker] = None
    ):
        """
        Initialize Firecrawl scraper.

        @param api_key: Firecrawl API key (will read from env if None)
        @type api_key: Optional[str]
        @param cost_calculator: Cost tracking instance (uses global if None)
        @type cost_calculator: Optional[CostTracker]
        """
        if FirecrawlApp is None:
            raise FirecrawlConfigError("firecrawl-py package not installed. Run: poetry add firecrawl-py")
        
        # Get API key
        self.api_key = api_key or os.getenv('FIRECRAWL_API_KEY')
        if not self.api_key:
            raise FirecrawlConfigError("FIRECRAWL_API_KEY not found in environment variables")
        
        # Initialize Firecrawl client
        try:
            self.client = FirecrawlApp(api_key=self.api_key)
            logger.info("Firecrawl client initialized successfully")
        except Exception as e:
            error_msg = f"Failed to initialize Firecrawl client: {e}"
            logger.error(error_msg)
            raise FirecrawlConfigError(error_msg) from e
        
        # Cost tracking
        if cost_calculator is not None:
            self.cost_calculator = cost_calculator
        else:
            # Use global cost tracker if no specific instance provided
            from de_onderbuik.utils.cost_calculator import get_global_cost_tracker
            self.cost_calculator = get_global_cost_tracker()
        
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
            r'all.*rights.*reserved'
        ]
    
    def is_available(self) -> bool:
        """Check if Firecrawl scraper is available."""
        return self.client is not None and self.api_key is not None

    def is_url_supported(self, url: str) -> bool:
        """
        Check if a URL is supported by Firecrawl before attempting to scrape.

        Attempts a minimal scrape to test URL compatibility. This is the only reliable
        way to detect unsupported websites like Facebook, LinkedIn, etc.

        @param url: URL to check for support
        @return: True if URL is supported, False otherwise
        """
        if not self.is_available():
            return False

        try:
            # Attempt a minimal scrape to test if URL is supported
            # Use minimal parameters to make it fast
            result = self.client.scrape(
                url=url,
                formats=['markdown'],
                only_main_content=False,  # Minimal processing
                include_tags=[],
                exclude_tags=['script', 'style', 'nav', 'footer', 'aside'],
                wait_for=500,  # Short wait time
                timeout=5000   # Short timeout
            )

            # If we get here without exception, URL is supported
            return True

        except Exception as e:
            error_msg = str(e).lower()
            # Check for "Website Not Supported" error specifically
            if "website not supported" in error_msg or "no longer supported" in error_msg:
                logger.debug(f"URL {url} not supported by Firecrawl: {e}")
                return False
            else:
                # Some other error - URL might still be supported, but API call failed
                logger.debug(f"URL {url} error (but might be supported): {e}")
                return True  # Assume supported unless we get the specific "not supported" error
    
    def scrape_url(
        self,
        url: str,
        query: Optional[str] = None,
        min_content_length: int = 100
    ) -> Dict[str, Any]:
        """
        Scrape a single URL and return cleaned content.
        
        @param url: URL to scrape
        @type url: str
        @param query: Optional search query for relevance context
        @type query: Optional[str]
        @param min_content_length: Minimum content length to consider valid
        @type min_content_length: int
        @return: Scraped content with metadata
        @rtype: Dict[str, Any]
        """
        if not self.is_available():
            raise FirecrawlError("Firecrawl scraper not available")
        
        logger.info(f"Scraping URL: {url}")
        start_time = datetime.now()
        
        try:
            # Scrape the page using Firecrawl v2 API
            result = self.client.scrape(
                url=url,
                formats=['markdown'],
                only_main_content=True,  # Focus on main content only
                include_tags=['title', 'meta'],
                exclude_tags=['script', 'style', 'nav', 'footer', 'aside'],
                wait_for=2000,  # Wait 2 seconds for dynamic content
                timeout=30000  # 30 second timeout
            )
            
            # Track API cost using proper calculation
            duration = (datetime.now() - start_time).total_seconds() * 1000

            # Check if PDF parsing was used
            has_pdf = 'parsers' in locals() and 'pdf' in locals().get('parsers', [])
            pdf_pages = 0  # Would need to be determined from result if available
            stealth_mode = locals().get('proxy', '') == 'stealth'

            cost = self.cost_calculator.calculate_firecrawl_cost(
                operation_type="scrape",
                pages=1,
                has_pdf=has_pdf,
                pdf_pages=pdf_pages,
                stealth_mode=stealth_mode
            )

            self.cost_calculator.track_api_call(
                provider=APIProvider.FIRECRAWL,
                cost=cost,
                success=True,
                duration_ms=duration
            )
            
            # Extract content from Document object
            if not result or not result.markdown:
                logger.debug(f"No content extracted from URL: {url}")
                return self._empty_result(url, "No content extracted")

            markdown_content = result.markdown
            title = result.metadata.title if result.metadata else ''
            
            # Clean and filter content
            cleaned_content = self._clean_content(markdown_content)
            
            # Quality check
            if len(cleaned_content.strip()) < min_content_length:
                logger.debug(f"Content too short after cleaning: {url}")
                return self._empty_result(url, "Content too short after cleaning")
            
            # Build result
            scrape_result = {
                'url': url,
                'title': title,
                'content': cleaned_content,
                'raw_content': markdown_content,
                'word_count': len(cleaned_content.split()),
                'char_count': len(cleaned_content),
                'extraction_time': duration,
                'success': True,
                'metadata': result.metadata.__dict__ if result.metadata else {},
                'query_context': query
            }
            
            logger.info(f"Successfully scraped {len(cleaned_content)} characters from: {url}")
            return scrape_result
            
        except Exception as e:
            # Track failed API call (still costs something for API usage)
            duration = (datetime.now() - start_time).total_seconds() * 1000

            # Calculate cost for failed call (partial cost for API processing)
            cost = self.cost_calculator.calculate_firecrawl_cost(
                operation_type="scrape",
                pages=1,
                has_pdf=False,
                pdf_pages=0,
                stealth_mode=False
            ) * 0.1  # 10% cost for failed calls (API still processed request)

            self.cost_calculator.track_api_call(
                provider=APIProvider.FIRECRAWL,
                cost=cost,
                success=False,
                duration_ms=duration
            )
            
            error_msg = f"Failed to scrape URL {url}: {e}"
            logger.error(error_msg)
            raise FirecrawlAPIError(error_msg) from e
    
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
        logger.info(f"Scraping {len(urls_to_process)} URLs")
        
        results = []
        failed_urls = []

        for url in urls_to_process:
            try:
                result = self.scrape_url(url, query=query)
                if result['success']:
                    results.append(result)
                else:
                    failed_urls.append(url)
                    error_reason = getattr(result, 'warning', 'Unknown error') if hasattr(result, 'warning') and result.warning else 'No content extracted'
                    logger.debug(f"Failed to scrape {url}: {error_reason}")
            except Exception as e:
                failed_urls.append(url)
                logger.exception(f"Unexpected error scraping {url}: {e}")
                continue

        # Log summary of failures
        if failed_urls:
            logger.warning(f"Failed to scrape {len(failed_urls)}/{len(urls_to_process)} URLs: {', '.join(failed_urls)}")
        
        logger.info(f"Successfully scraped {len(results)}/{len(urls_to_process)} URLs")
        return results
    
    def _clean_content(self, content: str) -> str:
        """
        Clean markdown content by removing common noise patterns.
        
        @param content: Raw markdown content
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
    
    def _empty_result(self, url: str, reason: str) -> Dict[str, Any]:
        """
        Create an empty result structure.
        
        @param url: URL that was attempted
        @type url: str
        @param reason: Reason for empty result
        @type reason: str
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
            'metadata': {},
            'query_context': None
        }

# ============================================================================
# CONTENT FILTER (Simplified replacement for tavily_crawl ContentFilter)
# ============================================================================

class ContentFilter:
    """
    Intelligent content filter with LLM-based event content extraction.

    Provides both basic content filtering and advanced LLM-based extraction
    to identify and extract only relevant event information from website content.
    """

    def __init__(self, scraper: Optional[FirecrawlScraper] = None, openrouter_client: Optional[OpenRouterClient] = None):
        """
        Initialize content filter.

        @param scraper: Optional Firecrawl scraper instance
        @type scraper: Optional[FirecrawlScraper]
        @param openrouter_client: Optional OpenRouter client for LLM processing
        @type openrouter_client: Optional[OpenRouterClient]
        """
        self.scraper = scraper or FirecrawlScraper()
        self.openrouter_client = openrouter_client
        self.logger = logging.getLogger(f"{__name__}.ContentFilter")
    
    def filter_content(
        self,
        raw_content: str,
        title: str = "",
        url: str = "",
        min_content_length: int = 50,
        query: str = ""
    ) -> Dict[str, Any]:
        """
        Filter content using simple heuristics.
        
        @param raw_content: Raw content to filter
        @type raw_content: str
        @param title: Page title
        @type title: str
        @param url: Page URL
        @type url: str
        @param min_content_length: Minimum content length
        @type min_content_length: int
        @param query: Search query for context
        @type query: str
        @return: Filtered content result
        @rtype: Dict[str, Any]
        """
        if not raw_content:
            return {
                "filtered_content": "",
                "removed_sections": [],
                "kept_sections": [],
                "filter_stats": {
                    "original_length": 0,
                    "filtered_length": 0,
                    "noise_removed": 0,
                    "sections_kept": 0,
                    "sections_removed": 0,
                    "compression_ratio": 0
                }
            }
        
        original_length = len(raw_content)
        
        # Use scraper's content cleaning
        filtered_content = self.scraper._clean_content(raw_content)
        
        # Basic stats
        filter_stats = {
            "original_length": original_length,
            "filtered_length": len(filtered_content),
            "noise_removed": original_length - len(filtered_content),
            "sections_kept": 1 if filtered_content else 0,
            "sections_removed": 0,
            "compression_ratio": len(filtered_content) / original_length if original_length > 0 else 0
        }
        
        return {
            "filtered_content": filtered_content,
            "removed_sections": [],
            "kept_sections": [filtered_content] if filtered_content else [],
            "filter_stats": filter_stats
        }

    def filter_content_with_llm(
        self,
        raw_content: str,
        event_context: str = "",
        poster_text: str = "",
        vision_context: str = ""
    ) -> Dict[str, Any]:
        """
        Filter content using LLM for intelligent event content extraction.

        @param raw_content: Raw content to filter
        @param event_context: Event context from poster analysis
        @param poster_text: Original poster text for context
        @param vision_context: Vision context from poster analysis
        @return: Filtered content with LLM-based extraction
        """
        if not raw_content:
            return {
                "filtered_content": "",
                "removed_sections": [],
                "kept_sections": [],
                "filter_stats": {
                    "original_length": 0,
                    "filtered_length": 0,
                    "noise_removed": 0,
                    "sections_kept": 0,
                    "sections_removed": 0,
                    "compression_ratio": 0,
                    "extraction_method": "none"
                }
            }

        if not self.openrouter_client:
            error_msg = "CRITICAL: OpenRouter client not available for LLM content extraction. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg)

        try:
            self.logger.info(f"Extracting event content with LLM: {len(raw_content)} characters")

            # Build context for LLM
            context_parts = []
            if event_context:
                context_parts.append(f"EVENT CONTEXT FROM POSTER:\n{event_context}")
            if poster_text:
                context_parts.append(f"POSTER TEXT:\n{poster_text}")
            if vision_context:
                context_parts.append(f"VISUAL CONTEXT:\n{vision_context}")

            context_section = "\n\n".join(context_parts) if context_parts else ""

            # Use LLM for intelligent content extraction
            prompt = f"""
Extract ONLY the relevant event information from this website content.
Focus on actual event details and avoid UI/navigation/promotional content.

{context_section}

WEBSITE CONTENT TO ANALYZE:
{raw_content[:8000]}{"..." if len(raw_content) > 8000 else ""}

EXTRACTION TASK:
Extract text that contains actual event information such as:
- Event descriptions and details
- Artist/band lineups and performer information
- Venue information and location details
- Event dates, times, and scheduling
- Ticket information and pricing
- Event-specific content and announcements

EXCLUDE:
- Navigation menus and headers
- Footer content and social media links
- Payment methods and shopping cart elements
- General website promotional content
- UI elements and boilerplate text
- Unrelated articles or blog posts
- Cookie notices and privacy policies
- Advertisements and sponsored content

Provide clean, structured event information:
"""

            response = self.openrouter_client.generate_text(
                prompt,
                max_tokens=2048,
                temperature=0.1
            )

            # Clean up the response
            filtered_content = self._clean_llm_response(response)

            original_length = len(raw_content)
            filtered_length = len(filtered_content)

            return {
                "filtered_content": filtered_content,
                "removed_sections": [],  # LLM extraction doesn't provide section details
                "kept_sections": [filtered_content] if filtered_content else [],
                "filter_stats": {
                    "original_length": original_length,
                    "filtered_length": filtered_length,
                    "noise_removed": original_length - filtered_length,
                    "sections_kept": 1 if filtered_content else 0,
                    "sections_removed": 0,
                    "compression_ratio": filtered_length / original_length if original_length > 0 else 0,
                    "extraction_method": "llm_context_aware"
                }
            }

        except Exception as e:
            error_msg = f"CRITICAL: LLM content extraction failed: {e}. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg) from e

    def _clean_llm_response(self, response: str) -> str:
        """Clean up LLM response for content extraction."""
        if not response:
            return ""

        # Remove common LLM artifacts
        cleaned = response.strip()

        # Remove markdown formatting that might be artifacts
        cleaned = cleaned.replace('**', '').replace('__', '').replace('`', '')

        # Remove excessive whitespace
        lines = cleaned.split('\n')
        cleaned_lines = []
        for line in lines:
            line = line.strip()
            if line and len(line) > 10:  # Keep meaningful lines
                cleaned_lines.append(line)

        cleaned = '\n'.join(cleaned_lines)

        # Final cleanup
        cleaned = cleaned.strip()
        if len(cleaned) > 50000:  # Limit size
            cleaned = cleaned[:50000] + "... [content truncated]"

        return cleaned

    def filter_multiple_contents_with_llm(
        self,
        contents_data: List[Dict[str, str]],
        poster_text: str = "",
        vision_context: str = ""
    ) -> List[Dict[str, Any]]:
        """
        Filter multiple website contents using a single LLM call for batch processing.

        @param contents_data: List of dictionaries with 'content' and 'url' keys
        @param poster_text: Original poster text for context
        @param vision_context: Vision context from poster analysis
        @return: List of filtered content results
        """
        if not contents_data:
            return []

        if not self.openrouter_client:
            error_msg = "CRITICAL: OpenRouter client not available for batch content filtering. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg)

        try:
            self.logger.info(f"Batch filtering {len(contents_data)} website contents with single LLM call")

            # Build context sections
            context_parts = []
            if poster_text:
                context_parts.append(f"POSTER CONTEXT:\n{poster_text}")
            if vision_context:
                context_parts.append(f"VISUAL CONTEXT:\n{vision_context}")

            context_section = "\n\n".join(context_parts) if context_parts else ""

            # Create batch prompt
            contents_list = []
            for i, item in enumerate(contents_data):
                url = item.get('url', f'Content {i+1}')
                content = item.get('content', '')
                # Truncate content for prompt
                truncated_content = content[:4000] + "..." if len(content) > 4000 else content
                contents_list.append(f"CONTENT {i+1} FROM {url}:\n{truncated_content}")

            contents_section = "\n\n".join(contents_list)

            batch_prompt = f"""
Extract ONLY the relevant event information from each of these website contents.
Focus on actual event details and avoid UI/navigation/promotional content.

{context_section}

WEBSITE CONTENTS TO ANALYZE:
{contents_section}

EXTRACTION TASK:
For each content, extract text that contains actual event information such as:
- Event descriptions and details
- Artist/band lineups and performer information
- Venue information and location details
- Event dates, times, and scheduling
- Ticket information and pricing
- Event-specific content and announcements

EXCLUDE:
- Navigation menus and headers
- Footer content and social media links
- Payment methods and shopping cart elements
- General website promotional content
- UI elements and boilerplate text
- Unrelated articles or blog posts
- Cookie notices and privacy policies
- Advertisements and sponsored content

RESPONSE FORMAT:
Return a JSON object with this exact structure:
{{
    "filtered_contents": [
        {{
            "content_id": "Content 1",
            "filtered_content": "Extracted event information...",
            "extraction_method": "llm_batch_context_aware",
            "content_relevance_score": 0.0-1.0,
            "sections_extracted": ["event_details", "lineup", "venue_info"]
        }},
        ...
    ]
}}

Provide clean, structured event information for each content:
"""

            response = self.openrouter_client.generate_text(
                batch_prompt,
                max_tokens=4096,
                temperature=0.1
            )

            # Parse batch response
            results = []
            try:
                import json
                import re

                # Try to extract JSON from response
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group()
                    result_data = json.loads(json_str)

                    if 'filtered_contents' in result_data:
                        for item in result_data['filtered_contents']:
                            content_id = item.get('content_id', '')
                            filtered_content = item.get('filtered_content', '')

                            # Find the original content item
                            original_item = None
                            for content_item in contents_data:
                                if content_item.get('url', '').endswith(content_id.replace('Content ', '')):
                                    original_item = content_item
                                    break

                            if original_item:
                                original_length = len(original_item.get('content', ''))
                                filtered_length = len(filtered_content)

                                result = {
                                    "filtered_content": filtered_content,
                                    "removed_sections": [],
                                    "kept_sections": [filtered_content] if filtered_content else [],
                                    "filter_stats": {
                                        "original_length": original_length,
                                        "filtered_length": filtered_length,
                                        "noise_removed": original_length - filtered_length,
                                        "sections_kept": 1 if filtered_content else 0,
                                        "sections_removed": 0,
                                        "compression_ratio": filtered_length / original_length if original_length > 0 else 0,
                                        "extraction_method": item.get('extraction_method', 'batch_llm_context_aware')
                                    }
                                }
                                results.append(result)

                # If parsing failed, create fallback results
                if not results:
                    for item in contents_data:
                        content = item.get('content', '')
                        original_length = len(content)
                        # Basic fallback - just return the content as-is
                        results.append({
                            "filtered_content": content,
                            "removed_sections": [],
                            "kept_sections": [content] if content else [],
                            "filter_stats": {
                                "original_length": original_length,
                                "filtered_length": original_length,
                                "noise_removed": 0,
                                "sections_kept": 1 if content else 0,
                                "sections_removed": 0,
                                "compression_ratio": 1.0,
                                "extraction_method": "fallback_no_filtering"
                            }
                        })

            except Exception as e:
                self.logger.warning(f"Failed to parse batch content filtering response: {e}")
                # Create fallback results
                for item in contents_data:
                    content = item.get('content', '')
                    original_length = len(content)
                    results.append({
                        "filtered_content": content,
                        "removed_sections": [],
                        "kept_sections": [content] if content else [],
                        "filter_stats": {
                            "original_length": original_length,
                            "filtered_length": original_length,
                            "noise_removed": 0,
                            "sections_kept": 1 if content else 0,
                            "sections_removed": 0,
                            "compression_ratio": 1.0,
                            "extraction_method": "fallback_parsing_failed"
                        }
                    })

            self.logger.info(f"Batch content filtering complete: {len(results)} contents processed")
            return results

        except Exception as e:
            error_msg = f"CRITICAL: Batch content filtering failed: {e}. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg) from e
