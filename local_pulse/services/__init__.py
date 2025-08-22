"""
Services Module for Local Pulse

Contains service-layer components organized by functionality:
- enrichment: Data enrichment pipeline services  
- analysis: Poster detection and multimodal analysis
- conversation: Conversational query handling and responses

@author: Local Pulse Team
@version: 3.0.0
"""

# Import main services for backward compatibility
from .enrichment import (
    EnhancedEnrichmentService,
    run_enhanced_enrichment_pipeline,
    get_cache_service
)
from .analysis import (
    detect_and_extract_posters,
    analyze_poster_complete
)
from .conversation import (
    generate_conversational_event_summary,
    parse_conversational_query,
    search_events_by_filters
)

# Import submodules for direct access (backward compatibility)
from . import conversation as conversational_responses
from . import conversation as event_search  

# Create module alias for query_parser
import sys
from .conversation import query_parser as _query_parser_module
sys.modules['local_pulse.services.query_parser'] = _query_parser_module

__all__ = [
    # Enrichment services
    'EnhancedEnrichmentService',
    'run_enhanced_enrichment_pipeline',
    'get_cache_service',
    # Analysis services  
    'detect_and_extract_posters',
    'analyze_poster_complete',
    # Conversation services
    'generate_conversational_event_summary',
    'parse_conversational_query', 
    'search_events_by_filters',
    # Module aliases for backward compatibility
    'query_parser',
    'conversational_responses',
    'event_search'
]
