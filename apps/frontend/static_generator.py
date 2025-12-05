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
import re
import unicodedata
import json
from pathlib import Path
from typing import List, Optional

from google.cloud import storage
from google.auth import default
from google.auth.transport.requests import Request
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


def create_slug(text: str, max_length: int = 50) -> str:
    """
    Create URL-friendly slug from text.
    
    @type text: str
    @param text: Text to convert to slug
    
    @type max_length: int
    @param max_length: Maximum length of slug (default: 50)
    
    @rtype: str
    @return: URL-friendly slug
    """
    if not text:
        return ""
    
    # Normalize Unicode characters (e.g., é -> e)
    text = unicodedata.normalize('NFKD', text)
    
    # Convert to lowercase and remove non-ASCII characters
    text = text.encode('ascii', 'ignore').decode('ascii').lower()
    
    # Replace spaces and underscores with hyphens
    text = re.sub(r'[\s_]+', '-', text)
    
    # Remove all non-alphanumeric characters except hyphens
    text = re.sub(r'[^a-z0-9\-]', '', text)
    
    # Replace multiple hyphens with single hyphen
    text = re.sub(r'-+', '-', text)
    
    # Remove leading/trailing hyphens
    text = text.strip('-')
    
    # Truncate to max_length
    if len(text) > max_length:
        text = text[:max_length].rstrip('-')
    
    return text


def extract_city_from_venue(venue_google_places: Optional[dict]) -> Optional[str]:
    """
    Extract city name from venue Google Places data.
    
    @type venue_google_places: Optional[dict]
    @param venue_google_places: Google Places data dictionary
    
    @rtype: Optional[str]
    @return: City name or None if not found
    """
    if not venue_google_places or not isinstance(venue_google_places, dict):
        return None
    
    # Strategy 1: Try addressComponents (New API format)
    address_components = venue_google_places.get('addressComponents', [])
    if address_components:
        for component in address_components:
            types = component.get('types', [])
            if 'locality' in types:
                return component.get('longText') or component.get('longName') or component.get('long_name')
    
    # Strategy 2: Try address_components (old format)
    address_components_old = venue_google_places.get('address_components', [])
    if address_components_old:
        for component in address_components_old:
            types = component.get('types', [])
            if 'locality' in types:
                return component.get('longText') or component.get('long_name')
    
    # Strategy 3: Parse from formatted address
    address = venue_google_places.get('address', '') or venue_google_places.get('formattedAddress', '')
    if address:
        parts = [p.strip() for p in address.split(',')]
        for part in parts[1:]:
            words = part.split()
            if words and any(c.isdigit() for c in words[0]):
                city_words = []
                for word in words:
                    if not any(c.isdigit() for c in word) and not (len(word) <= 2 and word.isupper()):
                        city_words.append(word)
                if city_words and city_words[0].lower() not in ['nl', 'nederland', 'netherlands']:
                    return ' '.join(city_words)
    
    return None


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
        env.filters['create_slug'] = create_slug
        
        # Create output directory structure
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "events").mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "event").mkdir(parents=True, exist_ok=True)  # Keep for backwards compatibility
        (OUTPUT_DIR / "about").mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "static").mkdir(parents=True, exist_ok=True)
        
        logger.info(f"📁 Output directory: {OUTPUT_DIR}")
        
        # Create a mock Request object for templates that expect it
        class MockRequest:
            def __init__(self):
                self.url = None
                self.base_url = None
        
        # 1. Fetch all events
        logger.info("📄 Fetching events...")
        events = await db.get_all_events(limit=50)
        logger.info(f"   Found {len(events)} events")
        
        # 2. Compute collision-resolved slugs for all events (before generating pages)
        # This ensures landing page URLs match event detail page URLs
        logger.info("🔗 Computing collision-resolved slugs...")
        slug_usage: dict[tuple[str | None, str], list[str]] = {}
        resolved_slugs: dict[str, str] = {}
        
        for event_summary in events:
            # Generate base slug from title
            event_slug = create_slug(event_summary.title)
            city_slug = None
            
            # Extract city slug if available
            if event_summary.venue_city:
                city_slug = create_slug(event_summary.venue_city)
            
            # Check for slug collision
            slug_key = (city_slug, event_slug)
            if slug_key in slug_usage:
                # Collision detected - append poster_id suffix for uniqueness
                slug_usage[slug_key].append(event_summary.poster_id)
                
                # Generate unique slug by appending poster_id suffix
                poster_suffix = event_summary.poster_id[:8]
                event_slug_unique = f"{event_slug}-{poster_suffix}"
                unique_slug_key = (city_slug, event_slug_unique)
                suffix_counter = 1
                
                # If the unique slug is also taken (rare but possible), append counter
                while unique_slug_key in slug_usage:
                    event_slug_unique = f"{event_slug}-{poster_suffix}-{suffix_counter}"
                    unique_slug_key = (city_slug, event_slug_unique)
                    suffix_counter += 1
                    if suffix_counter > 1000:  # Safety limit
                        logger.error(
                            f"❌ Unable to generate unique slug after 1000 attempts for "
                            f"poster_id {event_summary.poster_id}. This should never happen."
                        )
                        raise RuntimeError(f"Failed to generate unique slug for {event_summary.poster_id}")
                
                # Track the unique slug
                slug_key = unique_slug_key
                slug_usage[slug_key] = [event_summary.poster_id]
            else:
                # First use of this slug combination
                slug_usage[slug_key] = [event_summary.poster_id]
                event_slug_unique = event_slug
            
            # Store resolved slug for this poster_id
            resolved_slugs[event_summary.poster_id] = event_slug_unique
        
        if len(slug_usage) < len(events):
            collisions = len(events) - len(slug_usage)
            logger.info(f"   Resolved {collisions} slug collision(s)")
        
        # 3. Fetch filter options for UI
        logger.info("📄 Fetching filter options...")
        filter_options = await db.get_filter_options()
        
        # 4. Generate landing page (index.html) with resolved slugs
        logger.info("📄 Generating landing page...")
        landing_template = env.get_template("landing.html.j2")
        landing_html = landing_template.render(
            request=MockRequest(),
            events=events,
            resolved_slugs=resolved_slugs,
            filter_options=filter_options,
            active_filters={},  # No active filters for static page
            has_active_filters=False,
            site_name=settings.app_name
        )
        
        (OUTPUT_DIR / "index.html").write_text(landing_html, encoding='utf-8')
        logger.info("✅ Generated index.html")
        
        # 4. Generate event detail pages
        logger.info("📄 Generating event detail pages...")
        event_count = 0
        
        for event_summary in events:
            poster_id = event_summary.poster_id
            
            try:
                event_detail = await db.get_event_detail(poster_id)
                
                if not event_detail:
                    logger.warning(f"⚠️  No event detail found for {poster_id}, skipping")
                    continue
                
                # Use pre-computed resolved slug (from collision resolution above)
                event_slug_unique = resolved_slugs.get(poster_id)
                
                # Generate city slug if available
                city_slug = None
                if event_detail.venue and event_detail.venue.google_places:
                    city_name = extract_city_from_venue(event_detail.venue.google_places)
                    if city_name:
                        city_slug = create_slug(city_name)
                
                # Fallback: if resolved slug not found (shouldn't happen), compute it
                if not event_slug_unique:
                    logger.warning(f"⚠️  No resolved slug found for {poster_id}, computing fallback slug")
                    event_slug_unique = create_slug(event_detail.event.title)
                
                # Generate canonical URL - prefer slug format if we have city
                if city_slug:
                    canonical_url = f"{settings.site_url}/events/{city_slug}/{event_slug_unique}/"
                    # Create slug-based directory structure
                    event_dir = OUTPUT_DIR / "events" / city_slug / event_slug_unique
                else:
                    canonical_url = f"{settings.site_url}/event/{poster_id}/"
                    # Fallback to UUID-based directory structure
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
                    site_name=settings.app_name,
                    site_url=settings.site_url,
                    canonical_url=canonical_url
                )
                
                # Write to events/{city}/{event}/index.html or event/{poster_id}/index.html
                (event_dir / "index.html").write_text(event_html, encoding='utf-8')
                event_count += 1
                
                # Also create UUID-based redirect for backwards compatibility (if using slug format)
                if city_slug:
                    uuid_dir = OUTPUT_DIR / "event" / poster_id
                    uuid_dir.mkdir(parents=True, exist_ok=True)
                    redirect_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta http-equiv="refresh" content="0; url={canonical_url}">
    <link rel="canonical" href="{canonical_url}">
    <title>Redirecting...</title>
</head>
<body>
    <p>Redirecting to <a href="{canonical_url}">{canonical_url}</a></p>
    <script>window.location.href = "{canonical_url}";</script>
</body>
</html>"""
                    (uuid_dir / "index.html").write_text(redirect_html, encoding='utf-8')
                
            except Exception as e:
                # CRITICAL: If event page generation fails, we're producing an incomplete static site.
                # This must fail loudly so operators know the site is incomplete.
                logger.error(f"❌ Failed to generate event page for {poster_id}: {e}", exc_info=True)
                raise
        
        # Report collision statistics
        # Count collisions by checking which resolved slugs contain poster_id suffixes
        collisions = []
        for poster_id, resolved_slug in resolved_slugs.items():
            # Check if resolved slug contains a poster_id suffix (indicates collision resolution)
            if '-' in resolved_slug:
                parts = resolved_slug.split('-')
                # Check if last part or second-to-last part is 8-char hex (poster_id suffix)
                if len(parts) >= 2:
                    last_part = parts[-1]
                    if len(last_part) == 8 and all(c in '0123456789abcdef' for c in last_part.lower()):
                        # This slug was collision-resolved
                        base_slug = '-'.join(parts[:-1])
                        collisions.append((poster_id, base_slug, resolved_slug))
        
        if collisions:
            logger.warning(
                f"⚠️  Slug collision summary: {len(collisions)} events had slug collisions. "
                f"All collisions were resolved by appending poster_id suffixes."
            )
            # Group by base slug to show which events collided
            from collections import defaultdict
            collision_groups = defaultdict(list)
            for poster_id, base_slug, resolved_slug in collisions:
                collision_groups[base_slug].append((poster_id, resolved_slug))
            
            for base_slug, events_list in collision_groups.items():
                if len(events_list) > 1:
                    logger.warning(
                        f"   Collision group: base_slug='{base_slug}', "
                        f"affected {len(events_list)} events: {[pid for pid, _ in events_list]}"
                    )
        else:
            logger.info("✅ No slug collisions detected - all event slugs are unique")
        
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


def invalidate_cdn_cache(url_map_name: str = "localpulse-static-url-map"):
    """
    Invalidate Cloud CDN cache to serve fresh content immediately.
    
    Uses Google Cloud Compute API to invalidate CDN cache.
    
    @type url_map_name: str
    @param url_map_name: URL map name for cache invalidation
    
    @raise Exception: If invalidation fails
    """
    project_id = os.getenv("PROJECT_ID", "localpulse-469114")
    
    logger.info(f"🔄 Invalidating CDN cache for {url_map_name}...")
    
    try:
        # Use REST API to invalidate CDN cache (simpler than protobuf client)
        from google.auth import default
        from google.auth.transport.requests import Request
        import requests
        
        # Get default credentials
        credentials, _ = default()
        
        # Refresh credentials if needed
        if not credentials.valid:
            credentials.refresh(Request())
        
        # Use REST API to invalidate cache
        url = f"https://compute.googleapis.com/compute/v1/projects/{project_id}/global/urlMaps/{url_map_name}/invalidateCache"
        
        headers = {
            "Authorization": f"Bearer {credentials.token}",
            "Content-Type": "application/json"
        }
        
        # The API expects "path" (singular string), not "paths"
        payload = {
            "path": "/*"
        }
        
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        
        result = response.json()
        operation_name = result.get('name', 'unknown')
        logger.info(f"✅ CDN cache invalidation request accepted: {operation_name}")
        logger.info("   Note: Cache invalidation is asynchronous and may take a few minutes to complete")
    except Exception as e:
        logger.error(f"❌ CDN cache invalidation failed: {e}", exc_info=True)
        # Don't raise - cache invalidation failure shouldn't fail the whole job
        # The files are uploaded, cache will expire naturally
        logger.warning("⚠️  Continuing despite cache invalidation failure - files are uploaded to GCS")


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
            
            # Invalidate CDN cache
            invalidate_cdn_cache()
            
            logger.info("🎉 Static site generation, upload, and cache invalidation complete!")
        
    except Exception as e:
        logger.error(f"❌ Static site generation failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())

