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
from typing import List, Dict, Any
from datetime import datetime

from de_onderbuik.enrichment.contracts import (
    EnrichmentFormatter, EntityData, EnrichmentData, EnrichmentConfig
)
from de_onderbuik.utils.cost_calculator import get_global_cost_tracker, format_cost_summary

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
        entities: List[EntityData],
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
        
        # Summary and cost information
        sections.extend(self._format_summary_section(
            original_text, entities, enrichment_data, config
        ))
        
        return "\n".join(sections)
    
    def _format_website_content_section(self, website_data: Dict[str, Any]) -> List[str]:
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
                
                # Show preview of filtered content (not raw)
                content_preview = filtered_content[:500]
                if content_preview:
                    sections.append(f"Filtered Preview: {content_preview}...")
                    if len(filtered_content) > 500:
                        sections.append("[Content truncated for display]")
            else:
                sections.append(f"Content Length: {original_length} characters")
                sections.append("Note: Content was filtered out due to noise (cookies, navigation, etc.)")
            
            sections.append("")
        
        return sections
    
    def _format_location_section(self, location_data: Any) -> List[str]:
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
    
    def _format_venue_section(self, places_data: Dict[str, Any]) -> List[str]:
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
                
                if top_place.get('website'):
                    sections.append(f"Website: {top_place['website']}")
                if top_place.get('phone_international'):
                    sections.append(f"Phone: {top_place['phone_international']}")
                
                sections.append("")
        
        return sections
    
    def _format_entities_section(self, entities: List[EntityData]) -> List[str]:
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
    
    def _format_spotify_section(self, spotify_data: Dict[str, Any]) -> List[str]:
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
            
            if data.get('spotify_url'):
                sections.append(f"Spotify URL: {data['spotify_url']}")
            
            # Add recent albums
            if detailed_info.get('albums') and detailed_info['albums'].get('items'):
                top_albums = detailed_info['albums']['items'][:3]
                sections.append("Recent Albums:")
                for album in top_albums:
                    album_info = f"  - {album.get('name', 'Unknown')} ({album.get('release_date', 'Unknown date')})"
                    if album.get('total_tracks'):
                        album_info += f" - {album['total_tracks']} tracks"
                    sections.append(album_info)
            
            # Add top tracks
            if detailed_info.get('top_tracks') and detailed_info['top_tracks'].get('tracks'):
                top_tracks = detailed_info['top_tracks']['tracks'][:3]
                sections.append("Top Tracks:")
                for track in top_tracks:
                    track_info = f"  - {track.get('name', 'Unknown')} (Popularity: {track.get('popularity', 0)}/100)"
                    if track.get('album') and track['album'].get('name'):
                        track_info += f" from '{track['album']['name']}'"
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
    
    def _format_knowledge_graph_section(self, kg_data: Dict[str, Any]) -> List[str]:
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
    
    def _format_web_search_section(self, web_data: Dict[str, Any]) -> List[str]:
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
                
                # Show preview of filtered content
                content_preview = crawled_content[:300]
                if len(crawled_content) > 300:
                    content_preview += "..."
                sections.append(f"   {content_preview}")
            
            # Display search results (for both methods)
            search_results = data.get('search_results', {})
            if isinstance(search_results, dict) and search_results.get('search_results'):
                results_list = search_results['search_results']
                sections.append("Source URLs:")
                for i, result in enumerate(results_list[:2], 1):
                    sections.append(f"{i}. {result.get('title', 'N/A')}")
                    if result.get('url'):
                        sections.append(f"   URL: {result['url']}")
            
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
        entities: List[EntityData],
        enrichment_data: EnrichmentData,
        config: EnrichmentConfig
    ) -> List[str]:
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
    
    def _format_cost_breakdown(self) -> List[str]:
        """Format cost breakdown section."""
        sections = []
        sections.append("=== COST BREAKDOWN ===")
        
        try:
            cost_tracker = get_global_cost_tracker()
            cost_summary = cost_tracker.get_cost_summary()
            
            sections.append(f"Total Cost: ${cost_summary.total_cost:.6f}")
            sections.append(f"Total API Calls: {cost_summary.call_count}")
            
            # Provider-specific costs
            for provider_name, cost in cost_summary.costs_by_provider.items():
                calls = cost_summary.calls_by_provider.get(provider_name, 0)
                if calls > 0:
                    # Handle both string and enum provider names
                    if hasattr(provider_name, 'value'):
                        provider_display = provider_name.value.replace('_', ' ').title()
                    else:
                        provider_display = str(provider_name).replace('_', ' ').title()
                    sections.append(f"{provider_display}: ${cost:.6f} ({calls} calls)")
            
        except Exception as e:
            self.logger.warning(f"Failed to get cost breakdown: {e}")
            sections.append("Cost information unavailable")
        
        return sections
