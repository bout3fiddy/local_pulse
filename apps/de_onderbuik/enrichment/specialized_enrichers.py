"""
Specialized Enrichers - Domain-Specific Data Source Integration

Purpose:
    Provides a generic framework for integrating domain-specific data sources
    (e.g., Metal Archives for metal music, Jazz Discography for jazz, etc.)
    that can enhance main enrichment providers with specialized knowledge.

Architecture:
    - SpecializedEnricher: Abstract base class defining the protocol
    - Each enricher encapsulates domain-specific knowledge
    - Enrichers self-activate based on vision/context analysis
    - No hardcoded genre lists in main codebase

Design Decisions:
    - Protocol-based: Each enricher implements standard interface
    - Self-contained: Domain knowledge stays within enricher
    - Generic: Main code knows nothing about specific genres/domains
    - Pluggable: Easy to add new specialized enrichers
    - Graceful degradation: Works with or without specialized enrichers

Example Usage:
    # Create enrichers
    metal_enricher = MetalArchivesEnricher()
    
    # Each enricher decides if it's applicable
    if metal_enricher.is_applicable(vision_context) > 0.5:
        data = metal_enricher.enrich_entity("ORTEGA")
        hints = metal_enricher.get_search_hints("ORTEGA", data)
        # Use hints to improve Spotify search

Dependencies:
    - Used by: SpotifyEnrichmentProvider, other enrichment providers
    - Depends on: Domain-specific API clients/extractors
    - External: Metal Archives, Jazz Discography, etc.
"""

import logging
import re
from abc import ABC, abstractmethod
from typing import Optional, Dict, List, Any

logger = logging.getLogger(__name__)


# ============================================================================
# BASE CLASS
# ============================================================================

class SpecializedEnricher(ABC):
    """
    Abstract base class for domain-specific enrichers.
    
    Each enricher encapsulates knowledge about a specific domain
    (metal music, jazz, classical, etc.) and provides:
    1. Self-activation based on event context
    2. Entity enrichment from specialized databases
    3. Search hints for general-purpose enrichers
    
    @ivar name: Human-readable name of the enricher
    @ivar domain: Domain this enricher specializes in
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """
        Get enricher name.
        
        @return: Human-readable name (e.g., 'Metal Archives')
        @rtype: str
        """
        pass
    
    @property
    @abstractmethod
    def domain(self) -> str:
        """
        Get domain this enricher specializes in.
        
        @return: Domain name (e.g., 'metal', 'jazz', 'classical')
        @rtype: str
        """
        pass
    
    @abstractmethod
    def is_applicable(self, vision_context: Dict[str, Any]) -> float:
        """
        Determine if this enricher is applicable to the current event.
        
        Uses vision analysis to detect if event matches enricher's domain.
        Returns confidence score (0.0 = not applicable, 1.0 = perfect match).
        
        Implementation should analyze vision_context fields:
        - overall_theme: Event type and genre hints
        - visual_style: Aesthetic clues
        - atmosphere: Mood and tone
        
        @param vision_context: Vision analysis from poster
        @type vision_context: Dict[str, Any]
        @return: Confidence score (0.0 to 1.0)
        @rtype: float
        """
        pass
    
    @abstractmethod
    def enrich_entity(self, entity_name: str) -> Optional[Dict[str, Any]]:
        """
        Enrich a single entity using specialized database.
        
        Queries domain-specific database and returns enriched data.
        Returns None if entity not found in database.
        
        @param entity_name: Name of entity to enrich
        @type entity_name: str
        @return: Enriched data or None if not found
        @rtype: Optional[Dict[str, Any]]
        """
        pass
    
    @abstractmethod
    def get_search_hints(
        self, 
        entity_name: str, 
        enriched_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Provide search hints for general-purpose enrichers.
        
        Extracts searchable keywords from specialized database result
        to help other enrichers (Spotify, Google) find correct matches.
        
        Should return dict with:
        - genre_keywords: List[str] - Genre keywords for search
        - country: str - Geographic context
        - source_confidence: float - Confidence in the data
        - full_genre: str - Full genre string for validation
        
        @param entity_name: Name of entity
        @type entity_name: str
        @param enriched_data: Data returned by enrich_entity()
        @type enriched_data: Dict[str, Any]
        @return: Search hints dictionary
        @rtype: Dict[str, Any]
        """
        pass


# ============================================================================
# METAL ARCHIVES ENRICHER
# ============================================================================

class MetalArchivesEnricher(SpecializedEnricher):
    """
    Metal Archives enricher for metal music events.
    
    Uses Encyclopaedia Metallum database to:
    - Validate band exists in metal database
    - Get precise genre classification
    - Provide search hints for Spotify
    
    Activation:
        Detects metal events by analyzing vision context for indicators
        of heavy/extreme music (dark visuals, aggressive typography, etc.)
    """
    
    def __init__(self, extractor: Optional['MetalArchivesExtractor'] = None):
        """
        Initialize Metal Archives enricher.
        
        @param extractor: Metal Archives API client (creates one if None)
        @type extractor: Optional[MetalArchivesExtractor]
        """
        if extractor is None:
            from apps.de_onderbuik.extractors.metal_archives_extractor import MetalArchivesExtractor
            extractor = MetalArchivesExtractor()
        
        self.extractor = extractor
        self.logger = logging.getLogger(f"{__name__}.MetalArchivesEnricher")
    
    @property
    def name(self) -> str:
        """Get enricher name."""
        return "Metal Archives"
    
    @property
    def domain(self) -> str:
        """Get domain."""
        return "metal"
    
    def is_applicable(self, vision_context: Dict[str, Any]) -> float:
        """
        Determine if this is a metal event.
        
        Analyzes vision context for metal/heavy music indicators.
        Domain knowledge (keywords) stays within this enricher.
        
        @param vision_context: Vision analysis from poster
        @type vision_context: Dict[str, Any]
        @return: Confidence score (0.0 to 1.0)
        @rtype: float
        """
        theme = vision_context.get('overall_theme', '').lower()
        style = vision_context.get('visual_style', '').lower()
        atmosphere = vision_context.get('atmosphere', '').lower()
        
        combined_text = f"{theme} {style} {atmosphere}"
        
        # Domain-specific indicators (encapsulated within enricher)
        metal_indicators = [
            # Genre keywords
            'metal', 'heavy', 'doom', 'black', 'death', 'thrash', 'sludge',
            'grindcore', 'hardcore', 'metalcore', 'deathcore',
            # Aesthetic indicators
            'brutal', 'aggressive', 'dark', 'extreme', 'distorted', 
            'harsh', 'intense', 'raw', 'crushing', 'grinding'
        ]
        
        # Count matches
        matches = sum(1 for indicator in metal_indicators if indicator in combined_text)
        
        # Calculate confidence (need at least 3 indicators for high confidence)
        confidence = min(matches / 3.0, 1.0)
        
        self.logger.debug(
            f"Metal event detection: {matches} indicators found, "
            f"confidence={confidence:.2f}"
        )
        
        return confidence
    
    def enrich_entity(self, entity_name: str) -> Optional[Dict[str, Any]]:
        """
        Query Metal Archives for band information.
        
        @param entity_name: Band name to search for
        @type entity_name: str
        @return: Band data from Metal Archives or None
        @rtype: Optional[Dict[str, Any]]
        """
        try:
            result = self.extractor.search_band(entity_name)
            
            if not result:
                return None
            
            # Add metadata
            result['source'] = 'metal_archives'
            result['confidence'] = 0.9  # High confidence - it's in the database
            
            return result
            
        except Exception as e:
            self.logger.warning(f"Metal Archives enrichment failed for '{entity_name}': {e}")
            return None
    
    def get_search_hints(
        self, 
        entity_name: str, 
        enriched_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Extract search hints from Metal Archives genre classification.
        
        Dynamically extracts genre keywords without hardcoding.
        
        Examples:
        - "Doom/Sludge Metal" → ['doom', 'sludge']
        - "Black Metal" → ['black']
        - "Technical Death Metal" → ['death', 'technical']
        
        @param entity_name: Band name
        @type entity_name: str
        @param enriched_data: Data from enrich_entity()
        @type enriched_data: Dict[str, Any]
        @return: Search hints for Spotify/other enrichers
        @rtype: Dict[str, Any]
        """
        genre_text = enriched_data.get('genre', '')
        
        # Extract keywords dynamically from genre string
        # Split on common separators: /, -, comma, space
        genre_words = re.split(r'[/\-,\s]+', genre_text)
        
        # Filter to meaningful keywords (length > 3, exclude "metal")
        keywords = [
            word.lower().strip()
            for word in genre_words
            if len(word.strip()) > 3 and word.lower().strip() != 'metal'
        ]
        
        # Remove empty strings
        keywords = [k for k in keywords if k]
        
        return {
            'genre_keywords': keywords[:2],  # Top 2 most specific keywords
            'country': enriched_data.get('country'),
            'source_confidence': enriched_data.get('confidence', 0.9),
            'full_genre': genre_text,
            'source': 'metal_archives'
        }


