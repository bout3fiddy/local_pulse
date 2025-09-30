"""
Test Different Moondream Detection Prompts

Purpose:
    Compare different object detection prompts to find the most accurate
    one for detecting event posters vs non-event posters.
"""

import base64
import json
import logging
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DETECTION_PROMPTS = [
    "poster",
    "event poster",
    "event poster with date",
    "concert poster",
]

def detect_with_prompt(image_path: str, api_key: str, prompt: str) -> dict:
    """Detect objects using specific prompt."""
    with open(image_path, 'rb') as f:
        image_data = f.read()
    image_b64 = base64.b64encode(image_data).decode('utf-8')
    
    response = requests.post(
        "https://api.moondream.ai/v1/detect",
        headers={"X-Moondream-Auth": api_key, "Content-Type": "application/json"},
        json={"image_url": f"data:image/jpeg;base64,{image_b64}", "object": prompt},
        timeout=30.0
    )
    response.raise_for_status()
    return response.json()

def main():
    api_key = os.getenv('MOONDREAM_API_KEY')
    
    # Test on the problematic image
    test_image = "images/6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
    
    print("\n" + "="*70)
    print("TESTING DETECTION PROMPTS")
    print("="*70)
    print(f"\nImage: {test_image}\n")
    
    results = {}
    for prompt in DETECTION_PROMPTS:
        logger.info(f"🧪 Testing prompt: '{prompt}'")
        time.sleep(0.5)
        result = detect_with_prompt(test_image, api_key, prompt)
        num_objects = len(result.get("objects", []))
        results[prompt] = result
        logger.info(f"   → Found {num_objects} object(s)")
    
    print("\n" + "="*70)
    print("RESULTS SUMMARY")
    print("="*70)
    for prompt, result in results.items():
        num = len(result.get("objects", []))
        print(f"\n'{prompt}': {num} object(s)")
        if num > 0:
            for i, obj in enumerate(result["objects"], 1):
                print(f"  Object {i}: bbox coverage = {(obj['x_max']-obj['x_min'])*(obj['y_max']-obj['y_min']):.2%}")
    
    print("="*70 + "\n")

if __name__ == "__main__":
    main()

