#!/usr/bin/env python3
"""
Cleanup script to remove empty Spotify profiles from entities.

Sets spotify to NULL for entities with empty profiles that don't meet
the validation criteria (no tracks, no albums, low followers/popularity).
"""

import asyncio
import asyncpg
import json
import logging
import os
import sys
from pathlib import Path

# Add project root to path
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent.parent
sys.path.insert(0, str(project_root))

from apps.enrichment.config import get_database_url

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def cleanup_empty_spotify(dry_run: bool = True):
    """
    Set spotify to NULL for entities with empty profiles.
    
    @param dry_run: If True, only report what would be changed without making changes
    @type dry_run: bool
    """
    database_url = get_database_url()
    
    conn = await asyncpg.connect(database_url)
    
    try:
        # Find entities with empty Spotify profiles
        query = """
            SELECT 
                entity_id,
                name,
                entity_type,
                spotify::text as spotify_json
            FROM entities
            WHERE spotify IS NOT NULL
        """
        
        rows = await conn.fetch(query)
        logger.info(f"Found {len(rows)} entities with Spotify data")
        
        cleaned_count = 0
        kept_count = 0
        
        for row in rows:
            entity_id = row['entity_id']
            name = row['name']
            entity_type = row['entity_type']
            spotify_json = row['spotify_json']
            
            try:
                spotify = json.loads(spotify_json) if spotify_json else {}
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse Spotify JSON for {name} ({entity_id})")
                continue
            
            # Check if profile is empty using validation criteria
            top_tracks = spotify.get('top_tracks', [])
            if isinstance(top_tracks, dict):
                top_tracks = top_tracks.get('tracks', [])
            
            albums = spotify.get('albums', [])
            if isinstance(albums, dict):
                albums = albums.get('items', [])
            
            followers = spotify.get('followers', 0)
            if isinstance(followers, dict):
                followers = followers.get('total', 0)
            
            popularity = spotify.get('popularity', 0)
            
            tracks_count = len(top_tracks) if isinstance(top_tracks, list) else 0
            albums_count = len(albums) if isinstance(albums, list) else 0
            
            # Check validation criteria
            has_tracks = tracks_count > 0
            has_albums = albums_count > 0
            has_sufficient_followers = followers >= 10 and popularity >= 5
            
            is_valid = has_tracks or has_albums or has_sufficient_followers
            
            if not is_valid:
                logger.info(
                    f"  ❌ Empty profile: {name} ({entity_type}) - "
                    f"followers: {followers}, popularity: {popularity}, "
                    f"tracks: {tracks_count}, albums: {albums_count}"
                )
                
                if not dry_run:
                    await conn.execute("""
                        UPDATE entities
                        SET spotify = NULL, updated_at = NOW()
                        WHERE entity_id = $1
                    """, entity_id)
                    logger.info(f"    ✅ Cleaned up Spotify data")
                
                cleaned_count += 1
            else:
                logger.debug(
                    f"  ✅ Valid profile: {name} ({entity_type}) - "
                    f"followers: {followers}, popularity: {popularity}, "
                    f"tracks: {tracks_count}, albums: {albums_count}"
                )
                kept_count += 1
        
        logger.info(f"\n📊 Summary:")
        logger.info(f"   Total entities with Spotify: {len(rows)}")
        logger.info(f"   Empty profiles found: {cleaned_count}")
        logger.info(f"   Valid profiles kept: {kept_count}")
        
        if dry_run:
            logger.info(f"\n⚠️  DRY RUN MODE - No changes made")
            logger.info(f"   Run with --execute to apply changes")
        else:
            logger.info(f"\n✅ Cleanup completed - {cleaned_count} entities cleaned")
    
    finally:
        await conn.close()


async def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Cleanup empty Spotify profiles')
    parser.add_argument(
        '--execute',
        action='store_true',
        help='Actually execute the cleanup (default is dry-run)'
    )
    
    args = parser.parse_args()
    
    dry_run = not args.execute
    
    if dry_run:
        logger.info("🔍 Running in DRY RUN mode (use --execute to apply changes)")
    else:
        logger.info("⚠️  EXECUTING cleanup - this will modify the database")
    
    await cleanup_empty_spotify(dry_run=dry_run)


if __name__ == '__main__':
    asyncio.run(main())
