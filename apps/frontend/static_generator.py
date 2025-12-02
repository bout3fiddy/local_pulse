"""
Static Site Generator for Local Pulse Frontend.

Purpose:
    Generates static HTML files from database content and uploads to GCS bucket.
    Reuses existing database queries, models, and Jinja2 templates.

Workflow:
    1. Connect to Cloud SQL database
    2. Fetch all events using existing Database.get_all_events()
    3. Fetch event details for each event using Database.get_event_detail()
    4. Render HTML pages using existing Jinja2 templates
    5. Copy static assets (CSS, JS, fonts, images)
    6. Upload everything to GCS bucket

Design Decisions:
    - Reuses existing database.py queries (no duplication)
    - Reuses existing Jinja2 templates (landing.html.j2, event_page.html.j2, etc.)
    - Reuses existing Jinja2 filters (safe_dict, format_entity_type, city_to_color)
    - Generates static HTML files in directory structure:
      - index.html (landing page)
      - event/{poster_id}/index.html (one per event)
      - about/index.html (static about page)
    - Copies static assets maintaining directory structure
    - Uploads to GCS bucket for Cloud CDN serving

Dependencies:
    - Uses: apps.frontend.database, apps.frontend.config, apps.frontend.models
    - Uses: Jinja2 templates from apps/frontend/templates/
    - Uses: Static assets from apps/frontend/static/
    - External: google-cloud-storage for GCS uploads
"""

import asyncio
import logging
import os
import shutil
from pathlib import Path
from typing import List

from google.cloud import storage
from jinja2 import Environment, FileSystemLoader, select_autoescape

from apps.frontend.database import Database
from apps.frontend.config import get_settings
from apps.frontend.models import EventSummary, EventDetail

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Get settings
settings = get_settings()

# Base directory for frontend app
BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

# Output directory for generated static files
OUTPUT_DIR = Path("/tmp/static_site")


def safe_dict(value):
    """
    Return value if it's a dict, otherwise None.
    
    @type value: any
    @param value: Value to check
    
    @rtype: dict or None
    @return: Value if dict, otherwise None
    """
    return value if isinstance(value, dict) else None


def format_entity_type(value):
    """
    Format entity type: visual_artist → Visual Artist.
    
    @type value: str
    @param value: Entity type string
    
    @rtype: str
    @return: Formatted entity type
    """
    if not value:
        return value
    return value.replace('_', ' ').title()


def city_to_color(city):
    """
    Generate a consistent color for a city using hash-based color generation.
    
    Uses MD5 hash to ensure same city always gets same color.
    Returns a color from a curated palette of distinct, readable colors.
    
    @type city: str
    @param city: City name
    
    @rtype: str
    @return: CSS color value (hex or color name)
    """
    import hashlib
    
    if not city:
        return "#64748b"  # Default gray
    
    # Curated palette of distinct, vibrant colors for terminal theme
    color_palette = [
        "#8b5cf6",  # Purple (like music tag)
        "#06b6d4",  # Cyan (like art tag)
        "#10b981",  # Green
        "#f97316",  # Orange
        "#ec4899",  # Pink
        "#eab308",  # Yellow
        "#ef4444",  # Red
        "#3b82f6",  # Blue
        "#14b8a6",  # Teal
        "#f59e0b",  # Amber
        "#8b5cf6",  # Violet
        "#84cc16",  # Lime
    ]
    
    # Generate hash from city name
    hash_value = int(hashlib.md5(city.encode()).hexdigest(), 16)
    
    # Select color from palette based on hash
    color_index = hash_value % len(color_palette)
    return color_palette[color_index]


async def generate_static_site():
    """
    Generate complete static site from database content.
    
    @raise Exception: If generation fails
    """
    logger.info("🚀 Starting static site generation...")
    
    # Initialize database connection
    db = Database()
    await db.connect()
    
    try:
        # Setup Jinja2 environment with filters
        env = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=select_autoescape(['html', 'xml'])
        )
        
        # Add custom filters (same as main.py)
        env.filters['safe_dict'] = safe_dict
        env.filters['format_entity_type'] = format_entity_type
        env.filters['city_to_color'] = city_to_color
        
        # Create output directory structure
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "event").mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "about").mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "static").mkdir(parents=True, exist_ok=True)
        
        logger.info(f"📁 Output directory: {OUTPUT_DIR}")
        
        # Create a mock Request object for templates that expect it
        class MockRequest:
            def __init__(self):
                self.url = None
                self.base_url = None
        
        # 1. Generate landing page (index.html)
        logger.info("📄 Generating landing page...")
        events = await db.get_all_events(limit=50)
        logger.info(f"   Found {len(events)} events")
        
        landing_template = env.get_template("landing.html.j2")
        landing_html = landing_template.render(
            request=MockRequest(),
            events=events,
            site_name=settings.app_name
        )
        
        (OUTPUT_DIR / "index.html").write_text(landing_html, encoding='utf-8')
        logger.info("✅ Generated index.html")
        
        # 2. Generate event detail pages
        logger.info("📄 Generating event detail pages...")
        event_count = 0
        
        for event_summary in events:
            poster_id = event_summary.poster_id
            
            try:
                event_detail = await db.get_event_detail(poster_id)
                
                if not event_detail:
                    logger.warning(f"⚠️  No event detail found for {poster_id}, skipping")
                    continue
                
                # Create event directory
                event_dir = OUTPUT_DIR / "event" / poster_id
                event_dir.mkdir(parents=True, exist_ok=True)
                
                # Render event page
                event_template = env.get_template("event_page.html.j2")
                event_html = event_template.render(
                    request=MockRequest(),
                    poster=event_detail.poster,
                    event=event_detail.event,
                    performers=event_detail.performers,
                    venue=event_detail.venue,
                    poster_url=event_detail.poster_url,
                    vision_context=event_detail.vision_context,
                    site_name=settings.app_name
                )
                
                # Write to event/{poster_id}/index.html
                (event_dir / "index.html").write_text(event_html, encoding='utf-8')
                event_count += 1
                
            except Exception as e:
                # CRITICAL: If event page generation fails, we're producing an incomplete static site.
                # This must fail loudly so operators know the site is incomplete.
                logger.error(f"❌ Failed to generate event page for {poster_id}: {e}", exc_info=True)
                raise
        
        logger.info(f"✅ Generated {event_count} event detail pages")
        
        # 3. Generate about page
        logger.info("📄 Generating about page...")
        about_template = env.get_template("about.html.j2")
        about_html = about_template.render(
            request=MockRequest(),
            site_name=settings.app_name
        )
        
        (OUTPUT_DIR / "about" / "index.html").write_text(about_html, encoding='utf-8')
        logger.info("✅ Generated about/index.html")
        
        # 4. Copy static assets
        logger.info("📦 Copying static assets...")
        
        # Copy entire static directory
        if STATIC_DIR.exists():
            static_output = OUTPUT_DIR / "static"
            if static_output.exists():
                shutil.rmtree(static_output)
            shutil.copytree(STATIC_DIR, static_output)
            logger.info(f"✅ Copied static assets from {STATIC_DIR} to {static_output}")
        else:
            logger.warning(f"⚠️  Static directory not found: {STATIC_DIR}")
        
        logger.info("✅ Static site generation complete!")
        logger.info(f"   Generated {event_count + 2} HTML pages")
        logger.info(f"   Output directory: {OUTPUT_DIR}")
        
    finally:
        await db.disconnect()


def upload_to_gcs(bucket_name: str, source_dir: Path):
    """
    Upload generated static files to GCS bucket.
    
    @type bucket_name: str
    @param bucket_name: GCS bucket name
    
    @type source_dir: Path
    @param source_dir: Directory containing generated static files
    
    @raise Exception: If upload fails
    """
    logger.info(f"☁️  Uploading to GCS bucket: {bucket_name}")
    
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    
    uploaded_count = 0
    
    # Walk through all files in source directory
    for root, dirs, files in os.walk(source_dir):
        for file in files:
            file_path = Path(root) / file
            
            # Calculate relative path from source_dir
            relative_path = file_path.relative_to(source_dir)
            
            # Convert to GCS blob path (use forward slashes)
            blob_path = str(relative_path).replace('\\', '/')
            
            # Upload file
            blob = bucket.blob(blob_path)
            blob.upload_from_filename(str(file_path))
            
            # Set content type based on file extension
            if file_path.suffix == '.html':
                blob.content_type = 'text/html; charset=utf-8'
            elif file_path.suffix == '.css':
                blob.content_type = 'text/css'
            elif file_path.suffix == '.js':
                blob.content_type = 'application/javascript'
            elif file_path.suffix in ['.woff2', '.woff', '.ttf']:
                blob.content_type = 'font/woff2' if file_path.suffix == '.woff2' else 'font/woff'
            elif file_path.suffix in ['.jpg', '.jpeg']:
                blob.content_type = 'image/jpeg'
            elif file_path.suffix == '.png':
                blob.content_type = 'image/png'
            
            blob.patch()
            
            uploaded_count += 1
            
            if uploaded_count % 10 == 0:
                logger.info(f"   Uploaded {uploaded_count} files...")
    
    logger.info(f"✅ Uploaded {uploaded_count} files to GCS bucket")


async def main():
    """
    Main entry point for static site generation.
    
    @raise Exception: If generation or upload fails
    """
    try:
        # Generate static site
        await generate_static_site()
        
        # Check if we should skip GCS upload (for local testing)
        skip_upload = os.getenv('SKIP_GCS_UPLOAD', 'false').lower() == 'true'
        
        if skip_upload:
            logger.info("⏭️  Skipping GCS upload (local test mode)")
            logger.info(f"📁 Generated files are in: {OUTPUT_DIR}")
            logger.info("   You can serve them locally with: python -m http.server --directory /tmp/static_site")
        else:
            # Get bucket name from environment or settings
            bucket_name = os.getenv('STATIC_SITE_BUCKET', 'localpulse-static')
            
            # Upload to GCS
            upload_to_gcs(bucket_name, OUTPUT_DIR)
            
            logger.info("🎉 Static site generation and upload complete!")
        
    except Exception as e:
        logger.error(f"❌ Static site generation failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())

