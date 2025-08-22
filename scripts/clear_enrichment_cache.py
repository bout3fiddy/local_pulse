#!/usr/bin/env python3
"""
Clear Enrichment Cache Script

Usage: python scripts/clear_enrichment_cache.py [--artists ARTIST1,ARTIST2] [--venues VENUE1,VENUE2] [--all]

Utility script to clear cached enrichment data from Firestore.
"""

import os
from dotenv import load_dotenv

# Load environment variables and fix path
load_dotenv()
os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = './secrets/localpulse-469114-506965ea42a6.json'

from google.cloud import firestore
from local_pulse.app.core.config import settings


def clear_artist_cache(artist_names):
    """Clear cache for specific artists."""
    try:
        db = firestore.Client(project=settings.GCP_PROJECT_ID)
        
        for artist_name in artist_names:
            # Generate the same key as the cache service
            artist_key = artist_name.lower().strip()
            
            print(f"🗑️ Clearing cache for: {artist_name} (key: {artist_key})")
            
            # Delete from cached_artists collection
            doc_ref = db.collection("cached_artists").document(artist_key)
            doc_ref.delete()
            
            print(f"   ✅ Cleared {artist_name}")
        
        print(f"\n✅ Cache cleared for {len(artist_names)} artists")
        
    except Exception as e:
        print(f"❌ Error clearing cache: {e}")


def clear_venue_cache(venue_name, city):
    """Clear cache for specific venue."""
    try:
        db = firestore.Client(project=settings.GCP_PROJECT_ID)
        
        # Generate the same key as the cache service
        venue_key = f"{venue_name.lower().strip()}_{city.lower().strip()}"
        
        print(f"🗑️ Clearing cache for: {venue_name} in {city} (key: {venue_key})")
        
        # Delete from cached_venues collection
        doc_ref = db.collection("cached_venues").document(venue_key)
        doc_ref.delete()
        
        print(f"   ✅ Cleared {venue_name}")
        
    except Exception as e:
        print(f"❌ Error clearing venue cache: {e}")


def main():
    """Main function with command line argument parsing."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Clear enrichment cache from Firestore")
    parser.add_argument("--artists", help="Comma-separated list of artist names to clear")
    parser.add_argument("--venues", help="Comma-separated list of venue names (format: 'name:city')")
    parser.add_argument("--all", action="store_true", help="Clear all cached data")
    
    args = parser.parse_args()
    
    if not any([args.artists, args.venues, args.all]):
        print("❌ Please specify --artists, --venues, or --all")
        parser.print_help()
        return
    
    print("🧹 Clearing Enrichment Cache")
    print("=" * 40)
    
    if args.all:
        print("⚠️  Clearing ALL cached data...")
        # Clear all artists and venues
        try:
            from google.cloud import firestore
            from local_pulse.app.core.config import settings
            
            db = firestore.Client(project=settings.GCP_PROJECT_ID)
            
            # Clear all artists
            artists_ref = db.collection("cached_artists")
            docs = artists_ref.stream()
            for doc in docs:
                doc.reference.delete()
            
            # Clear all venues
            venues_ref = db.collection("cached_venues")
            docs = venues_ref.stream()
            for doc in docs:
                doc.reference.delete()
            
            print("✅ All cache data cleared")
            
        except Exception as e:
            print(f"❌ Error clearing all cache: {e}")
    
    if args.artists:
        artists = [name.strip() for name in args.artists.split(",")]
        clear_artist_cache(artists)
    
    if args.venues:
        venues = []
        for venue_spec in args.venues.split(","):
            if ":" in venue_spec:
                name, city = venue_spec.split(":", 1)
                venues.append((name.strip(), city.strip()))
            else:
                print(f"⚠️  Invalid venue format: {venue_spec} (use 'name:city')")
        
        for name, city in venues:
            clear_venue_cache(name, city)
    
    print("\n✅ Cache clearing completed!")


if __name__ == "__main__":
    main()
