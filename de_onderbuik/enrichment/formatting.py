"""
Enrichment Data Formatting Service - Structured Output Generation

Purpose:
    Formats enriched data into comprehensive, structured text output.
    Transforms enrichment data from multiple sources into readable,
    context-rich text suitable for downstream processing and display.

Critical Components:
    - ComprehensiveEnrichmentFormatter: Main formatting implementation
    - Provider-specific formatting for Spotify, KG, Places, Web data
    - Cost summary integration and reporting
    - Statistics generation and summary creation
    - Structured text output with clear sections

Navigation Guide:
    1. ComprehensiveEnrichmentFormatter.format_enrichment() for main formatting
    2. _format_spotify_section() for music metadata formatting
    3. _format_venue_section() for location and venue formatting
    4. _format_knowledge_graph_section() for entity information
    5. _format_summary_section() for statistics and cost reporting

Design Decisions:
    - Structured text output with clear section headers
    - Provider-specific formatting for optimal data presentation
    - Cost and statistics integration for transparency
    - Graceful handling of missing or incomplete data
    - Consistent formatting patterns across all sections
    - Human-readable output with technical metadata

Dependencies:
    - Used by: EnrichmentOrchestrator for final output generation
    - Depends on: enrichment contracts, cost calculator
    - External: None (pure formatting logic)

Example Usage:
    formatter = ComprehensiveEnrichmentFormatter()
    output = formatter.format_enrichment(text, entities, data, config)

Performance Notes:
    - Formatting time: <100ms for typical enrichment data
    - Memory usage: <5MB for large enrichment datasets
    - CPU intensive: O(n) where n is number of enrichment items
    - No external dependencies - pure data transformation
"""

import logging
from datetime import datetime
from typing import Any

from de_onderbuik.enrichment.contracts import (
    EnrichmentConfig,
    EnrichmentData,
    EntityData,
)
from de_onderbuik.utils.cost_calculator import get_global_cost_tracker

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# IMPLEMENTATION
# ============================================================================

class ComprehensiveEnrichmentFormatter:
    """
    Comprehensive enrichment data formatter.

    Formats enrichment data from all sources into structured,
    readable text with detailed sections and summaries.
    """

    def __init__(self):
        """Initialize the formatting service."""
        self.logger = logging.getLogger(__name__)

    def format_enrichment(
        self,
        original_text: str,
        entities: list[EntityData],
        enrichment_data: EnrichmentData,
        config: EnrichmentConfig
    ) -> str:
        """
        Format comprehensive enrichment results into structured text.

        @param original_text: Original input text
        @param entities: Extracted entities
        @param enrichment_data: All enrichment data
        @param config: Configuration used for enrichment
        @return: Formatted enrichment text with all sections
        """
        self.logger.info("Formatting comprehensive enrichment results")

        sections = []

        # Header
        sections.append("=== EVENT ENRICHMENT (MULTI-SOURCE STRATEGY) ===")
        sections.append(f"Processing Date: {datetime.now().isoformat()}")
        sections.append("")

        # Original text
        sections.append("=== ORIGINAL POSTER TEXT ===")
        sections.append(original_text)
        sections.append("")

        # Website content if available
        if enrichment_data.website_content:
            sections.extend(self._format_website_content_section(enrichment_data.website_content))

        # Location information
        if enrichment_data.location:
            sections.extend(self._format_location_section(enrichment_data.location))

        # Venue details from Places
        if enrichment_data.places:
            sections.extend(self._format_venue_section(enrichment_data.places))

        # Entity summary
        sections.extend(self._format_entities_section(entities))

        # Spotify music information
        if enrichment_data.spotify:
            sections.extend(self._format_spotify_section(enrichment_data.spotify))

        # Knowledge Graph information
        if enrichment_data.knowledge_graph:
            sections.extend(self._format_knowledge_graph_section(enrichment_data.knowledge_graph))

        # Web search information
        if enrichment_data.web_search:
            sections.extend(self._format_web_search_section(enrichment_data.web_search))

        # Social media information
        if enrichment_data.social_media:
            sections.extend(self._format_social_media_section(enrichment_data.social_media))

        # Summary and cost information
        sections.extend(self._format_summary_section(
            original_text, entities, enrichment_data, config
        ))

        return "\n".join(sections)

    def _format_website_content_section(self, website_data: dict[str, Any]) -> list[str]:
        """Format website content section with filtering information."""
        sections = []

        if website_data.get('content_extracted'):
            sections.append("=== WEBSITE CONTENT DISCOVERED ===")
            urls = website_data.get('urls_found', [])
            sections.append(f"URLs Found: {', '.join(urls)}")

            # Show both original and filtered content stats
            original_length = website_data.get('content_length', 0)
            filtered_content = website_data.get('filtered_content', '')
            filtered_length = len(filtered_content)

            if filtered_content:
                compression_ratio = filtered_length / original_length if original_length > 0 else 0
                sections.append(f"Original Content: {original_length} characters")
                sections.append(f"Filtered Content: {filtered_length} characters ({compression_ratio:.1%} retained)")

                # Show full filtered content (no truncation)
                if content_preview:
                    sections.append(f"Full Filtered Content ({filtered_length} characters):")
                    sections.append(filtered_content)
                    sections.append("")
            else:
                sections.append(f"Content Length: {original_length} characters")
                sections.append("Note: Content was filtered out due to noise (cookies, navigation, etc.)")

            sections.append("")

        return sections

    def _format_location_section(self, location_data: Any) -> list[str]:
        """Format location information section."""
        sections = []
        sections.append("=== LOCATION INFORMATION ===")

        if hasattr(location_data, '__dict__'):
            # LocationData object
            location_dict = location_data.__dict__
        else:
            # Dictionary
            location_dict = location_data

        for key, value in location_dict.items():
            if value and key != 'coordinates':
                sections.append(f"{key.capitalize()}: {value}")

        sections.append("")
        return sections

    def _format_venue_section(self, places_data: dict[str, Any]) -> list[str]:
        """Format venue details section."""
        sections = []
        sections.append("=== VENUE DETAILS ===")

        for search_term, data in places_data.items():
            top_place = data.get('top_result', {})
            if top_place:
                sections.append(f"**{search_term}**")
                sections.append(f"Name: {top_place.get('name', 'N/A')}")
                sections.append(f"Address: {top_place.get('address', 'N/A')}")

                rating = top_place.get('rating', 0)
                review_count = top_place.get('user_rating_count', 0)
                sections.append(f"Rating: {rating:.1f}/5.0 ({review_count} reviews)")

                # Add Google Maps URL if available
                google_maps_uri = top_place.get('google_maps_uri', '')
                if google_maps_uri:
                    sections.append(f"🔗 Google Maps: {google_maps_uri}")

                if top_place.get('website'):
                    sections.append(f"🌐 Website: {top_place['website']}")
                if top_place.get('phone_international'):
                    sections.append(f"📞 Phone: {top_place['phone_international']}")

                # Add embed URLs for location
                embed_urls = top_place.get('embed_urls', {})
                if embed_urls:
                    if embed_urls.get('google_maps_embed'):
                        sections.append(f"🗺️ Google Maps Embed: {embed_urls['google_maps_embed']}")
                    if embed_urls.get('google_directions_url'):
                        sections.append(f"🚗 Directions URL: {embed_urls['google_directions_url']}")
                    if embed_urls.get('google_search_url'):
                        sections.append(f"🔍 Search URL: {embed_urls['google_search_url']}")

                sections.append("")

        return sections

    def _format_entities_section(self, entities: list[EntityData]) -> list[str]:
        """Format extracted entities section."""
        sections = []
        sections.append("=== EXTRACTED ENTITIES BY TYPE ===")

        # Group entities by type
        entity_types = {}
        for entity in entities:
            entity_type = entity.entity_type
            if entity_type not in entity_types:
                entity_types[entity_type] = []
            entity_types[entity_type].append(entity.name)

        # Format by type
        for entity_type, names in entity_types.items():
            unique_names = list(set(names))  # Remove duplicates
            sections.append(f"{entity_type.upper()}S: {', '.join(unique_names)}")

        sections.append("")
        return sections

    def _format_spotify_section(self, spotify_data: dict[str, Any]) -> list[str]:
        """Format Spotify music information section."""
        sections = []
        sections.append("=== SPOTIFY MUSIC INFORMATION ===")

        for entity_name, data in spotify_data.items():
            summary = data.get('summary', {})
            detailed_info = data.get('detailed_info', {})

            sections.append(f"**{entity_name}**")
            sections.append(f"Spotify Artist: {summary.get('name', 'N/A')}")
            sections.append(f"Match Confidence: {data.get('match_confidence', 'N/A').title()}")
            sections.append(f"Popularity Score: {summary.get('popularity', 0)}/100")
            sections.append(f"Followers: {summary.get('followers', 0):,}")

            genres = summary.get('genres', [])
            if genres:
                sections.append(f"Genres: {', '.join(genres)}")

            sections.append(f"Top Track: {summary.get('top_track', 'N/A')}")
            sections.append(f"Total Albums: {summary.get('album_count', 0)}")

            # Add all available URLs and embed links
            if data.get('spotify_url'):
                sections.append(f"Spotify URL: {data['spotify_url']}")

            if data.get('spotify_embed_url'):
                sections.append(f"Spotify Embed URL: {data['spotify_embed_url']}")

            if data.get('spotify_uri'):
                sections.append(f"Spotify URI: {data['spotify_uri']}")

            # Add top 3 albums
            if detailed_info.get('albums') and detailed_info['albums'].get('items'):
                all_albums = detailed_info['albums']['items'][:3]  # Limit to top 3
                sections.append("Top Albums:")
                for album in all_albums:
                    album_info = f"  - {album.get('name', 'Unknown')} ({album.get('release_date', 'Unknown date')})"
                    if album.get('total_tracks'):
                        album_info += f" - {album['total_tracks']} tracks"

                    # Add embed URLs for albums
                    if album.get('embed_urls') and album['embed_urls'].get('spotify_embed'):
                        album_info += f" | Embed: {album['embed_urls']['spotify_embed']}"

                    sections.append(album_info)

            # Add top 3 tracks
            if detailed_info.get('top_tracks') and detailed_info['top_tracks'].get('tracks'):
                all_tracks = detailed_info['top_tracks']['tracks'][:3]  # Limit to top 3
                sections.append("Top Tracks:")
                for track in all_tracks:
                    track_info = f"  - {track.get('name', 'Unknown')} (Popularity: {track.get('popularity', 0)}/100)"
                    if track.get('album') and track['album'].get('name'):
                        track_info += f" from '{track['album']['name']}'"

                    # Add embed URLs for tracks
                    if track.get('embed_urls') and track['embed_urls'].get('spotify_embed'):
                        track_info += f" | Embed: {track['embed_urls']['spotify_embed']}"

                    sections.append(track_info)

            # Add related artists
            related_count = summary.get('related_artists_count', 0)
            if related_count > 0:
                sections.append(f"Related Artists: {related_count} similar artists found")
                if detailed_info.get('related_artists') and detailed_info['related_artists'].get('artists'):
                    related_names = [a.get('name', 'Unknown') for a in detailed_info['related_artists']['artists'][:3]]
                    if related_names:
                        sections.append(f"  Similar to: {', '.join(related_names)}")

            sections.append("")

        return sections

    def _format_knowledge_graph_section(self, kg_data: dict[str, Any]) -> list[str]:
        """Format Knowledge Graph information section."""
        sections = []
        sections.append("=== KNOWLEDGE GRAPH INFORMATION ===")

        for entity_name, data in kg_data.items():
            top_result = data.get('top_result', {})
            if top_result:
                sections.append(f"**{entity_name}**")
                sections.append(f"Description: {top_result.get('description', 'N/A')}")
                sections.append(f"Types: {', '.join(top_result.get('types', []))}")
                if top_result.get('url'):
                    sections.append(f"Official URL: {top_result['url']}")
                sections.append("")

        return sections

    def _format_web_search_section(self, web_data: dict[str, Any]) -> list[str]:
        """Format web search information section with enhanced crawl data."""
        sections = []
        sections.append("=== WEB SEARCH ENRICHMENT ===")

        for entity_name, data in web_data.items():
            sections.append(f"**{entity_name}**")

            # Check if this is enhanced crawl data or basic search
            method = data.get('method', 'unknown')
            sections.append(f"Method: {method.replace('_', ' ').title()}")

            # Display summary
            summary = data.get('summary', '')
            if summary:
                sections.append(f"Summary: {summary}")

            # Display crawled content if available (from intelligent crawl)
            crawled_content = data.get('crawled_content', '')
            if crawled_content:
                content_length = data.get('content_length', len(crawled_content))
                sections.append(f"Filtered Content ({content_length} chars):")

                # Show full crawled content (no truncation)
                sections.append(f"   {crawled_content}")

            # Display all search results (no truncation)
            search_results = data.get('search_results', {})
            if isinstance(search_results, dict) and search_results.get('search_results'):
                results_list = search_results['search_results']
                sections.append("All Source URLs:")
                for i, result in enumerate(results_list, 1):
                    sections.append(f"{i}. {result.get('title', 'N/A')}")
                    if result.get('url'):
                        sections.append(f"   URL: {result['url']}")
                    if result.get('content'):
                        content_preview = result.get('content', '')[:200]
                        if len(result.get('content', '')) > 200:
                            content_preview += "..."
                        sections.append(f"   Content: {content_preview}")

            # Display basic web results (fallback method)
            elif data.get('web_results', {}).get('search_results'):
                basic_results = data['web_results']['search_results']
                sections.append("Recent Information:")
                for i, result in enumerate(basic_results[:2], 1):
                    sections.append(f"{i}. {result.get('title', 'N/A')}")
                    if result.get('content'):
                        content_preview = result['content'][:150]
                        if len(result['content']) > 150:
                            content_preview += "..."
                        sections.append(f"   {content_preview}")

            sections.append("")

        return sections

    def _format_summary_section(
        self,
        original_text: str,
        entities: list[EntityData],
        enrichment_data: EnrichmentData,
        config: EnrichmentConfig
    ) -> list[str]:
        """Format enrichment summary section with statistics and costs."""
        sections = []
        sections.append("=== ENRICHMENT SUMMARY ===")

        # Basic statistics
        sections.append(f"Original Text Length: {len(original_text)} characters")
        sections.append(f"Total Entities Found: {len(entities)}")

        # Data source statistics
        website_data = enrichment_data.website_content or {}
        sections.append(f"URLs Discovered: {len(website_data.get('urls_found', []))}")
        sections.append(f"Website Content: {'Yes' if website_data.get('content_extracted') else 'No'}")
        sections.append(f"Location Identified: {'Yes' if enrichment_data.location else 'No'}")
        sections.append(f"Venue Details: {'Yes' if enrichment_data.places else 'No'}")
        sections.append(f"Spotify Music Data: {len(enrichment_data.spotify)} artists")
        sections.append(f"Knowledge Graph Results: {len(enrichment_data.knowledge_graph)} entities")
        sections.append(f"Web Search Results: {len(enrichment_data.web_search)} entities")
        sections.append("")

        # Cost breakdown
        sections.extend(self._format_cost_breakdown())

        return sections

    def _format_cost_breakdown(self) -> list[str]:
        """Format comprehensive cost breakdown section with model-level details."""
        sections = []
        sections.append("=== COST BREAKDOWN ===")

        try:
            cost_tracker = get_global_cost_tracker()
            cost_summary = cost_tracker.get_cost_summary()

            sections.append(f"Total Cost: ${cost_summary.total_cost:.6f}")
            sections.append(f"Total API Calls: {cost_summary.call_count}")
            sections.append("")

            # Provider-specific costs
            sections.append("Costs by Provider:")
            for provider_name, cost in cost_summary.costs_by_provider.items():
                calls = cost_summary.calls_by_provider.get(provider_name, 0)
                if calls > 0:
                    # Handle both string and enum provider names
                    if hasattr(provider_name, 'value'):
                        provider_display = provider_name.value.replace('_', ' ').title()
                    else:
                        provider_display = str(provider_name).replace('_', ' ').title()
                    avg_cost = cost / calls
                    sections.append(f"  {provider_display}: ${cost:.6f} ({calls} calls, avg ${avg_cost:.6f}/call)")

            # Model-level breakdown for OpenRouter
            if cost_summary.costs_by_model:
                sections.append("")
                sections.append("OpenRouter Model Details:")
                for model, cost in cost_summary.costs_by_model.items():
                    calls = cost_summary.calls_by_model.get(model, 0)
                    tokens = cost_summary.tokens_by_model.get(model, {'input': 0, 'output': 0})
                    
                    if calls > 0:
                        avg_cost = cost / calls
                        total_tokens = tokens['input'] + tokens['output']
                        cost_per_1k_tokens = (cost / total_tokens * 1000) if total_tokens > 0 else 0
                        
                        sections.append(f"  {model}:")
                        sections.append(f"    💰 Cost: ${cost:.6f} ({calls} calls, avg ${avg_cost:.6f}/call)")
                        sections.append(f"    🎯 Tokens: {tokens['input']:,} input + {tokens['output']:,} output = {total_tokens:,} total")
                        sections.append(f"    ⚡ Efficiency: ${cost_per_1k_tokens:.6f} per 1K tokens")

        except Exception as e:
            self.logger.warning(f"Failed to get cost breakdown: {e}")
            sections.append("Cost information unavailable")

        return sections

    def _format_social_media_section(self, social_data: dict[str, Any]) -> list[str]:
        """Format social media information section."""
        sections = []

        sections.append("=== SOCIAL MEDIA PRESENCE ===")

        # Count total entities with social media
        entities_with_social = len(social_data)
        sections.append(f"Entities with social media: {entities_with_social}")

        if entities_with_social == 0:
            sections.append("No social media profiles found.")
            return sections

        sections.append("")

        # Process each entity with social media
        for entity_name, entity_data in social_data.items():
            sections.append(f"📱 {entity_name.upper()}")

            platforms = entity_data.get('platforms', {})

            # Track found platforms for this entity
            found_platforms = []
            not_found_platforms = []

            for platform, info in platforms.items():
                if info.get('found'):
                    found_platforms.append(platform)
                    url = info.get('url', '')
                    handle = info.get('handle', '')

                    if url:
                        sections.append(f"  ✅ {platform.title()}: {url}")
                    elif handle:
                        sections.append(f"  ✅ {platform.title()}: @{handle}")
                    else:
                        sections.append(f"  ✅ {platform.title()}: Found")
                else:
                    not_found_platforms.append(platform)

            # Show platforms that weren't found
            if not_found_platforms:
                sections.append(f"  ❌ Not found: {', '.join([p.title() for p in not_found_platforms])}")

            # Show summary if available
            summary = entity_data.get('summary', '')
            if summary:
                sections.append(f"  📝 {summary}")

            sections.append("")

        return sections
