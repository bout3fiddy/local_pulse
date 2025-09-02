#!/usr/bin/env python3
"""Test font protection endpoints.

This script tests that your font protection is working correctly.

Usage:
    poetry run python scripts/test_font_protection.py
"""

import requests
import sys
from pathlib import Path
import hashlib


def test_font_protection(base_url: str = "http://localhost:8000"):
    """Test font protection endpoints.
    
    @param base_url: Base URL of your application
    @type base_url: str
    """
    print("=" * 60)
    print("Testing Font Protection")
    print("=" * 60)
    print(f"Base URL: {base_url}\n")
    
    tests_passed = 0
    tests_failed = 0
    
    # Test 1: CSS endpoint without referer (should fail)
    print("Test 1: CSS endpoint without referer...")
    try:
        response = requests.get(f"{base_url}/api/fonts/berkeley-mono.css")
        if response.status_code == 403:
            print("✅ PASS: Correctly rejected request without referer")
            tests_passed += 1
        else:
            print(f"❌ FAIL: Expected 403, got {response.status_code}")
            tests_failed += 1
    except Exception as e:
        print(f"❌ ERROR: {e}")
        tests_failed += 1
    
    # Test 2: CSS endpoint with valid referer
    print("\nTest 2: CSS endpoint with valid referer...")
    try:
        headers = {"Referer": f"{base_url}/"}
        response = requests.get(
            f"{base_url}/api/fonts/berkeley-mono.css",
            headers=headers
        )
        if response.status_code == 200:
            if "@font-face" in response.text and "Berkeley Mono" in response.text:
                print("✅ PASS: CSS served correctly with valid referer")
                tests_passed += 1
            else:
                print("❌ FAIL: CSS content incorrect")
                tests_failed += 1
        else:
            print(f"❌ FAIL: Expected 200, got {response.status_code}")
            tests_failed += 1
    except Exception as e:
        print(f"❌ ERROR: {e}")
        tests_failed += 1
    
    # Test 3: Font file without referer (should fail)
    print("\nTest 3: Font file without referer...")
    try:
        response = requests.get(
            f"{base_url}/api/fonts/font/berkeley-mono-regular"
        )
        if response.status_code == 403:
            print("✅ PASS: Correctly rejected font request without referer")
            tests_passed += 1
        else:
            print(f"❌ FAIL: Expected 403, got {response.status_code}")
            tests_failed += 1
    except Exception as e:
        print(f"❌ ERROR: {e}")
        tests_failed += 1
    
    # Test 4: Font file with valid referer
    print("\nTest 4: Font file with valid referer...")
    try:
        headers = {"Referer": f"{base_url}/"}
        response = requests.get(
            f"{base_url}/api/fonts/font/berkeley-mono-regular",
            headers=headers
        )
        if response.status_code == 200:
            # Check if it's actually a font file
            if len(response.content) > 1000 and response.content[:4] == b'wOF2':
                print(f"✅ PASS: Font served correctly ({len(response.content):,} bytes)")
                tests_passed += 1
            else:
                print("❌ FAIL: Response doesn't appear to be a font file")
                tests_failed += 1
        elif response.status_code == 404:
            print("⚠️  SKIP: Font file not found (may not be set up yet)")
        else:
            print(f"❌ FAIL: Expected 200, got {response.status_code}")
            tests_failed += 1
    except Exception as e:
        print(f"❌ ERROR: {e}")
        tests_failed += 1
    
    # Test 5: Invalid font name (should fail)
    print("\nTest 5: Invalid font name...")
    try:
        headers = {"Referer": f"{base_url}/"}
        response = requests.get(
            f"{base_url}/api/fonts/font/invalid-font",
            headers=headers
        )
        if response.status_code == 404:
            print("✅ PASS: Correctly rejected invalid font name")
            tests_passed += 1
        else:
            print(f"❌ FAIL: Expected 404, got {response.status_code}")
            tests_failed += 1
    except Exception as e:
        print(f"❌ ERROR: {e}")
        tests_failed += 1
    
    # Test 6: Check headers
    print("\nTest 6: Security headers...")
    try:
        headers = {"Referer": f"{base_url}/"}
        response = requests.get(
            f"{base_url}/api/fonts/berkeley-mono.css",
            headers=headers
        )
        security_headers = {
            "Cache-Control": "private",
            "X-Content-Type-Options": "nosniff"
        }
        
        all_good = True
        for header, expected in security_headers.items():
            if header in response.headers:
                if expected in response.headers[header]:
                    print(f"  ✅ {header}: {response.headers[header]}")
                else:
                    print(f"  ❌ {header}: Expected '{expected}', got '{response.headers[header]}'")
                    all_good = False
            else:
                print(f"  ❌ Missing header: {header}")
                all_good = False
        
        if all_good:
            tests_passed += 1
        else:
            tests_failed += 1
    except Exception as e:
        print(f"❌ ERROR: {e}")
        tests_failed += 1
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"✅ Passed: {tests_passed}")
    print(f"❌ Failed: {tests_failed}")
    
    if tests_failed == 0:
        print("\n🎉 All tests passed! Your font protection is working correctly.")
        return True
    else:
        print(f"\n⚠️  {tests_failed} test(s) failed. Please check your configuration.")
        return False


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Test font protection")
    parser.add_argument(
        "--url",
        default="http://localhost:8000",
        help="Base URL of your application"
    )
    
    args = parser.parse_args()
    
    success = test_font_protection(args.url)
    sys.exit(0 if success else 1)
