"""
Sophisticated Website Scraper - QR URL and Entity Website Scraping

Purpose:
    Advanced website scraping with URL shortener handling, dead link recovery,
    and LLM-based content synthesis for event context enrichment.
    
    Used by:
    - detection_vision_worker: Scrape QR-detected websites
    - enrichment providers: Scrape entity-specific websites
    
Critical Features:
    - URL shortener fallback (qr.link/e/Vogelfrei → vogelfrei.nl/com/org)
    - Domain hint extraction from poster text
    - BeautifulSoup HTML cleaning (script/style/nav/footer/header removal)
    - LLM synthesis (2-3 paragraph event summary)
    - 3000 char scrape limit for LLM efficiency
    - Comprehensive error handling with graceful degradation
    
Navigation:
    - scrape_and_synthesize_website(): Main entry point
    - _try_fallback_urls(): URL shortener recovery logic
    - _extract_and_clean_html(): HTML parsing and cleaning
    - _synthesize_with_llm(): Context-aware LLM synthesis
    
Design Decisions:
    - Async function for integration with async workers
    - Handles URL shorteners intelligently using poster context
    - Defensive error handling (returns empty string on failure)
    - LLM synthesis creates value-added event context (not raw HTML)
    - 500 token limit, temperature 0.3 for factual synthesis
    
Dependencies:
    - requests: HTTP client
    - beautifulsoup4: HTML parsing
    - apps.enrichment.core.openrouter: LLM synthesis
    
Example Usage:
    from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_website
    
    content = await scrape_and_synthesize_website(
        url="https://qr.link/e/Vogelfrei",
        poster_text="VOGELFREI UTRECHT",
        vision_context={"overall_theme": "Music event"},
        api_key=os.getenv('OPENROUTER_API_KEY'),
        model="google/gemini-2.5-flash-lite-preview-09-2025"
    )

Performance Notes:
    - HTTP request: 1-3 seconds per website
    - LLM synthesis: 1-2 seconds (500 tokens)
    - Total: 2-5 seconds per URL
    - Fallback attempts: 2-4 seconds additional if URL shortener
    - Memory: ~5-10MB per scrape
"""

import logging
from typing import Any, Dict
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


async def scrape_and_synthesize_website(
    url: str,
    poster_text: str,
    vision_context: Dict[str, Any],
    api_key: str,
    model: str,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None
) -> str:
    """
    Scrape website and synthesize content into event context.
    
    Handles URL shorteners and dead links intelligently by inferring
    actual domains from poster text and URL patterns.
    
    @param url: Website URL to scrape
    @type url: str
    @param poster_text: Poster text for context (used for domain hints)
    @type poster_text: str
    @param vision_context: Vision analysis context
    @type vision_context: Dict[str, Any]
    @param api_key: OpenRouter API key for LLM synthesis
    @type api_key: str
    @param model: Vision model for synthesis
    @type model: str
    @return: Synthesized event context (2-3 paragraphs) or empty string on failure
    @rtype: str
    """
    try:
        import requests
        from bs4 import BeautifulSoup
        
        logger.info(f"🌐 Scraping website: {url}")
        
        # Try scraping the URL with redirects
        try:
            response = requests.get(
                url,
                timeout=10,
                allow_redirects=True,
                headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}
            )
            response.raise_for_status()
            logger.info(f"✅ Website loaded (final URL: {response.url})")
            
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            # URL shortener or dead link - try to infer actual domain
            logger.warning(f"⚠️  Original URL failed: {e}")
            
            # Try fallback URLs based on domain hints
            response = _try_fallback_urls(url, poster_text)
            
            if response is None:
                logger.error(f"❌ All fallback attempts failed for {url}")
                return ""
        
        # Extract and clean HTML
        page_text = _extract_and_clean_html(response.content)
        
        if not page_text:
            logger.warning(f"⚠️  No text content extracted from {url}")
            return ""
        
        logger.info(f"📄 Scraped {len(page_text)} characters from website")
        
        # Synthesize with LLM
        synthesized = await _synthesize_with_llm(
            page_text=page_text,
            poster_text=poster_text,
            vision_context=vision_context,
            api_key=api_key,
            model=model,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage
        )
        
        logger.info(f"✅ Synthesized {len(synthesized)} characters from website content")
        
        return synthesized.strip()
        
    except requests.exceptions.RequestException as e:
        logger.warning(f"Failed to scrape website {url}: {e}")
        return ""
    except Exception as e:
        logger.error(f"Website scraping/synthesis failed: {e}")
        return ""


def _try_fallback_urls(url: str, poster_text: str):
    """
    Try fallback URLs when original fails (URL shorteners, dead links).
    
    Extracts domain hints from URL path and poster text, then tries
    common TLDs (.nl, .com, .org).
    
    Example: qr.link/e/Vogelfrei + poster has "VOGELFREI" → try vogelfrei.nl
    
    @param url: Original URL that failed
    @type url: str
    @param poster_text: Poster text for domain hints
    @type poster_text: str
    @return: Response object or None if all attempts fail
    """
    import requests
    
    parsed = urlparse(url)
    path_parts = parsed.path.strip('/').split('/')
    
    # Look for domain hints in path (e.g., qr.link/e/Vogelfrei → vogelfrei)
    domain_hint = None
    for part in path_parts:
        if len(part) > 3 and part.lower() in poster_text.lower():
            domain_hint = part.lower()
            break
    
    if not domain_hint:
        logger.debug(f"No domain hint found in URL path for fallback")
        return None
    
    # Try common TLDs (global TLDs first, then country-specific)
    for tld in ['.com', '.org', '.net', '.io', '.co']:
        fallback_url = f'https://www.{domain_hint}{tld}'
        logger.info(f"🔄 Trying fallback URL: {fallback_url}")
        
        try:
            response = requests.get(
                fallback_url,
                timeout=10,
                allow_redirects=True,
                headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}
            )
            response.raise_for_status()
            logger.info(f"✅ Fallback successful: {response.url}")
            return response
        except Exception:
            continue
    
    return None


def _extract_and_clean_html(html_content: bytes) -> str:
    """
    Parse HTML and extract clean text content.
    
    Removes navigation, scripts, styles, and other non-content elements.
    Limits to 3000 chars for efficient LLM processing.
    
    @param html_content: Raw HTML bytes
    @type html_content: bytes
    @return: Cleaned text content
    @rtype: str
    """
    from bs4 import BeautifulSoup
    
    # Parse HTML
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # Remove script, style, nav, footer, header elements
    for element in soup(['script', 'style', 'nav', 'footer', 'header']):
        element.decompose()
    
    # Extract text content
    page_text = soup.get_text(separator=' ', strip=True)
    
    # Clean up whitespace
    page_text = ' '.join(page_text.split())
    
    # Limit to first 3000 chars for LLM processing
    page_text = page_text[:3000]
    
    return page_text


async def _synthesize_with_llm(
    page_text: str,
    poster_text: str,
    vision_context: Dict[str, Any],
    api_key: str,
    model: str,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None
) -> str:
    """
    Synthesize scraped website content using LLM.
    
    Creates context-aware 2-3 paragraph summary that enriches event understanding.
    
    @param page_text: Cleaned website text
    @type page_text: str
    @param poster_text: Poster text for context
    @type poster_text: str
    @param vision_context: Vision analysis context
    @type vision_context: Dict[str, Any]
    @param api_key: OpenRouter API key
    @type api_key: str
    @param model: Model identifier
    @type model: str
    @return: Synthesized event context
    @rtype: str
    """
    from apps.enrichment.core.openrouter import OpenRouterClient
    
    openrouter = OpenRouterClient(
        api_key=api_key,
        model=model
    )
    
    synthesis_prompt = f"""You are synthesizing website content into event context.

POSTER CONTEXT:
{poster_text}

POSTER THEME: {vision_context.get('overall_theme', 'Unknown')}

WEBSITE CONTENT:
{page_text}

YOUR TASK:
Extract and synthesize event-relevant information from the website that adds value beyond what's on the poster.

Focus on:
- Event background and purpose
- Organizer information and mission
- Additional context about performers/participants
- Important details not visible on poster
- Practical information for attendees

Create a concise 2-3 paragraph summary that enriches understanding of this event.
Write in clear, informative prose suitable for event descriptions.

Return ONLY the synthesized text, no JSON, no explanations."""

    synthesized = openrouter.generate_text(
        synthesis_prompt,
        max_tokens=500,
        temperature=0.3,
        poster_id=poster_id,
        run_id=run_id,
        stage=stage
    )
    
    return synthesized.strip()

