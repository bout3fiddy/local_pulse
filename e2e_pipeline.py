#!/usr/bin/env python3
"""
Local Pulse - End-to-End Pipeline with Enrichment
==================================================

This script provides a comprehensive demonstration of the entire Local Pulse pipeline including:

1. 📸 Image Processing & Poster Detection
2. 🤖 Multimodal Analysis & Event Extraction  
3. 🔍 Enrichment Pipeline (Tavily Research + AI Synthesis)
4. 💾 Results Caching & Storage

Features:
- 🌈 Colorful, verbose logging with emojis
- 📊 Human-readable API call details
- 🔍 Step-by-step enrichment process
- ⚡ Real-time progress indicators
- 📈 Detailed performance metrics

Usage:
    poetry run python e2e_pipeline.py /path/to/image.jpg
    poetry run python e2e_pipeline.py /path/to/images/

@author: Local Pulse Team
@version: 4.0.0
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
import traceback

# Add the project root to Python path for imports
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

import local_pulse
from local_pulse.utils.file_operations import find_images_in_directory, format_file_size
from local_pulse.utils.image_processing import get_image_info
from local_pulse.utils.logger import setup_logger, get_logger
from local_pulse.data.schemas import EventData, EnrichmentResult
from local_pulse.agent.api import analyze_poster, enrich_event

# ANSI Color codes for beautiful terminal output
class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    
    # Custom colors
    BRIGHT_YELLOW = '\033[93m'
    BRIGHT_GREEN = '\033[92m'
    BRIGHT_RED = '\033[91m'
    BRIGHT_BLUE = '\033[94m'
    BRIGHT_MAGENTA = '\033[95m'
    BRIGHT_CYAN = '\033[96m'


def colored_print(text: str, color: str = Colors.ENDC, bold: bool = False):
    """Print colored text to terminal."""
    prefix = Colors.BOLD if bold else ""
    print(f"{prefix}{color}{text}{Colors.ENDC}")


def print_banner():
    """Print a beautiful startup banner."""
    colored_print("=" * 80, Colors.BRIGHT_CYAN, bold=True)
    colored_print("🚀 LOCAL PULSE - END-TO-END PIPELINE", Colors.BRIGHT_MAGENTA, bold=True)
    colored_print("   Complete Image → Events → Enrichment Demonstration", Colors.BRIGHT_BLUE)
    colored_print(f"📦 Version: {local_pulse.__version__}", Colors.OKGREEN)
    colored_print(f"⏰ Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", Colors.OKGREEN)
    colored_print("=" * 80, Colors.BRIGHT_CYAN, bold=True)
    print()


def print_section_header(title: str, emoji: str = "🔄"):
    """Print a section header with styling."""
    print()
    colored_print(f"{emoji} {title.upper()}", Colors.BRIGHT_YELLOW, bold=True)
    colored_print("─" * (len(title) + 4), Colors.WARNING)


def print_step(step: str, status: str = "INFO", indent: int = 0):
    """Print a step with appropriate coloring."""
    prefix = "  " * indent
    if status == "SUCCESS":
        colored_print(f"{prefix}✅ {step}", Colors.BRIGHT_GREEN)
    elif status == "ERROR":
        colored_print(f"{prefix}❌ {step}", Colors.BRIGHT_RED)
    elif status == "WARNING":
        colored_print(f"{prefix}⚠️  {step}", Colors.WARNING)
    elif status == "PROGRESS":
        colored_print(f"{prefix}🔄 {step}", Colors.BRIGHT_BLUE)
    else:
        colored_print(f"{prefix}ℹ️  {step}", Colors.OKBLUE)


def print_api_call_details(api_name: str, endpoint: str, model: str, tokens: int = None, duration: float = None):
    """Print detailed API call information."""
    print_step(f"📡 API Call: {api_name}", "PROGRESS", indent=1)
    print_step(f"🔗 Endpoint: {endpoint}", indent=2)
    print_step(f"🤖 Model: {model}", indent=2)
    if tokens:
        print_step(f"🎯 Tokens: {tokens:,}", indent=2)
    if duration:
        print_step(f"⏱️  Duration: {duration:.2f}s", indent=2)


def print_enrichment_queries(entity_name: str, queries: List[str]):
    """Print enrichment queries in a readable format."""
    print_step(f"🔍 Generated queries for '{entity_name}':", indent=1)
    for i, query in enumerate(queries, 1):
        colored_print(f"    {i}. \"{query}\"", Colors.OKCYAN)


def print_search_results_summary(entity_name: str, results_count: int, sources: List[str]):
    """Print search results summary."""
    print_step(f"📊 Found {results_count} results for '{entity_name}'", "SUCCESS", indent=1)
    if sources:
        print_step("📰 Top sources:", indent=2)
        for i, source in enumerate(sources[:3], 1):
            colored_print(f"      {i}. {source}", Colors.OKGREEN)


def setup_verbose_logging():
    """Setup extremely verbose logging for the pipeline."""
    setup_logger(verbose=True, log_level='DEBUG')
    logger = get_logger()
    
    print_banner()
    logger.info("🔧 Verbose logging enabled - maximum detail mode activated")
    logger.info("📝 All API calls, prompts, and responses will be logged")


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Local Pulse - End-to-End Pipeline with Enrichment",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Process a single image with full enrichment
    python e2e_pipeline.py ./images/poster.jpg
    
    # Process directory (enrichment on first successful image only)  
    python e2e_pipeline.py ./images/
    
    # Skip enrichment entirely
    python e2e_pipeline.py ./images/poster.jpg --skip-enrichment
    
    # Force enrichment even with missing credentials (for debugging)
    python e2e_pipeline.py ./images/poster.jpg --force-enrichment
        """
    )
    
    parser.add_argument(
        'input',
        type=str,
        help='Path to image file or directory to process'
    )
    
    parser.add_argument(
        '--skip-enrichment',
        action='store_true',
        help='Skip the enrichment pipeline (analysis only)'
    )
    
    parser.add_argument(
        '--force-enrichment',
        action='store_true',
        help='Force enrichment to run even with missing credentials (for debugging)'
    )
    
    args = parser.parse_args()
    
    # Validate conflicting arguments
    if args.skip_enrichment and args.force_enrichment:
        parser.error("--skip-enrichment and --force-enrichment cannot be used together")
    
    return args


def validate_environment_verbose(input_path: str) -> bool:
    """Validate environment with verbose feedback."""
    print_section_header("Environment Validation", "🔍")
    
    logger = get_logger()
    all_good = True
    
    # Check API keys with detailed feedback
    print_step("Checking API keys...", "PROGRESS")
    
    openrouter_key = os.getenv('OPENROUTER_API_KEY')
    replicate_key = os.getenv('REPLICATE_API_KEY')
    tavily_key = os.getenv('TAVILY_API_KEY')
    
    if openrouter_key:
        masked_key = f"{openrouter_key[:8]}...{openrouter_key[-4:]}" if len(openrouter_key) > 12 else "***"
        print_step(f"OpenRouter API Key: {masked_key} ✓", "SUCCESS", indent=1)
    else:
        print_step("OpenRouter API Key: Missing ❌", "ERROR", indent=1)
        all_good = False
    
    if replicate_key:
        masked_key = f"{replicate_key[:8]}...{replicate_key[-4:]}" if len(replicate_key) > 12 else "***"
        print_step(f"Replicate API Key: {masked_key} ✓", "SUCCESS", indent=1)
    else:
        print_step("Replicate API Key: Missing ❌", "ERROR", indent=1)
        all_good = False
    
    if tavily_key:
        masked_key = f"{tavily_key[:8]}...{tavily_key[-4:]}" if len(tavily_key) > 12 else "***"
        print_step(f"Tavily API Key: {masked_key} ✓", "SUCCESS", indent=1)
    else:
        print_step("Tavily API Key: Missing (enrichment will be skipped) ⚠️", "WARNING", indent=1)
    
    # Check input path
    print_step("Validating input path...", "PROGRESS")
    input_path_obj = Path(input_path)
    
    if not input_path_obj.exists():
        print_step(f"Input path not found: {input_path}", "ERROR", indent=1)
        all_good = False
    elif input_path_obj.is_file():
        valid_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp'}
        if input_path_obj.suffix.lower() not in valid_extensions:
            print_step(f"Invalid image format: {input_path_obj.suffix}", "ERROR", indent=1)
            all_good = False
        else:
            print_step(f"Single image file validated: {input_path_obj.name}", "SUCCESS", indent=1)
    elif input_path_obj.is_dir():
        print_step(f"Directory validated: {input_path}", "SUCCESS", indent=1)
    else:
        print_step("Path is neither file nor directory", "ERROR", indent=1)
        all_good = False
    
    if all_good:
        print_step("Environment validation passed!", "SUCCESS")
    else:
        print_step("Environment validation failed!", "ERROR")
    
    return all_good


async def analyze_image_verbose(image_path: str, config: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze image with verbose logging."""
    print_section_header("Image Analysis Pipeline", "📸")
    
    logger = get_logger()
    filename = Path(image_path).name
    
    print_step(f"Processing: {filename}")
    
    # Show image details
    try:
        info = get_image_info(image_path)
        print_step(f"📄 Image: {info['width']}x{info['height']}, {format_file_size(info['file_size_bytes'])}", indent=1)
    except Exception as e:
        print_step(f"Could not get image info: {e}", "WARNING", indent=1)
    
    print_step("🔄 Starting poster detection and multimodal analysis...", "PROGRESS")
    
    start_time = time.perf_counter()
    
    try:
        # Call the agent's analysis function
        result = await analyze_poster(
            image_path=image_path,
            config=config
        )
        
        analysis_time = time.perf_counter() - start_time
        
        if result['success']:
            events_count = len(result['events'])
            print_step(f"Analysis completed in {analysis_time:.2f}s", "SUCCESS")
            print_step(f"📊 Extracted {events_count} events", "SUCCESS", indent=1)
            
            # Show detailed event information
            for i, event in enumerate(result['events'], 1):
                print_step(f"Event {i}:", indent=1)
                print_step(f"🎵 Name: {event.get('eventName', 'N/A')}", indent=2)
                print_step(f"🎤 Artists: {', '.join(event.get('artists', []))}", indent=2)
                print_step(f"📍 Venue: {event.get('venue', {}).get('name', 'N/A')}", indent=2)
                print_step(f"📅 Date: {event.get('date', {}).get('rawText', 'N/A')}", indent=2)
                print_step(f"🎯 Confidence: {event.get('extractionConfidence', 0.0):.3f}", indent=2)
        else:
            print_step(f"Analysis failed in {analysis_time:.2f}s", "ERROR")
            print_step(f"Error: {result.get('error', 'Unknown error')}", "ERROR", indent=1)
        
        return result
        
    except Exception as e:
        analysis_time = time.perf_counter() - start_time
        print_step(f"Analysis failed with exception in {analysis_time:.2f}s", "ERROR")
        print_step(f"Exception: {str(e)}", "ERROR", indent=1)
        
        return {
            "success": False,
            "events": [],
            "error": str(e),
            "error_type": type(e).__name__,
            "processing_time_seconds": analysis_time,
            "metadata": {
                "image_path": image_path,
                "analysis_timestamp": datetime.now().isoformat()
            }
        }


async def enrich_event_verbose(event_data: Dict[str, Any], event_index: int = 0, force: bool = False) -> Optional[EnrichmentResult]:
    """Enrich a single event with verbose logging."""
    print_section_header(f"Event Enrichment Pipeline - Event {event_index + 1}", "🔍")
    
    logger = get_logger()
    
    try:
        # Check credentials first if force mode
        if force:
            print_step("🔍 FORCE MODE: Checking enrichment credentials...", "PROGRESS")
            tavily_key = os.getenv('TAVILY_API_KEY')
            openrouter_key = os.getenv('OPENROUTER_API_KEY')
            
            if not tavily_key:
                print_step("❌ TAVILY_API_KEY missing - enrichment will likely fail", "ERROR", indent=1)
            else:
                masked_tavily = f"{tavily_key[:8]}...{tavily_key[-4:]}" if len(tavily_key) > 12 else "***"
                print_step(f"✅ TAVILY_API_KEY: {masked_tavily}", "SUCCESS", indent=1)
            
            if not openrouter_key:
                print_step("❌ OPENROUTER_API_KEY missing - enrichment will likely fail", "ERROR", indent=1)
            else:
                masked_openrouter = f"{openrouter_key[:8]}...{openrouter_key[-4:]}" if len(openrouter_key) > 12 else "***"
                print_step(f"✅ OPENROUTER_API_KEY: {masked_openrouter}", "SUCCESS", indent=1)
            
            # Check GCP credentials
            print_step("🔍 Checking GCP/Firestore credentials...", "PROGRESS", indent=1)
            try:
                from google.cloud import firestore
                # Try to create a client to test credentials
                client = firestore.Client()
                print_step("✅ GCP credentials available", "SUCCESS", indent=2)
            except Exception as gcp_error:
                print_step(f"❌ GCP credentials issue: {str(gcp_error)[:100]}...", "ERROR", indent=2)
                print_step("💡 This may cause cache service failures", "WARNING", indent=2)
        
        # Import VenueInfo schema
        from local_pulse.data.schemas import VenueInfo
        
        # Convert dict to EventData schema
        venue_data = event_data.get('venue', {})
        venue_info = VenueInfo(
            name=venue_data.get('name', ''),
            locationDetails=venue_data.get('locationDetails', ''),
            address=venue_data.get('address', ''),
            city=venue_data.get('city', ''),
            country=venue_data.get('country', ''),
            postalCode=venue_data.get('postalCode', ''),
            website=venue_data.get('website', ''),
            contactInfo=venue_data.get('contactInfo', {})
        )
        
        event_schema = EventData(
            eventName=event_data.get('eventName', ''),
            artists=event_data.get('artists', []),
            venue=venue_info,
            date=event_data.get('date', {}),
            extractionConfidence=event_data.get('extractionConfidence', 0.0)
        )
        
        print_step("📋 Event details for enrichment:")
        print_step(f"🎵 Event: {event_schema.eventName}", indent=1)
        print_step(f"🎤 Artists: {', '.join(event_schema.artists)}", indent=1)
        print_step(f"📍 Venue: {event_schema.venue.name}", indent=1)
        print_step(f"🏙️  Location: {event_schema.venue.locationDetails}", indent=1)
        
        print_step("🚀 Starting enrichment pipeline...", "PROGRESS")
        if force:
            print_step("⚡ FORCE MODE: Attempting enrichment regardless of credential issues", "WARNING", indent=1)
        
        start_time = time.perf_counter()
        
        # Run enrichment with a fake event doc ID
        fake_event_id = f"e2e_pipeline_{int(time.time())}"
        
        # Convert EventData schema to dict for the agent API
        event_dict = {
            "eventName": event_schema.eventName,
            "artists": event_schema.artists,
            "venue": {
                "name": event_schema.venue.name,
                "locationDetails": event_schema.venue.locationDetails,
                "address": event_schema.venue.address
            },
            "date": event_schema.date,
            "extractionConfidence": event_schema.extractionConfidence
        }
        
        # Call agent's enrichment function
        enrichment_response = await enrich_event(event_dict, fake_event_id)
        
        # Convert response to EnrichmentResult for compatibility
        from local_pulse.data.schemas import CachedVenue, CachedArtist
        enrichment_result = EnrichmentResult(
            event_id=fake_event_id,
            success=enrichment_response.get('success', False),
            error_message=enrichment_response.get('error'),
            enriched_venue=CachedVenue(**enrichment_response['enriched_venue']) if enrichment_response.get('enriched_venue') else None,
            enriched_artists=[CachedArtist(**artist) for artist in enrichment_response.get('enriched_artists', [])]
        )
        
        enrichment_time = time.perf_counter() - start_time
        
        if enrichment_result.success:
            print_step(f"Enrichment completed successfully in {enrichment_time:.2f}s!", "SUCCESS")
            
            # Show enrichment results
            if enrichment_result.enriched_venue:
                print_step("🏛️  Venue enrichment results:", "SUCCESS", indent=1)
                venue = enrichment_result.enriched_venue
                print_step(f"📍 Name: {venue.name}", indent=2)
                print_step(f"🏙️  City: {venue.city}", indent=2)
                print_step(f"📍 Address: {venue.address or 'N/A'}", indent=2)
                print_step(f"🗺️  Maps URL: {venue.googleMapsUrl or 'N/A'}", indent=2)
                print_step(f"✅ Status: {venue.enrichment_status.value}", indent=2)
            
            if enrichment_result.enriched_artists:
                print_step(f"🎤 Artist enrichment results ({len(enrichment_result.enriched_artists)} artists):", "SUCCESS", indent=1)
                for i, artist in enumerate(enrichment_result.enriched_artists, 1):
                    print_step(f"Artist {i}: {artist.name}", indent=2)
                    genres_str = ', '.join(artist.genres) if artist.genres else 'N/A'
                    print_step(f"🎵 Genres: {genres_str}", indent=3)
                    print_step(f"📱 Social: {artist.social_link or 'N/A'}", indent=3)
                    print_step(f"✅ Status: {artist.enrichment_status.value}", indent=3)
        else:
            print_step(f"Enrichment failed in {enrichment_time:.2f}s", "ERROR")
            print_step(f"Error: {enrichment_result.error_message}", "ERROR", indent=1)
        
        return enrichment_result
        
    except Exception as e:
        enrichment_time = time.perf_counter() - start_time if 'start_time' in locals() else 0
        print_step(f"Enrichment failed with exception after {enrichment_time:.2f}s: {str(e)}", "ERROR")
        
        if force:
            print_step("🔍 FORCE MODE: Detailed error analysis:", "ERROR", indent=1)
            
            # Check specific error types
            error_str = str(e).lower()
            if 'defaultcredentialserror' in str(type(e).__name__).lower() or 'gcp/localpulse' in error_str:
                print_step("💡 This is a GCP credentials issue", "ERROR", indent=2)
                print_step("   Missing or invalid Google Cloud service account key", indent=2)
                print_step("   The enrichment pipeline requires GCP Firestore for caching", indent=2)
                print_step("   Solution: Set up GCP credentials or run with --skip-enrichment", indent=2)
            elif 'credentials' in error_str or 'authentication' in error_str:
                print_step("💡 This appears to be a credentials/authentication issue", "ERROR", indent=2)
                print_step("   Check your GCP service account key and environment variables", indent=2)
            elif 'api' in error_str and 'key' in error_str:
                print_step("💡 This appears to be an API key issue", "ERROR", indent=2)
                print_step("   Verify TAVILY_API_KEY and OPENROUTER_API_KEY are set", indent=2)
            elif 'firestore' in error_str or 'cloud' in error_str:
                print_step("💡 This appears to be a GCP/Firestore issue", "ERROR", indent=2)
                print_step("   Check GCP project settings and Firestore setup", indent=2)
            elif 'network' in error_str or 'connection' in error_str:
                print_step("💡 This appears to be a network connectivity issue", "ERROR", indent=2)
            else:
                print_step("💡 Unknown error type - check full traceback below", "ERROR", indent=2)
            
            print_step("📋 Full traceback:", "ERROR", indent=1)
            for line in traceback.format_exc().split('\n'):
                if line.strip():
                    print_step(line, indent=2)
        else:
            print_step(f"Traceback: {traceback.format_exc()}", "ERROR", indent=1)
        
        return None


def save_verbose_results(
    analysis_results: Dict[str, Any], 
    enrichment_results: List[Optional[EnrichmentResult]], 
    image_path: str
):
    """Save results with verbose feedback."""
    print_section_header("Saving Results", "💾")
    
    try:
        # Create results directory
        results_dir = Path("e2e_pipeline_results")
        results_dir.mkdir(exist_ok=True)
        
        # Generate filename based on image
        image_name = Path(image_path).stem
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Prepare comprehensive results
        comprehensive_results = {
            "pipeline_info": {
                "pipeline_type": "end_to_end_with_enrichment",
                "timestamp": datetime.now().isoformat(),
                "image_path": image_path,
                "package_version": local_pulse.__version__
            },
            "analysis_results": analysis_results,
            "enrichment_results": []
        }
        
        # Add enrichment results
        for i, enrichment_result in enumerate(enrichment_results):
            if enrichment_result:
                comprehensive_results["enrichment_results"].append({
                    "event_index": i,
                    "success": enrichment_result.success,
                    "enriched_venue": enrichment_result.enriched_venue.model_dump(mode='json') if enrichment_result.enriched_venue else None,
                    "enriched_artists": [artist.model_dump(mode='json') for artist in enrichment_result.enriched_artists],
                    "error_message": enrichment_result.error_message
                })
            else:
                comprehensive_results["enrichment_results"].append({
                    "event_index": i,
                    "success": False,
                    "error_message": "Enrichment failed or skipped"
                })
        
        # Save comprehensive results
        results_file = results_dir / f"{image_name}_{timestamp}_e2e_pipeline.json"
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump(comprehensive_results, f, indent=2, ensure_ascii=False)
        
        file_size = format_file_size(os.path.getsize(results_file))
        print_step(f"Comprehensive results saved: {results_file.name} ({file_size})", "SUCCESS")
        
        # Also save individual analysis results for compatibility
        if analysis_results.get('success') and analysis_results.get('events'):
            parsed_events_dir = Path("parsed_events")
            parsed_events_dir.mkdir(exist_ok=True)
            
            individual_file = parsed_events_dir / f"{image_name}.json"
            individual_content = {
                "image_info": {
                    "filename": Path(image_path).name,
                    "filepath": image_path,
                    "processed_timestamp": datetime.now().isoformat()
                },
                "processing_status": {
                    "success": analysis_results['success'],
                    "processing_time_seconds": analysis_results['processing_time_seconds']
                },
                "events": analysis_results['events'],
                "metadata": analysis_results.get('metadata', {})
            }
            
            with open(individual_file, 'w', encoding='utf-8') as f:
                json.dump(individual_content, f, indent=2, ensure_ascii=False)
            
            print_step(f"Individual events saved: {individual_file.name}", "SUCCESS", indent=1)
        
    except Exception as e:
        print_step(f"Failed to save results: {str(e)}", "ERROR")


def print_final_summary(
    analysis_results: Dict[str, Any], 
    enrichment_results: List[Optional[EnrichmentResult]], 
    total_time: float
):
    """Print a comprehensive final summary."""
    print()
    colored_print("=" * 80, Colors.BRIGHT_CYAN, bold=True)
    colored_print("📊 END-TO-END PIPELINE SUMMARY", Colors.BRIGHT_MAGENTA, bold=True)
    colored_print("=" * 80, Colors.BRIGHT_CYAN, bold=True)
    
    # Analysis summary
    if analysis_results.get('success'):
        events_count = len(analysis_results.get('events', []))
        analysis_time = analysis_results.get('processing_time_seconds', 0)
        
        colored_print(f"✅ ANALYSIS: {events_count} events extracted in {analysis_time:.2f}s", Colors.BRIGHT_GREEN, bold=True)
        
        for i, event in enumerate(analysis_results.get('events', []), 1):
            colored_print(f"   🎵 Event {i}: {event.get('eventName', 'N/A')}", Colors.OKGREEN)
            colored_print(f"      🎤 Artists: {', '.join(event.get('artists', []))}", Colors.OKBLUE)
            colored_print(f"      📍 Venue: {event.get('venue', {}).get('name', 'N/A')}", Colors.OKBLUE)
    else:
        colored_print("❌ ANALYSIS: Failed", Colors.BRIGHT_RED, bold=True)
        colored_print(f"   Error: {analysis_results.get('error', 'Unknown')}", Colors.FAIL)
    
    # Enrichment summary
    successful_enrichments = sum(1 for r in enrichment_results if r and r.success)
    total_enrichments = len(enrichment_results)
    
    if total_enrichments > 0:
        colored_print(f"🔍 ENRICHMENT: {successful_enrichments}/{total_enrichments} successful", 
                     Colors.BRIGHT_GREEN if successful_enrichments > 0 else Colors.BRIGHT_RED, bold=True)
        
        for i, result in enumerate(enrichment_results):
            if result and result.success:
                venue_count = 1 if result.enriched_venue else 0
                artist_count = len(result.enriched_artists)
                colored_print(f"   ✅ Event {i+1}: {venue_count} venue + {artist_count} artists enriched", Colors.OKGREEN)
            else:
                colored_print(f"   ❌ Event {i+1}: Failed", Colors.FAIL)
    else:
        colored_print("🔍 ENRICHMENT: Skipped", Colors.WARNING, bold=True)
    
    # Performance summary
    colored_print(f"⏱️  TOTAL TIME: {total_time:.2f}s", Colors.BRIGHT_BLUE, bold=True)
    
    colored_print("=" * 80, Colors.BRIGHT_CYAN, bold=True)


async def main():
    """Main verbose pipeline function."""
    overall_start_time = time.perf_counter()
    
    try:
        # Parse arguments
        args = parse_arguments()
        
        # Setup verbose logging
        setup_verbose_logging()
        logger = get_logger()
        
        colored_print(f"📂 Input: {args.input}", Colors.BRIGHT_BLUE)
        
        # Validate environment
        if not validate_environment_verbose(args.input):
            colored_print("❌ Environment validation failed. Please fix the issues above.", Colors.BRIGHT_RED, bold=True)
            sys.exit(1)
        
        # Discover images
        print_section_header("Image Discovery", "📸")
        input_path_obj = Path(args.input)
        
        if input_path_obj.is_file():
            image_paths = [str(input_path_obj)]
            print_step(f"Processing single image: {input_path_obj.name}", "SUCCESS")
        else:
            image_paths = find_images_in_directory(input_path_obj, recursive=False)
            print_step(f"Found {len(image_paths)} images in directory", "SUCCESS")
            
        if not image_paths:
            print_step("No images found!", "ERROR")
            sys.exit(1)
        
        # For verbose demo, process only the first image (or single image)
        target_image = image_paths[0]
        print_step(f"Target image for full pipeline: {Path(target_image).name}", "SUCCESS")
        
        # Processing configuration
        config = {
            'confidence_threshold': 0.4,
            'max_tokens': 3000,
            'temperature': 0.1,
            'verbose': True
        }
        
        # Step 1: Analyze image
        analysis_results = await analyze_image_verbose(target_image, config)
        
        # Step 2: Enrich events (if analysis was successful and not skipped)
        enrichment_results = []
        
        if analysis_results.get('success') and not args.skip_enrichment:
            events = analysis_results.get('events', [])
            
            if not events:
                print_step("No events to enrich (analysis found no events)", "WARNING")
            elif args.force_enrichment:
                # Force enrichment mode - run regardless of credentials
                print_step(f"⚡ FORCE ENRICHMENT: Starting enrichment for {len(events)} events...", "PROGRESS")
                print_step("🔍 Running enrichment regardless of credential availability", "WARNING", indent=1)
                
                for i, event in enumerate(events):
                    enrichment_result = await enrich_event_verbose(event, i, force=True)
                    enrichment_results.append(enrichment_result)
                    
                    # Small delay between enrichments to be respectful to APIs
                    if i < len(events) - 1:
                        print_step("⏸️  Brief pause between enrichments...", indent=1)
                        await asyncio.sleep(2)
            elif os.getenv('TAVILY_API_KEY'):
                # Normal enrichment mode - only run with proper credentials
                print_step(f"🔍 Starting enrichment for {len(events)} events...", "PROGRESS")
                
                for i, event in enumerate(events):
                    enrichment_result = await enrich_event_verbose(event, i, force=False)
                    enrichment_results.append(enrichment_result)
                    
                    # Small delay between enrichments to be respectful to APIs
                    if i < len(events) - 1:
                        print_step("⏸️  Brief pause between enrichments...", indent=1)
                        await asyncio.sleep(2)
            else:
                print_step("Tavily API key not available - skipping enrichment", "WARNING")
                print_step("💡 Use --force-enrichment to attempt enrichment anyway", "WARNING", indent=1)
        else:
            if args.skip_enrichment:
                print_step("Enrichment skipped by user request", "WARNING")
            else:
                print_step("Enrichment skipped due to analysis failure", "WARNING")
        
        # Step 3: Save results
        save_verbose_results(analysis_results, enrichment_results, target_image)
        
        # Step 4: Print final summary
        total_time = time.perf_counter() - overall_start_time
        print_final_summary(analysis_results, enrichment_results, total_time)
        
        colored_print("🎉 End-to-end pipeline completed successfully!", Colors.BRIGHT_GREEN, bold=True)
        
    except KeyboardInterrupt:
        colored_print("🛑 Pipeline interrupted by user", Colors.WARNING, bold=True)
        sys.exit(130)
    except Exception as e:
        total_time = time.perf_counter() - overall_start_time
        colored_print(f"💥 Pipeline failed after {total_time:.2f}s: {str(e)}", Colors.BRIGHT_RED, bold=True)
        colored_print(f"Traceback: {traceback.format_exc()}", Colors.FAIL)
        sys.exit(1)


if __name__ == "__main__":
    # Run the end-to-end pipeline
    asyncio.run(main())
