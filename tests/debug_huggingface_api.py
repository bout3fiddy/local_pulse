#!/usr/bin/env python3
"""
Hugging Face API Debug Script

This script makes direct calls to the Hugging Face API to understand
the exact response format and identify integration issues.

Usage:
    python tests/debug_huggingface_api.py

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import asyncio
import json
import base64
import requests
import cv2
import numpy as np
from pathlib import Path
import sys
import logging

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import get_settings

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


async def debug_huggingface_api():
    """Debug the Hugging Face API response format."""
    print("🔍 Debugging Hugging Face API Response Format")
    print("=" * 80)
    
    # Get API token
    settings = get_settings()
    api_token = settings.huggingface_api_token
    
    if not api_token:
        print("❌ HUGGINGFACE_API_TOKEN not configured")
        return False
    
    print(f"✅ API Token: {api_token[:8]}...{api_token[-4:]}")
    
    # Check for test image
    test_image_path = Path("tests/images/Posters.png")
    if not test_image_path.exists():
        print(f"❌ Test image not found: {test_image_path}")
        print("   Creating test image...")
        
        # Create a simple test image
        from tests.create_test_image import create_poster_test_image
        test_image = create_poster_test_image(400, 600)  # Smaller for testing
        
        # Ensure directory exists
        test_image_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(test_image_path), test_image)
        print(f"✅ Test image created: {test_image_path}")
    
    # Load test image
    with open(test_image_path, 'rb') as f:
        image_bytes = f.read()
    
    print(f"📸 Image loaded: {len(image_bytes)} bytes")
    
    # Test different models
    models_to_test = [
        "hustvl/yolos-tiny",
        "facebook/detr-resnet-50",
        "microsoft/table-transformer-detection"
    ]
    
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/octet-stream"
    }
    
    for model in models_to_test:
        print(f"\n🧪 Testing model: {model}")
        print("-" * 60)
        
        url = f"https://api-inference.huggingface.co/models/{model}"
        
        try:
            print("📡 Making API call...")
            response = requests.post(
                url,
                headers=headers,
                data=image_bytes,
                timeout=30
            )
            
            print(f"📊 Status Code: {response.status_code}")
            print(f"📋 Response Headers: {dict(response.headers)}")
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    print("✅ Successfully parsed JSON response")
                    print(f"📄 Response type: {type(data)}")
                    
                    if isinstance(data, list):
                        print(f"📦 Response is list with {len(data)} items")
                        if data:
                            first_item = data[0]
                            print(f"🔍 First item type: {type(first_item)}")
                            print(f"🔍 First item keys: {list(first_item.keys()) if isinstance(first_item, dict) else 'Not a dict'}")
                            print(f"🔍 First item: {json.dumps(first_item, indent=2)}")
                    
                    elif isinstance(data, dict):
                        print(f"📦 Response is dict with keys: {list(data.keys())}")
                        print(f"🔍 Full response: {json.dumps(data, indent=2)}")
                    
                    else:
                        print(f"❓ Unexpected response type: {type(data)}")
                        print(f"🔍 Raw data: {data}")
                    
                    # Analyze the structure for object detection
                    if isinstance(data, list) and data:
                        print("\n📋 Analysis for object detection:")
                        for i, item in enumerate(data[:3]):  # First 3 items
                            print(f"  Item {i+1}:")
                            if isinstance(item, dict):
                                for key, value in item.items():
                                    print(f"    {key}: {value} (type: {type(value)})")
                
                except json.JSONDecodeError as e:
                    print(f"❌ Failed to parse JSON: {e}")
                    print(f"📄 Raw response (first 1000 chars): {response.text[:1000]}")
            
            elif response.status_code == 503:
                print("⚠️  Model is loading, this is normal for first request")
                print("   Try again in a few moments")
            
            elif response.status_code == 429:
                print("⚠️  Rate limited")
                print("   Wait a moment and try again")
            
            elif response.status_code == 401:
                print("❌ Authentication failed")
                print("   Check your HUGGINGFACE_API_TOKEN")
            
            else:
                print(f"❌ API call failed with status {response.status_code}")
                print(f"📄 Error response: {response.text}")
        
        except requests.exceptions.Timeout:
            print("❌ Request timed out")
        except requests.exceptions.RequestException as e:
            print(f"❌ Request failed: {e}")
        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            logger.exception("Unexpected error in API call")
    
    print(f"\n{'=' * 80}")
    print("🔧 Based on the above responses, here's what to check:")
    print()
    print("1. Response Format:")
    print("   - Hugging Face object detection APIs typically return a list")
    print("   - Each item should have: 'label', 'score', 'box'")
    print("   - Box format is usually: {'xmin': x1, 'ymin': y1, 'xmax': x2, 'ymax': y2}")
    print()
    print("2. Common Issues:")
    print("   - Model loading (503 status) - wait and retry")
    print("   - Rate limiting (429 status) - add delays between requests")
    print("   - Wrong model name - check Hugging Face model hub")
    print("   - Different response format than expected")
    print()
    print("3. Integration Fixes:")
    print("   - Update response parsing in HuggingFaceObjectDetector")
    print("   - Handle 503 responses with retry logic")
    print("   - Map response fields correctly (label->class, score->confidence)")
    
    return True


def analyze_response_format():
    """Analyze expected vs actual response format."""
    print(f"\n{'=' * 80}")
    print("📋 EXPECTED vs ACTUAL Response Format Analysis")
    print("=" * 80)
    
    print("\n🎯 EXPECTED format (what our code assumes):")
    expected_format = {
        "detections": [
            {
                "class": "poster",
                "confidence": 0.85,
                "box": {
                    "x_min": 100,
                    "y_min": 50,
                    "x_max": 300,
                    "y_max": 400
                }
            }
        ]
    }
    print(json.dumps(expected_format, indent=2))
    
    print("\n🔍 ACTUAL Hugging Face format (typical YOLO response):")
    actual_format = [
        {
            "label": "poster",
            "score": 0.85,
            "box": {
                "xmin": 100,
                "ymin": 50,
                "xmax": 300,
                "ymax": 400
            }
        }
    ]
    print(json.dumps(actual_format, indent=2))
    
    print("\n🔧 MAPPING needed:")
    print("   Hugging Face 'label' -> Our 'class'")
    print("   Hugging Face 'score' -> Our 'confidence'")
    print("   Hugging Face 'box.xmin' -> Our 'box.x_min'")
    print("   Hugging Face 'box.ymin' -> Our 'box.y_min'")
    print("   Hugging Face 'box.xmax' -> Our 'box.x_max'") 
    print("   Hugging Face 'box.ymax' -> Our 'box.y_max'")
    print("   Wrap list in {'detections': [...]} structure")


if __name__ == "__main__":
    print("🧪 Hugging Face API Debug Script")
    print("This script will help identify API integration issues\n")
    
    try:
        # Run the debug analysis
        success = asyncio.run(debug_huggingface_api())
        
        # Show format analysis
        analyze_response_format()
        
        if success:
            print(f"\n✅ Debug analysis completed successfully")
        else:
            print(f"\n❌ Debug analysis encountered issues")
    
    except KeyboardInterrupt:
        print("\n⚠️  Debug interrupted by user")
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        logger.exception("Unexpected debug error")
