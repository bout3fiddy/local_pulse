#!/usr/bin/env python3
"""
Process downloaded posters locally with updated extraction prompt.

This script:
1. Finds all posters in storage/posters/test/
2. Processes each with the extract_and_enrich pipeline
3. Stores results in local database

Usage:
    export DATABASE_URL="postgresql://localhost:5432/local_pulse_dev"
    python scripts/pipeline/process_posters_locally.py [--max-posters 5]
"""

import asyncio
import sys
from pathlib import Path


async def process_posters_locally(max_posters: int = None):
    """
    Process downloaded posters locally.
    
    @param max_posters: Maximum number of posters to process (None for all)
    @type max_posters: Optional[int]
    """
    # Import here to ensure DATABASE_URL is set
    from apps.de_onderbuik.scrapers.extract import Extractor
    
    # Find all posters in test directory
    test_dir = Path("storage/posters/test")
    
    if not test_dir.exists():
        print("❌ Test directory not found: storage/posters/test/")
        print("   Run: ./scripts/pipeline/download_gcp_posters.sh")
        sys.exit(1)
    
    # Get list of image files
    poster_files = []
    for ext in ['*.jpg', '*.jpeg', '*.JPG', '*.JPEG', '*.png', '*.PNG']:
        poster_files.extend(test_dir.glob(ext))
    
    if not poster_files:
        print("❌ No poster images found in storage/posters/test/")
        sys.exit(1)
    
    # Limit if requested
    if max_posters:
        poster_files = poster_files[:max_posters]
    
    print(f"📊 Found {len(poster_files)} poster(s) to process\n")
    
    # Initialize extractor
    extractor = Extractor()
    
    # Process each poster
    successful = 0
    failed = 0
    
    for i, poster_file in enumerate(poster_files, 1):
        print(f"\n{'='*80}")
        print(f"📸 [{i}/{len(poster_files)}] Processing: {poster_file.name}")
        print(f"{'='*80}\n")
        
        try:
            # Run full extraction and enrichment with force mode
            result_json = await extractor.extract_and_enrich(
                str(poster_file),
                max_entities=20,
                display_progress=True,
                force_enrichment=True
            )
            
            print(f"\n✅ Successfully processed: {poster_file.name}")
            successful += 1
            
        except KeyboardInterrupt:
            print("\n\n⚠️  Processing interrupted by user")
            break
        except Exception as e:
            print(f"\n❌ Failed to process {poster_file.name}: {e}")
            failed += 1
            
            # Ask if user wants to continue
            if i < len(poster_files):
                response = input("\nContinue with next poster? (y/n): ")
                if response.lower() != 'y':
                    break
    
    print(f"\n{'='*80}")
    print(f"📊 Processing Complete")
    print(f"{'='*80}")
    print(f"✅ Successful: {successful}")
    print(f"❌ Failed: {failed}")
    print(f"📝 Total: {successful + failed}")
    print()
    print("Next step:")
    print("  Start local frontend to verify:")
    print("  cd apps/frontend && ./start.sh")
    print("  Then visit: http://localhost:8000")
    print()


def main():
    """Main entry point."""
    import argparse
    import os
    
    parser = argparse.ArgumentParser(
        description="Process downloaded posters locally with updated extraction"
    )
    parser.add_argument(
        "--max-posters",
        type=int,
        help="Maximum number of posters to process (default: all)"
    )
    
    args = parser.parse_args()
    
    # Check DATABASE_URL is set
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("❌ DATABASE_URL environment variable not set")
        print("\nUsage:")
        print('  export DATABASE_URL="postgresql://localhost:5432/local_pulse_dev"')
        print("  python scripts/pipeline/process_posters_locally.py")
        sys.exit(1)
    
    print(f"🗄️  Database: {database_url.split('@')[1] if '@' in database_url else database_url}")
    print()
    
    # Run processing
    asyncio.run(process_posters_locally(max_posters=args.max_posters))


if __name__ == "__main__":
    main()

