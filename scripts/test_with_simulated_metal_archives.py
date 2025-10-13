#!/usr/bin/env python3
"""
Test with Simulated Metal Archives Data

Since Metal Archives blocks automated requests, this test simulates
what WOULD happen if the API worked by manually providing the data.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
from difflib import SequenceMatcher

print("=" * 80)
print("SIMULATED METAL ARCHIVES ENRICHMENT TEST")
print("=" * 80)

# Simulated Metal Archives data (what we would get if API worked)
METAL_ARCHIVES_DATA = {
    'ORTEGA': {
        'name': 'Ortega',
        'genre': 'Doom/Sludge Metal',
        'country': 'Netherlands',
        'band_id': '3540307821'
    },
    'FARER': {
        'name': 'Farer', 
        'genre': 'Doom Metal',
        'country': 'Netherlands',
        'band_id': 'unknown'  # Not confirmed in Metal Archives yet
    }
}

def extract_genre_keywords(genre_text):
    """Extract keywords from Metal Archives genre."""
    import re
    words = re.split(r'[/\-,\s]+', genre_text)
    keywords = [
        word.lower().strip()
        for word in words
        if len(word.strip()) > 3 and word.lower().strip() != 'metal'
    ]
    return [k for k in keywords if k]

def score_candidate(entity_name, artist, genre_keywords):
    """Score a Spotify candidate."""
    # Name similarity
    similarity = SequenceMatcher(
        None,
        entity_name.lower(),
        artist.get('name', '').lower()
    ).ratio()
    
    # Genre bonus
    artist_genres_str = ' '.join(artist.get('genres', [])).lower()
    genre_bonus = 0.0
    
    if artist_genres_str and genre_keywords:
        matches = sum(
            1 for keyword in genre_keywords
            if keyword.lower() in artist_genres_str
        )
        genre_bonus = 0.3 if matches >= 2 else (0.2 if matches == 1 else 0.0)
    
    # Popularity bonus (tiny)
    popularity_bonus = min(artist.get('popularity', 0) / 1000, 0.1)
    
    return similarity, genre_bonus, popularity_bonus, similarity + genre_bonus + popularity_bonus

def test_entity(entity_name, spotify):
    """Test enrichment for one entity."""
    print(f"\n{'=' * 80}")
    print(f"Entity: {entity_name}")
    print("=" * 80)
    
    # Get Metal Archives data
    ma_data = METAL_ARCHIVES_DATA.get(entity_name)
    if not ma_data:
        print("  ✗ Not in Metal Archives (simulated)")
        return None
    
    print(f"\n1. Metal Archives Data (simulated):")
    print(f"   Name: {ma_data['name']}")
    print(f"   Genre: {ma_data['genre']}")
    print(f"   Country: {ma_data['country']}")
    
    # Extract genre keywords
    genre_keywords = extract_genre_keywords(ma_data['genre'])
    print(f"\n2. Extracted Genre Keywords: {genre_keywords}")
    
    # Build Spotify query
    query = f"{entity_name} {' '.join(genre_keywords[:2])}"
    print(f"\n3. Spotify Query: '{query}'")
    
    # Search Spotify
    print(f"\n4. Searching Spotify...")
    results = spotify.search_artists(query=query, limit=10, market='US')
    
    if not results:
        print("   ✗ No results")
        return None
    
    print(f"   Found {len(results)} candidates")
    
    # Score all candidates
    print(f"\n5. Scoring Candidates:")
    print("   " + "-" * 76)
    print(f"   {'Artist':<30} {'Sim':>4} {'Genre':>5} {'Pop':>4} {'Total':>5} {'Spotify Genres'}")
    print("   " + "-" * 76)
    
    scored = []
    for artist in results:
        sim, genre, pop, total = score_candidate(entity_name, artist, genre_keywords)
        scored.append((total, artist, sim, genre, pop))
        
        genres_display = ', '.join(artist.get('genres', [])[:3])
        if len(genres_display) > 40:
            genres_display = genres_display[:37] + '...'
        
        print(f"   {artist.get('name', 'Unknown'):<30} {sim:>4.2f} {genre:>5.2f} {pop:>4.2f} {total:>5.2f} {genres_display}")
    
    # Sort and select best
    scored.sort(reverse=True, key=lambda x: x[0])
    best_score, best_artist, best_sim, best_genre, best_pop = scored[0]
    
    print("   " + "-" * 76)
    
    if best_score >= 0.6:
        print(f"\n6. ✅ SELECTED: {best_artist.get('name')}")
        print(f"   Score: {best_score:.2f} (threshold: 0.6)")
        print(f"   Spotify: {best_artist.get('external_urls', {}).get('spotify', 'N/A')}")
        print(f"   Genres: {', '.join(best_artist.get('genres', []))}")
        
        # Validate correctness
        has_metal = any('metal' in g.lower() for g in best_artist.get('genres', []))
        has_specific_genre = any(
            kw in ' '.join(best_artist.get('genres', [])).lower()
            for kw in genre_keywords
        )
        
        print(f"\n   Validation:")
        print(f"   - Has metal genre: {has_metal}")
        print(f"   - Matches MA subgenre: {has_specific_genre}")
        
        if has_specific_genre:
            print(f"   ✓✓ CORRECT MATCH!")
        elif has_metal:
            print(f"   ✓ Plausible match (metal but different subgenre)")
        else:
            print(f"   ✗ WRONG (not a metal band)")
        
        return best_artist
    else:
        print(f"\n6. ✗ NO GOOD MATCH (best score: {best_score:.2f} < 0.6)")
        return None

# Run tests
spotify = SpotifyExtractor()

ortega_result = test_entity('ORTEGA', spotify)
farer_result = test_entity('FARER', spotify)

print("\n" + "=" * 80)
print("FINAL SUMMARY")
print("=" * 80)

print("\nWith Metal Archives integration:")
print(f"  ORTEGA: {'✅ Correct' if ortega_result and any('metal' in g.lower() for g in ortega_result.get('genres', [])) else '❌ Wrong or not found'}")
print(f"  FARER:  {'✅ Correct' if farer_result and any('metal' in g.lower() for g in farer_result.get('genres', [])) else '❌ Wrong or not found'}")

print("\nWithout Metal Archives (current system):")
print("  ORTEGA: ❌ Egyptian hip-hop artist")
print("  FARER:  ❌ Watch brand + Colombian reggaeton")

print("\n🎯 Conclusion: Genre hints from Metal Archives are CRITICAL!")

