#!/usr/bin/env python3
"""
Test script for Image Pre-processing & Validation Pipeline

This script demonstrates the image validation functionality with sample images.
"""

import os
import sys
import logging
from typing import Dict, Any

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.validators import ImageValidator, InMemoryHashDatabase

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def create_test_configuration() -> Dict[str, Any]:
    """Create test configuration with different strictness levels."""
    return {
        # Lenient configuration for testing
        "BLUR_THRESHOLD": 50.0,        # Allow slightly blurry images
        "CONTRAST_THRESHOLD": 30,      # Lower contrast requirement
        "MIN_CONTOUR_COUNT": 25,       # Fewer text features needed
        "PHASH_TOLERANCE": 8,          # More tolerant duplicate detection
        "MIN_ASPECT_RATIO": 0.3,       # Wider aspect ratio range
        "MAX_ASPECT_RATIO": 3.0,
        "LOG_DETAILED_METRICS": True,  # Enable detailed logging
        "ENABLE_DUPLICATE_CHECK": True
    }


def test_image_validator():
    """Test the ImageValidator with various scenarios."""
    print("🧪 Testing Image Pre-processing & Validation Pipeline")
    print("=" * 60)
    
    # Initialize validator with in-memory database
    hash_db = InMemoryHashDatabase()
    config = create_test_configuration()
    validator = ImageValidator(config=config, hash_database=hash_db)
    
    print(f"📋 Configuration:")
    for key, value in config.items():
        if isinstance(value, list):
            print(f"  {key}: {len(value)} items")
        else:
            print(f"  {key}: {value}")
    print()
    
    # Test with sample images (you would need to provide actual image files)
    test_cases = [
        {
            "name": "Valid Poster Image",
            "path": "sample_poster.jpg",
            "expected": "Should pass all validations"
        },
        {
            "name": "Blurry Image", 
            "path": "blurry_image.jpg",
            "expected": "Should fail blur detection"
        },
        {
            "name": "Low Contrast Image",
            "path": "low_contrast.jpg", 
            "expected": "Should fail contrast check"
        },
        {
            "name": "Extreme Aspect Ratio",
            "path": "panorama.jpg",
            "expected": "Should fail aspect ratio check"
        }
    ]
    
    results = []
    
    for i, test_case in enumerate(test_cases, 1):
        print(f"🔍 Test {i}: {test_case['name']}")
        print(f"   Expected: {test_case['expected']}")
        
        image_path = test_case['path']
        
        # Check if test image exists
        if not os.path.exists(image_path):
            print(f"   ⚠️  Test image not found: {image_path}")
            print(f"   📝 Skipping test (create test image to run)")
            print()
            continue
        
        # Run validation
        result = validator.validate_image(image_path)
        
        # Display results
        if result["is_valid"]:
            print(f"   ✅ PASSED: {result['reason']}")
        else:
            print(f"   ❌ FAILED: {result['reason']} (Step: {result['step_failed']})")
        
        # Show metrics if available
        if result.get("metrics"):
            metrics = result["metrics"]
            print(f"   📊 Metrics:")
            
            if "dimensions" in metrics:
                w, h = metrics["dimensions"]
                print(f"      Dimensions: {w}x{h}")
            
            if "aspect_ratio" in metrics:
                print(f"      Aspect Ratio: {metrics['aspect_ratio']:.3f}")
            
            if "blur_variance" in metrics:
                print(f"      Blur Variance: {metrics['blur_variance']:.2f}")
            
            if "contrast" in metrics:
                print(f"      Contrast: {metrics['contrast']}")
            
            if "contour_count" in metrics:
                print(f"      Contour Count: {metrics['contour_count']}")
        
        results.append(result)
        print()
    
    # Show overall statistics
    print("📈 Validation Statistics:")
    stats = validator.get_validation_stats()
    print(f"   Total Processed: {stats['total_processed']}")
    print(f"   Passed: {stats['passed']}")
    print(f"   Failed: {stats['failed']}")
    print(f"   Success Rate: {stats['success_rate']:.1%}")
    
    if stats['failure_reasons']:
        print(f"   Failure Reasons:")
        for reason, count in stats['failure_reasons'].items():
            print(f"     - {reason}: {count}")
    
    print()
    print("🎯 Pipeline Integration Test")
    print("-" * 40)
    
    # Test integration with main pipeline
    try:
        from pipeline import EventPosterPipeline
        
        # Test with preprocessing enabled
        pipeline = EventPosterPipeline(
            enable_preprocessing=True,
            image_validator_config=config
        )
        
        print("✅ Pipeline with preprocessing initialized successfully")
        
        # Get pipeline info
        info = pipeline.get_pipeline_info()
        print(f"📋 Pipeline Features: {len(info['features'])} features")
        print(f"🔄 Workflow Steps: {len(info['workflow'])} steps")
        
        # Test without preprocessing
        pipeline_no_prep = EventPosterPipeline(enable_preprocessing=False)
        print("✅ Pipeline without preprocessing initialized successfully")
        
    except ImportError as e:
        print(f"⚠️  Pipeline integration test skipped: {e}")
    
    print()
    print("🏁 Test completed!")
    return results


def create_sample_validation_report(results: list):
    """Create a sample validation report."""
    print("\n📄 Sample Validation Report")
    print("=" * 50)
    
    total_tests = len([r for r in results if r is not None])
    passed_tests = len([r for r in results if r and r.get("is_valid")])
    
    print(f"Tests Run: {total_tests}")
    print(f"Tests Passed: {passed_tests}")
    print(f"Tests Failed: {total_tests - passed_tests}")
    print(f"Success Rate: {passed_tests/total_tests:.1%}" if total_tests > 0 else "N/A")


def main():
    """Main test function."""
    try:
        results = test_image_validator()
        create_sample_validation_report(results)
        
        print("\n💡 Next Steps:")
        print("1. Create test images to run full validation tests")
        print("2. Tune configuration parameters based on your use case") 
        print("3. Monitor validation statistics in production")
        print("4. Set up database cleanup schedule")
        
    except Exception as e:
        logger.error(f"Test failed with error: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
