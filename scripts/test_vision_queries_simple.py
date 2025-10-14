#!/usr/bin/env python3
"""
Simple Test: Vision Queries → Spotify Results

Tests if vision-generated search queries work for finding correct artists.
No database, no complex orchestrators - just vision → Spotify.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

import asyncio
from difflib import SequenceMatcher

async def test():
    from apps.de_onderbuik.scrapers.extract import Extractor
    from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
    
    print("=" * 80)
    print("SIMPLE TEST: Vision Queries Work on Spotify?")
    print("=" * 80)
    print()
    
    # Run vision
    extractor = Extractor()
    result = extractor._combined_vision_ocr(
        'images/village_coffee_poster_wall_16_aug_2025_cropped.jpg',
        display_progress=False
    )
    
    genre_hints = result.vision_context.get('genre_hints', [])
    print(f"Vision genre_hints: {genre_hints}")
    print()
    print("Entities with search queries:")
    print("-" * 80)
    
    spotify = SpotifyExtractor()
    
    success_count = 0
    total_count = 0
    
    for entity in result.entities[:5]:
        total_count += 1
        name = entity.get('name', 'Unknown')
        search_query = entity.get('search_query', name)
        
        print(f"\n{name}:")
        print(f"  Query: \"{search_query}\"")
        
        # Search Spotify
        results = spotify.search_artists(query=search_query, limit=5, market='US')
        
        if not results:
            print(f"  ✗ No results")
            continue
        
        # Find best match using similarity
        best = None
        best_score = 0
        
        for artist in results:
            sim = SequenceMatcher(None, name.lower(), artist.get('name', '').lower()).ratio()
            
            # Genre bonus
            artist_genres = ' '.join(artist.get('genres', [])).lower()
            genre_bonus = 0.0
            for hint in genre_hints:
                if any(word in artist_genres for word in hint.lower().split() if len(word) > 3):
                    genre_bonus = 0.3
                    break
            
            score = sim + genre_bonus + min(artist.get('popularity', 0) / 1000, 0.1)
            
            if score > best_score:
                best_score = score
                best = artist
        
        if best and best_score >= 0.6:
            genres_str = ', '.join(best.get('genres', [])[:2]) or 'No genres'
            print(f"  ✓ Found: {best.get('name')} ({genres_str})")
            print(f"    Score: {best_score:.2f}")
            success_count += 1
        else:
            print(f"  ✗ No good match (best score: {best_score:.2f})")
    
    print()
    print("=" * 80)
    print(f"Success rate: {success_count}/{total_count} ({100*success_count/total_count:.0f}%)")
    print("=" * 80)
    print()
    
    if success_count >= total_count * 0.6:  # 60% success
        print("✅ Vision queries work well enough to deploy!")
    else:
        print("❌ Need better search queries or matching logic")

asyncio.run(test())

