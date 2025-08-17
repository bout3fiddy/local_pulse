"""
Simple test for Local Pulse module

This test demonstrates how to use the simplified local_pulse module and verifies
basic functionality without requiring actual API keys for unit testing.

For integration testing with real APIs, set environment variables:
- OPENROUTER_API_KEY  
- REPLICATE_API_KEY

Usage:
    python test_local_pulse.py
"""

import asyncio
import os
import sys
import json
from pathlib import Path

# Add the project root to Python path (parent of tests directory)
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import local_pulse


def test_module_imports():
    """Test that the module imports correctly."""
    print("🧪 Testing module imports...")
    
    # Check that main functions are available
    assert hasattr(local_pulse, 'analyze_poster')
    assert hasattr(local_pulse, 'analyze_poster_sync') 
    assert hasattr(local_pulse, 'analyze')
    
    print("✅ Module imports successfully")


def test_default_configuration():
    """Test that default configuration is set up correctly."""
    print("🧪 Testing default configuration...")
    
    config = local_pulse.DEFAULT_CONFIG
    
    # Check required config keys exist
    required_keys = [
        'openrouter_api_key', 'replicate_api_key', 
        'confidence_threshold', 'max_tokens', 'temperature'
    ]
    
    for key in required_keys:
        assert key in config, f"Missing config key: {key}"
    
    # Check reasonable defaults
    assert 0.0 <= config['confidence_threshold'] <= 1.0
    assert config['max_tokens'] > 0
    assert 0.0 <= config['temperature'] <= 1.0
    
    print("✅ Default configuration is valid")


def test_image_loading():
    """Test image loading functionality."""
    print("🧪 Testing image loading...")
    
    # Find test images
    test_images_dir = Path("tests/images")
    if test_images_dir.exists():
        test_images = list(test_images_dir.glob("*.jpg")) + list(test_images_dir.glob("*.JPG"))
        
        if test_images:
            test_image = test_images[0]
            print(f"   Using test image: {test_image}")
            
            # Test loading
            try:
                image = local_pulse.load_image(str(test_image))
                assert image is not None
                assert len(image.shape) == 3  # Should be color image
                print(f"   Image loaded: {image.shape}")
                
                # Test base64 conversion - using multimodal_inference module function
                from local_pulse.multimodal_inference import image_to_base64
                base64_str = image_to_base64(image)
                assert isinstance(base64_str, str)
                assert len(base64_str) > 100  # Should be reasonable length
                print(f"   Base64 conversion: {len(base64_str)} characters")
                
                print("✅ Image loading works correctly")
                return str(test_image)
                
            except Exception as e:
                print(f"❌ Image loading failed: {e}")
                return None
        else:
            print("⚠️ No test images found in tests/images/")
    else:
        print("⚠️ No test images directory found")
    
    return None


async def test_api_error_handling():
    """Test API error handling without making actual calls."""
    print("🧪 Testing API error handling...")
    
    # Test with missing API keys
    try:
        result = await local_pulse.analyze_poster(
            image_path="nonexistent.jpg",
            openrouter_api_key=None,
            replicate_api_key=None,
            verbose=False
        )
        
        # Should return error result, not crash
        assert isinstance(result, dict)
        assert result["success"] is False
        assert "error" in result
        
        print("✅ API error handling works correctly")
        
    except Exception as e:
        print(f"❌ Unexpected exception in error handling: {e}")


async def test_integration_with_real_apis():
    """Test integration with real APIs if keys are available."""
    print("🧪 Testing integration with real APIs...")
    
    # Check if API keys are available
    openrouter_key = os.getenv('OPENROUTER_API_KEY')
    replicate_key = os.getenv('REPLICATE_API_KEY')
    
    if not openrouter_key or not replicate_key:
        print("⚠️ API keys not found in environment, skipping integration test")
        print("   Set OPENROUTER_API_KEY and REPLICATE_API_KEY to run integration tests")
        return
    
    # Find a test image  
    test_image_path = test_image_loading()
    if not test_image_path:
        print("⚠️ No test image available, skipping integration test")
        return
    
    print(f"   Using API keys and test image: {Path(test_image_path).name}")
    
    try:
        # Run real analysis
        result = await local_pulse.analyze_poster(
            image_path=test_image_path,
            openrouter_api_key=openrouter_key,
            replicate_api_key=replicate_key,
            confidence_threshold=0.3,  # Lower threshold for testing
            verbose=True
        )
        
        print(f"   Analysis result: {result['success']}")
        
        if result["success"]:
            print(f"   Events found: {len(result['events'])}")
            print(f"   Processing time: {result['processing_time_seconds']}s")
            
            # Print first event if any
            if result["events"]:
                first_event = result["events"][0]
                event_name = first_event.get("eventName", "N/A")
                confidence = first_event.get("extractionConfidence", 0)
                print(f"   First event: {event_name} (confidence: {confidence:.3f})")
        else:
            print(f"   Error: {result.get('error', 'Unknown error')}")
        
        print("✅ Integration test completed")
        
    except Exception as e:
        print(f"❌ Integration test failed: {e}")


def test_synchronous_wrapper():
    """Test the synchronous wrapper function."""
    print("🧪 Testing synchronous wrapper...")
    
    # Test with invalid path (should handle gracefully)
    result = local_pulse.analyze_poster_sync(
        image_path="nonexistent.jpg",
        verbose=False
    )
    
    assert isinstance(result, dict)
    assert result["success"] is False
    assert "error" in result
    
    # Test the 'analyze' alias
    result2 = local_pulse.analyze("nonexistent.jpg", verbose=False)
    assert isinstance(result2, dict)
    assert result2["success"] is False
    
    print("✅ Synchronous wrapper works correctly")


async def main():
    """Run all tests."""
    print("🚀 Starting Local Pulse Module Tests\n")
    
    # Unit tests (no API calls)
    test_module_imports()
    test_default_configuration() 
    test_image_path = test_image_loading()
    await test_api_error_handling()
    test_synchronous_wrapper()
    
    print()
    
    # Integration test (requires API keys)
    await test_integration_with_real_apis()
    
    print("\n🎉 All tests completed!")
    
    # Show usage example
    print("\n📖 Usage Example:")
    print("=" * 50)
    usage_example = '''
from local_pulse import analyze_poster

# Basic usage (uses environment variables for API keys)
result = analyze_poster("path/to/poster.jpg") 

# With custom parameters  
result = analyze_poster(
    image_path="path/to/poster.jpg",
    openrouter_api_key="your-openrouter-key",
    replicate_api_key="your-replicate-key",
    confidence_threshold=0.6,
    verbose=True
)

# Check results
if result["success"]:
    print(f"Found {len(result['events'])} events")
    for event in result["events"]:
        print(f"Event: {event.get('eventName')}")
else:
    print(f"Error: {result['error']}")
'''
    print(usage_example)


if __name__ == "__main__":
    asyncio.run(main())
