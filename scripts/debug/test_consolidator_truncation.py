#!/usr/bin/env python3
"""
Test script to demonstrate truncation impact in consolidator.

Shows what data would be sent with old vs new limits.
"""

import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Simulate data sizes
context_document = "A" * 4881  # Real example size
poster_text = "B" * 500  # Small poster text
spotify_data = {
    "genres": ["rock", "punk"],
    "followers": 12345,
    "top_tracks": [{"name": f"Track {i}"} for i in range(20)],
}
google_cse_data = {"results": [{"title": f"Result {i}", "snippet": "A" * 200} for i in range(50)]}
google_places_data = {"name": "Venue", "address": "Street 123", "rating": 4.5}

import json

# Old limits
OLD_POSTER_TEXT = 500
OLD_CONTEXT_DOC = 800
OLD_SPOTIFY = 3000
OLD_GOOGLE_CSE = 8000
OLD_GOOGLE_PLACES = 3000

# New limits
NEW_POSTER_TEXT = 10_000
NEW_CONTEXT_DOC = 50_000
NEW_SPOTIFY = None  # No limit
NEW_GOOGLE_CSE = None  # No limit
NEW_GOOGLE_PLACES = None  # No limit


def truncate(text, limit):
    if limit is None:
        return text, 0
    if len(text) <= limit:
        return text, 0
    return text[:limit], len(text) - limit


print("=" * 80)
print("CONSOLIDATOR TRUNCATION COMPARISON")
print("=" * 80)
print()

# Poster text
old_pt, old_pt_lost = truncate(poster_text, OLD_POSTER_TEXT)
new_pt, new_pt_lost = truncate(poster_text, NEW_POSTER_TEXT)
print(f"📄 POSTER TEXT: {len(poster_text)} chars")
print(f"   Old: {len(old_pt)} chars sent, {old_pt_lost} lost")
print(f"   New: {len(new_pt)} chars sent, {new_pt_lost} lost")
print()

# Context document
old_cd, old_cd_lost = truncate(context_document, OLD_CONTEXT_DOC)
new_cd, new_cd_lost = truncate(context_document, NEW_CONTEXT_DOC)
print(f"🌐 CONTEXT DOCUMENT: {len(context_document)} chars")
print(f"   Old: {len(old_cd)} chars sent ({old_cd_lost/len(context_document)*100:.1f}% LOST)")
print(f"   New: {len(new_cd)} chars sent ({new_cd_lost/len(context_document)*100:.1f}% lost)")
print(f"   ✅ Improvement: {old_cd_lost - new_cd_lost} more chars available")
print()

# Spotify JSON
spotify_json = json.dumps(spotify_data, indent=2)
old_sp, old_sp_lost = truncate(spotify_json, OLD_SPOTIFY)
new_sp, new_sp_lost = truncate(spotify_json, NEW_SPOTIFY)
print(f"🎵 SPOTIFY DATA: {len(spotify_json)} chars")
print(f"   Old: {len(old_sp)} chars sent, {old_sp_lost} lost")
print(f"   New: {len(new_sp)} chars sent (FULL DATA), {new_sp_lost} lost")
if old_sp_lost > 0:
    print(f"   ✅ Improvement: {old_sp_lost} more chars available")
print()

# Google CSE JSON
cse_json = json.dumps(google_cse_data, indent=2)
old_cse, old_cse_lost = truncate(cse_json, OLD_GOOGLE_CSE)
new_cse, new_cse_lost = truncate(cse_json, NEW_GOOGLE_CSE)
print(f"🔍 GOOGLE CSE DATA: {len(cse_json)} chars")
print(f"   Old: {len(old_cse)} chars sent, {old_cse_lost} lost")
print(f"   New: {len(new_cse)} chars sent (FULL DATA), {new_cse_lost} lost")
if old_cse_lost > 0:
    print(f"   ✅ Improvement: {old_cse_lost} more chars available")
print()

# Google Places JSON
places_json = json.dumps(google_places_data, indent=2)
old_pl, old_pl_lost = truncate(places_json, OLD_GOOGLE_PLACES)
new_pl, new_pl_lost = truncate(places_json, NEW_GOOGLE_PLACES)
print(f"📍 GOOGLE PLACES DATA: {len(places_json)} chars")
print(f"   Old: {len(old_pl)} chars sent, {old_pl_lost} lost")
print(f"   New: {len(new_pl)} chars sent (FULL DATA), {new_pl_lost} lost")
if old_pl_lost > 0:
    print(f"   ✅ Improvement: {old_pl_lost} more chars available")
print()

# Total prompt size estimate
base_prompt_size = 2000  # Approximate size of prompt template
old_total = base_prompt_size + len(old_pt) + len(old_cd) + len(old_sp) + len(old_cse) + len(old_pl)
new_total = base_prompt_size + len(new_pt) + len(new_cd) + len(new_sp) + len(new_cse) + len(new_pl)

print("=" * 80)
print("TOTAL PROMPT SIZE ESTIMATE")
print("=" * 80)
print(f"Old approach: ~{old_total:,} chars (~{old_total//4:,} tokens)")
print(f"New approach: ~{new_total:,} chars (~{new_total//4:,} tokens)")
print(
    f"Increase: {new_total - old_total:,} chars ({((new_total - old_total) / old_total * 100):.1f}%)"
)
print()
print("Cost impact (Gemini Flash Lite @ $0.10/M tokens):")
print(f"  Old: ~${old_total//4 * 0.10 / 1_000_000:.6f}")
print(f"  New: ~${new_total//4 * 0.10 / 1_000_000:.6f}")
print(f"  Increase: ~${(new_total - old_total)//4 * 0.10 / 1_000_000:.6f} per consolidation")
print()
print("=" * 80)
print("KEY FINDING")
print("=" * 80)
print(f"With a {len(context_document):,} char context document:")
print(
    f"  - Old approach would send only {len(old_cd):,} chars ({100-old_cd_lost/len(context_document)*100:.1f}% of data)"
)
print(
    f"  - New approach sends {len(new_cd):,} chars ({100-new_cd_lost/len(context_document)*100:.1f}% of data)"
)
print(f"  - {old_cd_lost:,} chars of valuable context are now available to the LLM")
