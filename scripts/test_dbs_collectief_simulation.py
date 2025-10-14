#!/usr/bin/env python3
"""
Local End-to-End Test: DB's Collectief Poster Simulation

Simulates what would happen with the DB's Collectief poster locally
to verify vision-generated queries work BEFORE any production deployment.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from dotenv import load_dotenv
load_dotenv()

import json
from difflib import SequenceMatcher

print("=" * 80)
print("LOCAL END-TO-END TEST: DB's Collectief Simulation")
print("=" * 80)
print()

# Simulate what vision model would see for DB's Collectief poster
SIMULATED_VISION_INPUT = {
    'poster_text': """DB'S COLLECTIEF
30 & 31 AUGUSTUS
TERZIJ DE HORDE
LIJKSCHOUWER
DODENTOCHT
TER ZIELE
ORTEGA
FARER
ONTAARD
BRIQUEVILLE
SILVER KNIFE
NOCTAMBULIST""",
    
    'visual_style': 'Dark, high-contrast, aggressive typography, black and white',
    'event_type': 'Music festival with multiple bands'
}

print("Simulated Input (what vision model sees):")
print("-" * 80)
print(f"Bands on poster: TERZIJ DE HORDE, LIJKSCHOUWER, ORTEGA, FARER, etc.")
print(f"Visual style: {SIMULATED_VISION_INPUT['visual_style']}")
print(f"Event type: {SIMULATED_VISION_INPUT['event_type']}")
print()

# What should vision infer?
print("Expected Vision Inference:")
print("-" * 80)
print("Looking at band names:")
print("  - TERZIJ DE HORDE → Google says 'Dutch black metal'")
print("  - LIJKSCHOUWER → Means 'coroner' in Dutch, dark/death theme")
print("  - DODENTOCHT → Means 'march of death', heavy theme")
print("  - TER ZIELE → Means 'deceased', dark theme")
print()
print("Expected genre_hints: ['black metal', 'doom metal', 'extreme metal']")
print()

# Simulate what vision would generate
SIMULATED_VISION_OUTPUT = {
    'genre_hints': ['black metal', 'doom metal', 'sludge metal'],
    'entities': [
        {
            'name': 'ORTEGA',
            'entity_type': 'Musician',
            'search_query': 'ORTEGA musician doom metal'  # What vision SHOULD generate
        },
        {
            'name': 'FARER',
            'entity_type': 'Musician',
            'search_query': 'FARER musician doom metal'
        }
    ]
}

print("Simulated Vision Output:")
print("-" * 80)
print(f"genre_hints: {SIMULATED_VISION_OUTPUT['genre_hints']}")
print()
print("Entity search queries:")
for entity in SIMULATED_VISION_OUTPUT['entities']:
    print(f"  {entity['name']:15} → \"{entity['search_query']}\"")
print()

# Test these queries
print("=" * 80)
print("TESTING SEARCH QUERIES")
print("=" * 80)

from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
spotify = SpotifyExtractor()

for entity in SIMULATED_VISION_OUTPUT['entities']:
    name = entity['name']
    query = entity['search_query']
    
    print(f"\n{name}:")
    print(f"  Query: \"{query}\"")
    print("-" * 76)
    
    results = spotify.search_artists(query=query, limit=5, market='US')
    
    if not results:
        print(f"  ✗ No Spotify results")
        continue
    
    # Score results
    scored = []
    for artist in results:
        # Similarity
        similarity = SequenceMatcher(
            None,
            name.lower(),
            artist.get('name', '').lower()
        ).ratio()
        
        # Genre alignment
        artist_genres = ' '.join(artist.get('genres', [])).lower()
        genre_bonus = 0.0
        for hint in SIMULATED_VISION_OUTPUT['genre_hints']:
            for word in hint.split():
                if word in artist_genres and len(word) > 3:
                    genre_bonus += 0.15
        genre_bonus = min(genre_bonus, 0.3)
        
        # Popularity
        pop_bonus = min(artist.get('popularity', 0) / 1000, 0.1)
        
        total = similarity + genre_bonus + pop_bonus
        scored.append((total, artist, similarity, genre_bonus))
    
    # Sort and display
    scored.sort(reverse=True, key=lambda x: x[0])
    
    print(f"  Top results:")
    for i, (score, artist, sim, genre) in enumerate(scored[:3], 1):
        genres_display = ', '.join(artist.get('genres', [])[:2]) or 'No genres'
        marker = ''
        
        if score >= 0.6 and sim >= 0.6:
            marker = ' ✅ SELECTED'
        
        print(f"    {i}. {artist.get('name'):30} {genres_display:40}")
        print(f"       Score: {score:.2f} (sim={sim:.2f}, genre={genre:.2f}, pop={artist.get('popularity', 0):2d}){marker}")
    
    # Verdict
    if scored and scored[0][0] >= 0.6 and scored[0][1]['name'].lower() in name.lower() or name.lower() in scored[0][1]['name'].lower():
        best = scored[0][1]
        has_metal = any('metal' in g for g in best.get('genres', []))
        
        if has_metal:
            print(f"\n  ✅ SUCCESS: Found metal band!")
        else:
            print(f"\n  ⚠️  Found match but no metal genres")
    else:
        print(f"\n  ❌ FAILED: No good match or wrong entity")

print("\n\n" + "=" * 80)
print("FINAL VERDICT")
print("=" * 80)
print()
print("Based on this simulation:")
print()
print("IF vision model generates these queries:")
print(f"  - ORTEGA → \"{SIMULATED_VISION_OUTPUT['entities'][0]['search_query']}\"")
print(f"  - FARER → \"{SIMULATED_VISION_OUTPUT['entities'][1]['search_query']}\"")
print()
print("THEN:")
print("  - Check results above to see if correct bands were found")
print("  - If ✅ SUCCESS → Ready to deploy")
print("  - If ❌ FAILED → Need different approach")
print()
print("The KEY question:")
print("  Will vision model actually infer 'doom metal' from band names?")
print("  Or will it just say 'heavy music' (too generic)?")

