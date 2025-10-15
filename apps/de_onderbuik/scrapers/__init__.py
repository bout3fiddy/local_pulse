"""
Scrapers Package - Web Scraping and Content Extraction

Purpose:
    Contains all web scraping and content extraction services.
    Handles both single-page scraping and image processing.

Components:
    - SimpleWebsiteScraper: Free social media link extraction using requests + BeautifulSoup
    - ImageProcessor: Image analysis and text extraction (ingest_image)

Design Principles:
    - Free, cost-effective scraping (no paid APIs)
    - Focus on social media link extraction
    - Robust error handling and timeouts
    - Comprehensive logging

Usage:
    from apps.de_onderbuik.scrapers import SimpleWebsiteScraper
"""

from .simple_website_scraper import SimpleWebsiteScraper

# Note: ingest_image.py doesn't export a main class, so we don't import it here
# It can be imported directly if needed: from apps.de_onderbuik.scrapers.ingest_image import ...

__all__ = [
    'SimpleWebsiteScraper'
]
