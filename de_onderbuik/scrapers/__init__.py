"""
Scrapers Package - Web Scraping and Content Extraction

Purpose:
    Contains all web scraping and content extraction services.
    Handles both single-page scraping and image processing.

Components:
    - FirecrawlScraper: Clean single-page web scraping using Firecrawl API
    - ImageProcessor: Image analysis and text extraction (ingest_image)

Design Principles:
    - Efficient single-page focus (no complex crawling)
    - Clean content extraction without redundant filtering
    - Cost-effective API usage
    - Robust error handling
    - Comprehensive logging

Usage:
    from de_onderbuik.scrapers import FirecrawlScraper
"""

from .firecrawl_scraper import FirecrawlScraper

# Note: ingest_image.py doesn't export a main class, so we don't import it here
# It can be imported directly if needed: from de_onderbuik.scrapers.ingest_image import ...

__all__ = [
    'FirecrawlScraper'
]
