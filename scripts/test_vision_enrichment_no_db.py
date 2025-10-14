#!/usr/bin/env python3
"""
Test Vision-Generated Queries Without Database

Tests vision analysis + search query generation + enrichment
without requiring database connection.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from dotenv import load_dotenv
load_dotenv()

import asyncio
import json

async def test():
    from apps.de_onderbuik.scrapers.extract import Extractor
    from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
    
    print("LOCAL TEST: Vision-Generated Search Queries + Enrichment")
    print("=" * 80)
    print()
    
    # Step 1: Vision analysis
    print("Step 1: Vision Analysis")
    print("-" * 80)
    
    extractor = Extractor()
    result = extractor._combined_vision_ocr(
        'images/village_coffee_poster_wall_16_aug_2025_cropped.jpg',
        display_progress=False
    )
    
    genre_hints = result.vision_context.get('genre_hints', [])
    print(f"Genre hints: {genre_hints}")
    print(f"Entities extracted: {len(result.entities)}")
    print()
    
    # Step 2: Check search queries
    print("Step 2: Vision-Generated Search Queries")
    print("-" * 80)
    
    for entity in result.entities[:5]:
        name = entity.get('name', 'Unknown')
        sq = entity.get('search_query', '')
        print(f"{name:30} → \"{sq}\"")
    
    print()
    
    # Step 3: Test queries on Spotify
    print("Step 3: Testing Queries on Spotify")
    print("-" * 80)
    
    spotify = SpotifyExtractor()
    
    for entity in result.entities[:5]:
        name = entity.get('name', 'Unknown')
        search_query = entity.get('search_query', name)
        
        # Search with vision-generated query
        results = spotify.search_artists(query=search_query, limit=3, market='US')
        
        print(f"\n{name}:")
        print(f"  Query: \"{search_query}\"")
        
        if results:
            # Apply similarity matching
            from difflib import SequenceMatcher
            
            scored = []
            for artist in results:
                similarity = SequenceMatcher(
                    None,
                    name.lower(),
                    artist.get('name', '').lower()
                ).ratio()
                
                # Check genre alignment with genre_hints
                artist_genres = ' '.join(artist.get('genres', [])).lower()
                genre_bonus = 0.0
                for hint in genre_hints:
                    if hint.lower() in artist_genres:
                        genre_bonus += 0.15
                genre_bonus = min(genre_bonus, 0.3)
                
                pop_bonus = min(artist.get('popularity', 0) / 1000, 0.1)
                total = similarity + genre_bonus + pop_bonus
                
                scored.append((total, artist, similarity, genre_bonus))
            
            # Sort and show best match
            scored.sort(reverse=True, key=lambda x: x[0])
            best_score, best_artist, sim, genre = scored[0]
            
            if best_score >= 0.6:
                genres_display = ', '.join(best_artist.get('genres', [])[:2]) or 'No genres'
                print(f"  ✓ Match: {best_artist.get('name')} ({genres_display})")
                print(f"    Score: {best_score:.2f} (sim={sim:.2f}, genre={genre:.2f})")
            else:
                print(f"  ✗ No good match (best score: {best_score:.2f})")
        else:
            print(f"  ✗ No Spotify results")
    
    print("\n" + "=" * 80)
    print("CONCLUSION")
    print("=" * 80)
    print()
    print("Does vision-generated search query approach work?")
    print("- If most entities find correct matches → YES, deploy!")
    print("- If still finding wrong entities → Need prompt refinement")
    print()

asyncio.run(test())

