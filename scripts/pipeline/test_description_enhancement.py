#!/usr/bin/env python3
"""
Test Description Enhancement - MAK-32

Purpose:
    Test the new description enhancer with sample enrichment data
    to verify it generates rich, comprehensive event descriptions.
"""
import sys
import logging

# Add project root to path
sys.path.insert(0, '/Users/swadhinnanda/Projects/git/local_pulse')

# Load secrets from .env
from apps.enrichment_worker.secrets import load_all_secrets
load_all_secrets()

from apps.de_onderbuik.enrichment.description_enhancer import EventDescriptionEnhancer

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_with_full_enrichment():
    """
    Test with rich enrichment data (performers + venue + website content).
    
    @rtype: None
    """
    print("\n" + "="*100)
    print("TEST 1: Full Enrichment (Performers + Venue + Website Content)")
    print("="*100 + "\n")
    
    event = {
        'title': 'LOOSE ENDS Festival Presents: Underground Punk Night',
        'description': 'Concert featuring The Grasping Straws with local support from OPDESTIP.'
    }
    
    enriched_entities = [
        {
            'name': 'The Grasping Straws',
            'entity_type': 'Band',
            'is_relevant': True,
            'description': 'NYC-based indie rock band known for psychedelic and alternative sound. Active since 2013, they blend experimental rock with DIY ethos.',
            'spotify': {
                'genres': ['indie rock', 'psychedelic', 'alternative'],
                'popularity': 45,
                'followers': 12500
            }
        },
        {
            'name': 'OPDESTIP',
            'entity_type': 'Band',
            'is_relevant': True,
            'description': 'Local Utrecht alternative band emerging from the underground scene with raw, energetic performances.',
            'spotify': {
                'genres': ['alternative', 'punk'],
                'popularity': 25
            }
        },
        {
            'name': 'Klein Berlijn',
            'entity_type': 'Venue',
            'is_relevant': True,
            'description': 'Legendary DIY venue and creative hub in Utrecht known for underground music, art exhibitions, and community events.',
            'google_places': {
                'formatted_address': 'Helling 22, 3523 CC Utrecht, Netherlands',
                'rating': 4.3,
                'types': ['music_venue', 'bar', 'cultural_center']
            }
        }
    ]
    
    vision_context = {
        'event_type': 'music',
        'genre_hints': ['punk', 'alternative', 'indie'],
        'atmosphere_tags': ['underground', 'DIY', 'energetic', 'raw'],
        'audience_tags': ['alternative_music_fans', 'punk_community', 'young_adults']
    }
    
    poster_text = "LOOSE ENDS FESTIVAL PRESENTS\nTHE GRASPING STRAWS (NYC)\nOPDESTIP\nKLEIN BERLIJN\n21:00 - LATE\n€8 PRESALE / €10 DOOR"
    
    website_content = "LOOSE ENDS is Utrecht's premier underground music festival, showcasing experimental punk, hardcore, and alternative bands since 2015. This edition brings NYC's The Grasping Straws on their European tour."
    
    enhancer = EventDescriptionEnhancer()
    
    enhanced_desc = enhancer.enhance_description(
        event=event,
        enriched_entities=enriched_entities,
        vision_context=vision_context,
        poster_text=poster_text,
        website_content=website_content
    )
    
    print(f"ORIGINAL: {event['description']}")
    print(f"\n{'─'*100}\n")
    print(f"ENHANCED:\n{enhanced_desc}")
    print(f"\n{'─'*100}\n")
    print(f"Length: {len(enhanced_desc)} characters")
    print(f"Word count: {len(enhanced_desc.split())} words")


def test_with_minimal_enrichment():
    """
    Test with minimal enrichment (only vision context, no entity enrichment).
    
    @rtype: None
    """
    print("\n\n" + "="*100)
    print("TEST 2: Minimal Enrichment (No Entities, Only Vision Context)")
    print("="*100 + "\n")
    
    event = {
        'title': 'Warming Up Festival',
        'description': 'Festival where art and climate meet.'
    }
    
    enriched_entities = []  # No enriched entities
    
    vision_context = {
        'event_type': 'art',
        'genre_hints': [],
        'atmosphere_tags': ['activist', 'creative', 'environmental'],
        'audience_tags': ['artists', 'climate_activists', 'students'],
        'art_style_tags': ['contemporary', 'illustration', 'political_art']
    }
    
    poster_text = "WARMING UP FESTIVAL\nART & CLIMATE\nSTADSSCHOUWBURG UTRECHT\nSEPTEMBER 28-29\nFREE ENTRY"
    
    website_content = ""  # No website content
    
    enhancer = EventDescriptionEnhancer()
    
    enhanced_desc = enhancer.enhance_description(
        event=event,
        enriched_entities=enriched_entities,
        vision_context=vision_context,
        poster_text=poster_text,
        website_content=website_content
    )
    
    print(f"ORIGINAL: {event['description']}")
    print(f"\n{'─'*100}\n")
    print(f"ENHANCED:\n{enhanced_desc}")
    print(f"\n{'─'*100}\n")
    print(f"Length: {len(enhanced_desc)} characters")
    print(f"Word count: {len(enhanced_desc.split())} words")


def test_with_partial_enrichment():
    """
    Test with partial enrichment (venue only, no performers).
    
    @rtype: None
    """
    print("\n\n" + "="*100)
    print("TEST 3: Partial Enrichment (Venue Only, No Performers)")
    print("="*100 + "\n")
    
    event = {
        'title': 'Illustratiemarkt Utrecht',
        'description': 'A market event featuring multiple illustration artists.'
    }
    
    enriched_entities = [
        {
            'name': 'Vogelfrei',
            'entity_type': 'Venue',
            'is_relevant': True,
            'description': 'Independent cultural space in Utrecht hosting artist markets, exhibitions, and community events.',
            'google_places': {
                'formatted_address': 'Nijverheidsweg 6, 3534 PM Utrecht, Netherlands',
                'rating': 4.5,
                'types': ['art_gallery', 'event_space', 'cultural_center']
            }
        }
    ]
    
    vision_context = {
        'event_type': 'art',
        'genre_hints': [],
        'atmosphere_tags': ['creative', 'vibrant', 'community'],
        'audience_tags': ['art_lovers', 'families', 'collectors'],
        'art_style_tags': ['illustration', 'contemporary', 'visual_art']
    }
    
    poster_text = "ILLUSTRATIEMARKT\nORGANIZED BY BOB MOLLEMA & VOGELFREI\nSUNDAY SEPTEMBER 28\n11:00 - 17:00\nNIJVERHEIDSWEG 6 UTRECHT"
    
    website_content = "A visual eruption in Utrecht! The Illustratiemarkt brings together diverse visual artists from Netherlands and Belgium to showcase and sell their work."
    
    enhancer = EventDescriptionEnhancer()
    
    enhanced_desc = enhancer.enhance_description(
        event=event,
        enriched_entities=enriched_entities,
        vision_context=vision_context,
        poster_text=poster_text,
        website_content=website_content
    )
    
    print(f"ORIGINAL: {event['description']}")
    print(f"\n{'─'*100}\n")
    print(f"ENHANCED:\n{enhanced_desc}")
    print(f"\n{'─'*100}\n")
    print(f"Length: {len(enhanced_desc)} characters")
    print(f"Word count: {len(enhanced_desc.split())} words")


if __name__ == '__main__':
    try:
        logger.info("Starting description enhancement tests...")
        
        test_with_full_enrichment()
        test_with_minimal_enrichment()
        test_with_partial_enrichment()
        
        print("\n\n" + "="*100)
        print("✅ ALL TESTS COMPLETE")
        print("="*100 + "\n")
        
    except Exception as e:
        logger.error(f"❌ Test failed: {e}", exc_info=True)
        sys.exit(1)

