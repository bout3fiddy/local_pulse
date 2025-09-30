"""
Example Script: Train and Test Poster Classifier

Purpose:
    Complete example workflow showing how to train a poster classifier
    and test it on your existing poster images. This script demonstrates
    the full pipeline from data preparation to evaluation.

Usage:
    poetry run python scripts/example_train_and_test.py

Prerequisites:
    1. Event posters in training_data/event_posters/
    2. Non-event posters in training_data/non_event_posters/
    3. At least 10 images in each directory
"""

import logging
from pathlib import Path

from de_onderbuik.training.poster_classifier import PosterClassifier
from de_onderbuik.training.train_poster_classifier import train_classifier

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def main():
    """
    Main workflow: Train classifier and test on example images.
    """
    
    print("\n" + "="*70)
    print("POSTER CLASSIFIER TRAINING AND TESTING EXAMPLE")
    print("="*70 + "\n")
    
    # Step 1: Check if training data exists
    event_dir = Path("training_data/event_posters")
    non_event_dir = Path("training_data/non_event_posters")
    
    if not event_dir.exists() or not non_event_dir.exists():
        logger.error("❌ Training data directories not found!")
        logger.info("\nPlease create and populate:")
        logger.info(f"  - {event_dir}/")
        logger.info(f"  - {non_event_dir}/")
        logger.info("\nSee de_onderbuik/training/README.md for instructions.")
        return
    
    event_count = len(list(event_dir.glob("*.jpg")) + list(event_dir.glob("*.jpeg")) + list(event_dir.glob("*.png")))
    non_event_count = len(list(non_event_dir.glob("*.jpg")) + list(non_event_dir.glob("*.jpeg")) + list(non_event_dir.glob("*.png")))
    
    logger.info(f"📊 Found {event_count} event posters")
    logger.info(f"📊 Found {non_event_count} non-event posters")
    
    if event_count < 10 or non_event_count < 10:
        logger.warning("⚠️  Less than 10 images per class. Recommend collecting more.")
        logger.info("   Minimum: 10 per class")
        logger.info("   Recommended: 25-50 per class")
        logger.info("   Ideal: 50-100 per class")
        
        response = input("\nContinue anyway? (y/n): ")
        if response.lower() != 'y':
            return
    
    # Step 2: Train classifier
    logger.info("\n" + "="*70)
    logger.info("STEP 1: TRAINING CLASSIFIER")
    logger.info("="*70 + "\n")
    
    model_path = "models/poster_classifier.pkl"
    
    result = train_classifier(
        event_poster_dir=str(event_dir),
        non_event_poster_dir=str(non_event_dir),
        output_path=model_path,
        test_size=0.2,
        cv_folds=5,
        kernel='linear',
        tune_hyperparameters=False
    )
    
    # Step 3: Interpret results
    logger.info("\n" + "="*70)
    logger.info("STEP 2: INTERPRETING RESULTS")
    logger.info("="*70 + "\n")
    
    if result.f1_score >= 0.80:
        logger.info("✅ EXCELLENT! Model is ready for production (F1 ≥ 0.80)")
    elif result.f1_score >= 0.70:
        logger.info("✅ GOOD! Model is usable, but could be improved (F1 ≥ 0.70)")
        logger.info("   Consider collecting 20 more examples per class")
    else:
        logger.warning("⚠️  SUBOPTIMAL! Model needs more training data (F1 < 0.70)")
        logger.info("   Recommendation: Collect 30-50 more examples per class")
    
    # Step 4: Test on your existing images
    logger.info("\n" + "="*70)
    logger.info("STEP 3: TESTING ON EXISTING IMAGES")
    logger.info("="*70 + "\n")
    
    images_dir = Path("images")
    if images_dir.exists():
        # Find all poster images (exclude duplicate folders)
        test_images = [
            str(img) for img in images_dir.glob("*.jpg")
            if "duplicate" not in str(img)
        ]
        test_images += [
            str(img) for img in images_dir.glob("*.jpeg")
            if "duplicate" not in str(img)
        ]
        test_images += [
            str(img) for img in images_dir.glob("*.JPG")
            if "duplicate" not in str(img)
        ]
        
        if test_images:
            logger.info(f"📸 Testing on {len(test_images)} images from images/ folder")
            
            # Load classifier and test
            classifier = PosterClassifier.load(model_path)
            results = classifier.classify_batch(test_images[:10])  # Test first 10
            
            logger.info("\n" + "-"*70)
            logger.info("CLASSIFICATION RESULTS:")
            logger.info("-"*70)
            
            for result in results:
                filename = Path(result.image_path).name
                status = "✅ EVENT" if result.is_event_poster else "❌ NON-EVENT"
                logger.info(
                    f"  {filename:50s} {status:15s} "
                    f"(confidence: {result.confidence_score:.3f})"
                )
            
            event_count = sum(1 for r in results if r.is_event_poster)
            logger.info("-"*70)
            logger.info(f"Summary: {event_count}/{len(results)} classified as EVENT posters")
    
    # Step 5: Next steps
    logger.info("\n" + "="*70)
    logger.info("NEXT STEPS")
    logger.info("="*70 + "\n")
    
    logger.info("1. Review the classification results above")
    logger.info("   - Do they make sense?")
    logger.info("   - Are there obvious errors?")
    logger.info("")
    logger.info("2. If F1 score < 0.80, collect more training data:")
    logger.info("   - Add 20-30 more images to training_data/event_posters/")
    logger.info("   - Add 20-30 more images to training_data/non_event_posters/")
    logger.info("   - Re-run this script")
    logger.info("")
    logger.info("3. If F1 score ≥ 0.80, integrate into your pipeline:")
    logger.info("   - See de_onderbuik/training/README.md for integration examples")
    logger.info("   - Add classification step before enrichment")
    logger.info("   - Monitor false positives/negatives in production")
    logger.info("")
    logger.info(f"4. Your trained model is saved at: {model_path}")
    logger.info("   - Model size: ~10-50MB")
    logger.info("   - Inference time: ~0.3s per image")
    logger.info("   - Zero additional cost (reuses SSCD embeddings)")
    
    print("\n" + "="*70)
    print("COMPLETE!")
    print("="*70 + "\n")


if __name__ == "__main__":
    main()

