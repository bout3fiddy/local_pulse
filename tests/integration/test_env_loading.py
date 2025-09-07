#!/usr/bin/env python3
"""
Environment Loading Validation Tests

Purpose:
    Verify that environment variables are properly loaded from .env file
    for both application code and test infrastructure.

Critical Components:
    - Dotenv loading verification
    - API key accessibility validation
    - Environment variable presence checks

Example Usage:
    pytest tests/integration/test_env_loading.py -v
"""

import os
import pytest
from dotenv import load_dotenv

def test_dotenv_loading():
    """Test that dotenv loading works correctly."""
    # This should already be loaded by conftest.py, but let's verify
    load_dotenv()
    
    # Check if we can access environment variables
    env_vars_to_check = [
        'OPENROUTER_API_KEY',
        'TAVILY_API_KEY',
        'GOOGLE_APPLICATION_CREDENTIALS'
    ]
    
    found_vars = []
    missing_vars = []
    
    for var in env_vars_to_check:
        value = os.getenv(var)
        if value:
            found_vars.append(var)
            print(f"✅ Found {var}: {value[:10]}..." if len(value) > 10 else f"✅ Found {var}: {value}")
        else:
            missing_vars.append(var)
            print(f"❌ Missing {var}")
    
    # We should have at least one API key available
    assert len(found_vars) > 0, f"No environment variables found. Missing: {missing_vars}"
    
    print(f"\n📊 Environment Summary:")
    print(f"   - Found: {len(found_vars)} variables")
    print(f"   - Missing: {len(missing_vars)} variables")
    print(f"   - Found vars: {found_vars}")
    if missing_vars:
        print(f"   - Missing vars: {missing_vars}")

def test_openrouter_api_key_available():
    """Test that OpenRouter API key is available for real API testing."""
    api_key = os.getenv('OPENROUTER_API_KEY')
    
    if api_key:
        print(f"✅ OpenRouter API key available: {api_key[:15]}...")
        assert api_key.startswith('sk-or-v1-'), f"Invalid OpenRouter API key format: {api_key[:20]}..."
        assert len(api_key) > 20, f"OpenRouter API key seems too short: {len(api_key)} characters"
    else:
        pytest.skip("OpenRouter API key not available - skipping real API tests")

def test_tavily_api_key_available():
    """Test that Tavily API key is available for enrichment testing."""
    api_key = os.getenv('TAVILY_API_KEY')
    
    if api_key:
        print(f"✅ Tavily API key available: {api_key[:15]}...")
        assert api_key.startswith('tvly-'), f"Invalid Tavily API key format: {api_key[:20]}..."
        assert len(api_key) > 10, f"Tavily API key seems too short: {len(api_key)} characters"
    else:
        pytest.skip("Tavily API key not available - skipping enrichment tests")

def test_google_credentials_available():
    """Test that Google credentials are available for Places API testing."""
    creds_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
    
    if creds_path:
        print(f"✅ Google credentials path available: {creds_path}")
        # Check if the file exists
        from pathlib import Path
        creds_file = Path(creds_path)
        if creds_file.exists():
            print(f"✅ Google credentials file exists")
        else:
            print(f"⚠️ Google credentials path set but file not found: {creds_path}")
    else:
        pytest.skip("Google credentials not available - skipping Google API tests")

def test_environment_ready_for_integration_tests():
    """Test that we have sufficient environment setup for integration tests."""
    required_for_full_testing = [
        'OPENROUTER_API_KEY',
        'TAVILY_API_KEY'
    ]
    
    available_keys = []
    for key in required_for_full_testing:
        if os.getenv(key):
            available_keys.append(key)
    
    print(f"\n🔑 API Keys Status:")
    for key in required_for_full_testing:
        status = "✅" if key in available_keys else "❌"
        print(f"   {status} {key}")
    
    if len(available_keys) >= 1:
        print(f"\n✅ Environment ready for integration testing with {len(available_keys)}/{len(required_for_full_testing)} API keys")
        assert len(available_keys) >= 1, "Environment ready for integration testing"
    else:
        print(f"\n⚠️ Limited integration testing - only {len(available_keys)}/{len(required_for_full_testing)} API keys available")
        assert len(available_keys) >= 1, f"Insufficient API keys for integration testing: {available_keys}"

if __name__ == "__main__":
    print("Testing environment variable loading...")
    test_dotenv_loading()
    test_openrouter_api_key_available()
    test_tavily_api_key_available()
    test_google_credentials_available()
    test_environment_ready_for_integration_tests()
    print("✅ All environment tests passed!")
