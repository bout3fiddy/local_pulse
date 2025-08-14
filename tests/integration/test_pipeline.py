#!/usr/bin/env python3
"""
Test script for the Event Poster Processing Pipeline.

This script demonstrates how to use the pipeline to process event poster images.
"""

import os
import sys
import json
from pathlib import Path
from pipeline import EventPosterPipeline
from config import Config
from utils import validate_image_file, create_debug_image
import cv2
import numpy as np

def test_pipeline_with_sample_image(image_path: str):
    """
    Test the pipeline with a sample image.
    
    Args:
        image_path: Path to the test image
    """
    print(f"Testing pipeline with image: {image_path}")
    print("=" * 50)
    
    # Validate image file
    if not validate_image_file(image_path):
        print(f"Error: Invalid image file: {image_path}")
        return
    
    # Initialize pipeline
    pipeline = EventPosterPipeline()
    
    # Check configuration
    if not Config.validate_config():
        print("Warning: Some API keys are missing. Pipeline may not work correctly.")
        print("Please set the following environment variables:")
        print("- GOOGLE_API_KEY")
        print("- REPLICATE_API_TOKEN")
        print("- HUGGINGFACE_API_TOKEN")
        print()
    
    try:
        # Process the image
        print("Processing image...")
        result = pipeline.process_image(image_path)
        
        # Display results
        print("\nResults:")
        print("-" * 30)
        
        if result.get('error'):
            print(f"Error: {result['error']}")
            return
        
        total_posters = result.get('total_posters', 0)
        events = result.get('events', [])
        
        print(f"Total posters detected: {total_posters}")
        print(f"Events extracted: {len(events)}")
        print()
        
        for i, event in enumerate(events, 1):
            print(f"Event {i}:")
            print(f"  Title: {event.get('title', 'N/A')}")
            print(f"  Artists: {', '.join(event.get('artists', []))}")
            print(f"  Venue: {event.get('venue', 'N/A')}")
            print(f"  Date: {event.get('date', 'N/A')}")
            print(f"  Time: {event.get('time', 'N/A')}")
            print(f"  Language: {event.get('language', 'N/A')}")
            print(f"  Confidence: {event.get('confidence', 0.0):.2f}")
            print()
        
        # Save results to JSON file
        output_file = f"results_{Path(image_path).stem}.json"
        with open(output_file, 'w') as f:
            json.dump(result, f, indent=2)
        print(f"Results saved to: {output_file}")
        
    except Exception as e:
        print(f"Error during processing: {e}")
        import traceback
        traceback.print_exc()

def test_individual_steps(image_path: str):
    """
    Test individual pipeline steps for debugging.
    
    Args:
        image_path: Path to the test image
    """
    print(f"Testing individual pipeline steps with: {image_path}")
    print("=" * 50)
    
    pipeline = EventPosterPipeline()
    
    try:
        # Step 1: Poster Detection
        print("Step 1: Testing poster detection...")
        poster_images = pipeline._detect_posters(image_path)
        print(f"Detected {len(poster_images)} poster(s)")
        
        # Step 2: Perspective Correction
        if poster_images:
            print("\nStep 2: Testing perspective correction...")
            corrected_images = []
            for i, poster_img in enumerate(poster_images):
                corrected = pipeline._correct_perspective(poster_img)
                corrected_images.append(corrected)
                print(f"  Poster {i+1}: Corrected")
            
            # Step 3: OCR
            print("\nStep 3: Testing OCR...")
            for i, corrected_img in enumerate(corrected_images):
                text = pipeline._extract_text(corrected_img)
                print(f"  Poster {i+1} text: {text[:100]}...")
                
                # Step 4: Data Extraction
                if text.strip():
                    print(f"\nStep 4: Testing data extraction for poster {i+1}...")
                    event_data = pipeline._extract_event_data(text)
                    if event_data:
                        print(f"  Extracted data: {json.dumps(event_data, indent=2)}")
                    else:
                        print("  No event data extracted")
        
    except Exception as e:
        print(f"Error during step testing: {e}")
        import traceback
        traceback.print_exc()

def create_sample_test_image():
    """
    Create a sample test image with text for testing.
    """
    print("Creating sample test image...")
    
    # Create a simple image with text
    img = cv2.imread('sample_poster.jpg') if os.path.exists('sample_poster.jpg') else None
    
    if img is None:
        # Create a blank image
        img = np.ones((600, 800, 3), dtype=np.uint8) * 255
        
        # Add some text-like rectangles (simulating a poster)
        cv2.rectangle(img, (50, 50), (750, 150), (200, 200, 200), -1)  # Title area
        cv2.rectangle(img, (50, 200), (750, 300), (180, 180, 180), -1)  # Artist area
        cv2.rectangle(img, (50, 350), (750, 450), (160, 160, 160), -1)  # Venue area
        cv2.rectangle(img, (50, 500), (750, 550), (140, 140, 140), -1)  # Date/time area
        
        # Save the sample image
        cv2.imwrite('sample_poster.jpg', img)
        print("Created sample_poster.jpg")
    
    return 'sample_poster.jpg'

def main():
    """Main test function."""
    print("Event Poster Processing Pipeline - Test Script")
    print("=" * 60)
    
    # Check if image path is provided as argument
    if len(sys.argv) > 1:
        image_path = sys.argv[1]
    else:
        # Create or use sample image
        image_path = create_sample_test_image()
    
    # Test the complete pipeline
    test_pipeline_with_sample_image(image_path)
    
    print("\n" + "=" * 60)
    print("Testing individual steps...")
    test_individual_steps(image_path)

if __name__ == "__main__":
    main()