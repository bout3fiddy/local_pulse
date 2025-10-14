#!/usr/bin/env python3
"""
Test Vision Keywords Strategy (No Metal Archives Needed)

Tests if extracting keywords from vision analysis is enough to find
correct results without specialized databases.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from dotenv import load_dotenv
load_dotenv()

import json
from collections import Counter

print("=" * 80)
print("VISION KEYWORDS STRATEGY TEST (No Metal Archives)")
print("=" * 80)

# Load the actual enriched data to get vision analysis
with open('outputs/gcp_enriched_25entities_20251013_223817.json') as f:
    data = json.load(f)

vision_context = data['vision_analysis']
event_location = data['events'][0]['location']

print("\nVision Analysis from DB's Collectief poster:")
print("-" * 80)
print(f"Theme: {vision_context['overall_theme']}")
print(f"Style: {vision_context['visual_style']}")
print(f"Atmosphere: {vision_context['atmosphere']}")
print(f"Location: {event_location}")

# Language-agnostic keyword extraction
def extract_vision_keywords(vision_context, max_keywords=3):
    """
    Extract keywords from vision analysis - LANGUAGE AGNOSTIC!
    No stopwords, just word length and frequency.
    """
    combined = f"{vision_context.get('overall_theme', '')} {vision_context.get('visual_style', '')} {vision_context.get('atmosphere', '')}"
    
    # Split and filter by length (meaningful words are usually ≥ 5 chars)
    words = [w.strip('.,;:!?').lower() for w in combined.split()]
    meaningful = [w for w in words if len(w) >= 5]
    
    # Count frequency
    freq = Counter(meaningful)
    
    # Return top N most frequent
    return [word for word, count in freq.most_common(max_keywords)]

keywords = extract_vision_keywords(vision_context, max_keywords=3)
print(f"\nExtracted keywords (language-agnostic): {keywords}")

# Build queries for ORTEGA and FARER
def build_query(entity_name, entity_type, location, keywords):
    """Build context-aware query."""
    parts = [entity_name, entity_type.lower(), location]
    parts.extend(keywords[:2])  # Add top 2 keywords
    return " ".join(parts)

print("\n" + "=" * 80)
print("TESTING QUERIES")
print("=" * 80)

test_entities = [
    {'name': 'ORTEGA', 'type': 'Musician'},
    {'name': 'FARER', 'type': 'Musician'}
]

# Test with Google search (not CSE, just to see results)
from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
spotify = SpotifyExtractor()

for entity in test_entities:
    print(f"\n{'=' * 80}")
    print(f"Entity: {entity['name']}")
    print("=" * 80)
    
    # Current query (no vision keywords)
    current_query = f"{entity['name']} {entity['type'].lower()} Utrecht music"
    print(f"\n1. Current Query (no vision keywords):")
    print(f"   \"{current_query}\"")
    
    # New query (with vision keywords)
    new_query = build_query(entity['name'], entity['type'], 'Utrecht', keywords)
    print(f"\n2. New Query (with vision keywords):")
    print(f"   \"{new_query}\"")
    print(f"   Added: {keywords[:2]}")
    
    # Test with Spotify to see if it helps
    print(f"\n3. Spotify Search Results:")
    print("   " + "-" * 76)
    
    # Try both queries
    for label, query in [("Current", current_query), ("With Keywords", new_query)]:
        print(f"\n   {label} query: \"{query}\"")
        results = spotify.search_artists(query=query, limit=3, market='US')
        
        if results:
            for i, artist in enumerate(results, 1):
                print(f"   {i}. {artist.get('name', 'Unknown')}")
                print(f"      Genres: {', '.join(artist.get('genres', [])[:3]) or 'None'}")
                print(f"      Pop: {artist.get('popularity', 0)}")
        else:
            print("   No results")

print("\n" + "=" * 80)
print("ANALYSIS")
print("=" * 80)

print(f"""
Vision keywords extracted: {keywords}

For ORTEGA:
  Current: "ORTEGA musician Utrecht music"
  New:     "ORTEGA musician Utrecht music {keywords[0]}"
  
  Does adding "{keywords[0]}" help?
  - If it helps filter non-music results → YES
  - If it finds metal band → PERFECT
  - If no change → Need better keywords

For FARER:
  Current: "FARER musician Utrecht music"  
  New:     "FARER musician Utrecht music {keywords[0]}"
  
  Does adding "{keywords[0]}" help?
  - If it filters watch brands → YES
  - If it finds doom metal band → PERFECT
  - If still wrong → FARER too obscure for any query

Key Question:
  Are the vision keywords ("music", "festival", "{keywords[0]}") specific enough
  to disambiguate metal bands from watch/food brands?
  
  Let's see from the results above!
""")

