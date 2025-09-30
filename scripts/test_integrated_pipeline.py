"""
Test Integrated Ingestion Pipeline - Moondream + SSCD

Purpose:
    Test the complete poster ingestion pipeline with Moondream event
    classification and SSCD duplicate detection.

Usage:
    poetry run python scripts/test_integrated_pipeline.py
"""

import asyncio
import logging
from pathlib import Path

from de_onderbuik.core.database import get_database_pool
from de_onderbuik.ingest_poster import PosterIngestionPipeline

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def test_pipeline():
    """Test the integrated pipeline on sample images."""
    
    print("\n" + "="*70)
    print("TESTING INTEGRATED INGESTION PIPELINE")
    print("="*70 + "\n")
    
    # Get all test images
    images_dir = Path("images")
    test_images = []
    for ext in ['*.jpg', '*.jpeg', '*.JPG', '*.JPEG', '*.png', '*.PNG']:
        for img in images_dir.glob(ext):
            if "duplicate" not in str(img).lower():
                test_images.append(str(img))
    
    test_images = sorted(test_images)  # Process in consistent order
    
    if not test_images:
        logger.error("❌ No test images found in images/")
        return
    
    logger.info(f"Testing pipeline on {len(test_images)} images:")
    for img in test_images:
        logger.info(f"  - {Path(img).name}")
    
    # Initialize pipeline
    logger.info("\n📦 Initializing pipeline...")
    db_pool = await get_database_pool()
    pipeline = PosterIngestionPipeline(db_pool)
    
    # Test each image
    print("\n" + "-"*70)
    print("INGESTION RESULTS:")
    print("-"*70 + "\n")
    
    results = []
    for image_path in test_images:
        result = await pipeline.ingest(image_path)
        results.append(result)
        
        filename = Path(image_path).name
        if result.accepted:
            print(f"✅ {filename}")
            print(f"   → ACCEPTED as unique event poster")
            print(f"   → Confidence: {result.classification_confidence:.2f}")
            print(f"   → Time: {result.processing_time:.2f}s")
        else:
            print(f"❌ {filename}")
            print(f"   → REJECTED: {result.rejection_reason}")
            print(f"   → Time: {result.processing_time:.2f}s")
        print()
    
    # Print statistics
    print("="*70)
    print("PIPELINE STATISTICS")
    print("="*70)
    
    stats = pipeline.get_statistics()
    print(f"\nTotal processed:     {stats['total_ingested']}")
    print(f"Accepted:            {stats['accepted']}")
    print(f"Rejected:            {stats['rejected']}")
    print(f"  ↳ Non-event:       {stats['rejected_non_event']}")
    print(f"  ↳ Duplicate:       {stats['rejected_duplicate']}")
    
    if stats['total_ingested'] > 0:
        print(f"\nAcceptance rate:     {stats.get('acceptance_rate', 0):.1%}")
        print(f"Avg processing time: {stats.get('avg_processing_time', 0):.2f}s")
    
    # Classifier statistics
    classifier_stats = pipeline.event_classifier.get_statistics()
    print(f"\nMoondream classifications: {classifier_stats['total_classifications']}")
    print(f"  Events detected:         {classifier_stats['event_count']}")
    print(f"  Non-events detected:     {classifier_stats['non_event_count']}")
    print(f"  Avg time:                {classifier_stats['avg_processing_time']:.2f}s")
    print(f"  Success rate:            {classifier_stats['success_rate']:.1%}")
    
    print("="*70 + "\n")
    
    await db_pool.close()


if __name__ == "__main__":
    asyncio.run(test_pipeline())

