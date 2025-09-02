#!/usr/bin/env python3
"""
Manual test script for the ingestion graph.

This script allows testing the ingestion graph with real images
from the command line.

Usage:
    poetry run python scripts/test_graph.py [image_path]
"""

import asyncio
import sys
from pathlib import Path
import argparse
import json
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from de_onderbuik_v3.ai.graphs import IngestionGraph
from de_onderbuik_v3.core.config.settings import Settings


async def test_single_image(image_path: Path) -> None:
    """
    Test ingestion with a single image.
    
    @param image_path: Path to the image file
    @type image_path: Path
    """
    print(f"\n🖼️  Testing with image: {image_path}")
    print("=" * 60)
    
    # Check if file exists
    if not image_path.exists():
        print(f"❌ Error: File not found: {image_path}")
        return
    
    # Check file size
    file_size = image_path.stat().st_size
    print(f"📊 File size: {file_size / 1024:.2f} KB")
    
    # Initialize graph
    print("\n⚙️  Initializing ingestion graph...")
    settings = Settings()
    graph = IngestionGraph(settings=settings)
    
    # Read image
    with open(image_path, "rb") as f:
        image_bytes = f.read()
    
    # Process image
    print("\n🔄 Processing image...")
    start_time = datetime.now()
    
    try:
        result = await graph.process(
            image_bytes=image_bytes,
            source_type="poster",
            user_id="test_user"
        )
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        print("\n" + "=" * 60)
        print("📋 RESULTS")
        print("=" * 60)
        
        print(f"✅ Success: {result.success}")
        print(f"⏱️  Processing time: {result.processing_time_ms}ms (total: {duration:.2f}s)")
        
        if result.context_id:
            print(f"📝 Context ID: {result.context_id}")
        
        if result.enrichment_job_id:
            print(f"🔄 Enrichment Job ID: {result.enrichment_job_id}")
        
        if result.is_duplicate:
            print(f"🔁 Duplicate detected (similarity: {result.similarity_score:.2f})")
        
        if result.errors:
            print(f"\n⚠️  Errors encountered:")
            for error in result.errors:
                print(f"   - {error}")
        
        if result.requires_review:
            print(f"\n⚠️  Manual review required")
        
        # Show queue stats
        print("\n📊 Queue Statistics:")
        stats = graph.queue_manager.queue.get_stats()
        print(f"   - Total jobs: {stats['total']}")
        print(f"   - Pending: {stats['pending']}")
        print(f"   - Running: {stats['running']}")
        print(f"   - Completed: {stats['completed']}")
        print(f"   - Failed: {stats['failed']}")
        
    except Exception as e:
        print(f"\n❌ Error during processing: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Clean up
        if graph.queue_manager:
            await graph.queue_manager.stop_workers()


async def test_batch(directory: Path) -> None:
    """
    Test batch processing with all images in a directory.
    
    @param directory: Directory containing images
    @type directory: Path
    """
    print(f"\n📁 Testing batch processing from: {directory}")
    print("=" * 60)
    
    # Find all image files
    image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'}
    image_files = [
        f for f in directory.iterdir()
        if f.is_file() and f.suffix.lower() in image_extensions
    ]
    
    if not image_files:
        print(f"❌ No image files found in {directory}")
        return
    
    print(f"📊 Found {len(image_files)} images")
    
    # Initialize graph
    print("\n⚙️  Initializing ingestion graph...")
    settings = Settings()
    graph = IngestionGraph(settings=settings)
    
    # Read all images
    images = []
    for file in image_files[:10]:  # Limit to 10 for testing
        with open(file, "rb") as f:
            images.append(f.read())
        print(f"   - Loaded: {file.name}")
    
    # Process batch
    print(f"\n🔄 Processing batch of {len(images)} images...")
    start_time = datetime.now()
    
    try:
        results = await graph.process_batch(
            images=images,
            source_type="poster",
            user_id="test_user"
        )
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        # Analyze results
        successful = sum(1 for r in results if r.success)
        failed = len(results) - successful
        duplicates = sum(1 for r in results if r.is_duplicate)
        
        print("\n" + "=" * 60)
        print("📋 BATCH RESULTS")
        print("=" * 60)
        
        print(f"✅ Successful: {successful}/{len(results)}")
        print(f"❌ Failed: {failed}")
        print(f"🔁 Duplicates: {duplicates}")
        print(f"⏱️  Total time: {duration:.2f}s")
        print(f"⏱️  Average per image: {duration/len(results):.2f}s")
        
        # Show individual results
        print("\nIndividual results:")
        for i, result in enumerate(results):
            status = "✅" if result.success else "❌"
            dup = " (duplicate)" if result.is_duplicate else ""
            print(f"   {i+1}. {status} {image_files[i].name}{dup}")
        
    except Exception as e:
        print(f"\n❌ Error during batch processing: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Clean up
        if graph.queue_manager:
            await graph.queue_manager.stop_workers()


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Test the ingestion graph with images"
    )
    parser.add_argument(
        "path",
        nargs="?",
        default="images/example_image.JPG",
        help="Path to image file or directory (default: images/example_image.JPG)"
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Process all images in directory as batch"
    )
    
    args = parser.parse_args()
    
    path = Path(args.path)
    
    if args.batch or path.is_dir():
        await test_batch(path if path.is_dir() else path.parent)
    else:
        await test_single_image(path)
    
    print("\n✅ Test complete!")


if __name__ == "__main__":
    asyncio.run(main())
