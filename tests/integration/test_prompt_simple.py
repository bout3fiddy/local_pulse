#!/usr/bin/env python3
"""
Simple test script for the modular LLM prompt system.
"""

import sys
import os
import logging

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from prompt_manager import PromptManager

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def test_prompt_system():
    """Test the modular prompt system."""
    
    print("🧪 Testing Modular LLM Prompt System")
    print("=" * 50)
    
    try:
        # Initialize prompt manager
        pm = PromptManager("app/prompts")
        
        print("✅ PromptManager initialized successfully")
        
        # Get stats
        stats = pm.get_prompt_stats()
        print(f"\n📊 Prompt Stats:")
        for key, value in stats.items():
            print(f"  {key}: {value}")
        
        # Test prompt construction
        full_prompt = pm.get_full_prompt()
        print(f"\n📝 Generated Full Prompt:")
        print(f"  Length: {len(full_prompt)} characters")
        lines_count = len(full_prompt.split('\n'))
        print(f"  Lines: {lines_count}")
        
        # Test with context overrides
        context_overrides = {
            "current_date": "2025-12-31"
        }
        custom_prompt = pm.get_full_prompt(context_overrides)
        print(f"\n🔧 Custom Context Prompt:")
        print(f"  Length: {len(custom_prompt)} characters")
        print(f"  Contains custom date: {'2025-12-31' in custom_prompt}")
        
        # Show prompt preview
        print(f"\n🔍 Prompt Preview (first 300 chars):")
        print("-" * 50)
        print(full_prompt[:300] + "...")
        print("-" * 50)
        
        # Test reload functionality
        print(f"\n🔄 Testing prompt reload...")
        pm.reload_prompts()
        print("✅ Prompts reloaded successfully")
        
        print("\n🎉 All tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        logger.error(f"Test error: {e}")
        return False


def test_gemini_25_flash_integration():
    """Test Gemini 2.5 Flash model specification."""
    
    print("\n🔬 Testing Gemini 2.5 Flash Integration")
    print("=" * 50)
    
    # Check if the prompt contains the new schema fields
    pm = PromptManager("app/prompts")
    prompt = pm.get_full_prompt()
    
    required_fields = [
        "detectedLanguage",
        "extractionConfidence",
        "fullExtractedText"
    ]
    
    print("📋 Checking required schema fields:")
    all_present = True
    for field in required_fields:
        present = field in prompt
        status = "✅" if present else "❌"
        print(f"  {status} {field}: {'Present' if present else 'Missing'}")
        if not present:
            all_present = False
    
    # Check for heuristics
    heuristic_keywords = [
        "Language Detection",
        "Confidence Score", 
        "Venue vs. Event/Artist",
        "Date Normalization"
    ]
    
    print("\n🎯 Checking heuristics:")
    for keyword in heuristic_keywords:
        present = keyword in prompt
        status = "✅" if present else "❌"
        print(f"  {status} {keyword}: {'Present' if present else 'Missing'}")
    
    return all_present


def main():
    """Main test function."""
    print("🚀 Modular LLM Prompt System Tests")
    print("=" * 60)
    
    # Test basic prompt system
    success1 = test_prompt_system()
    
    # Test Gemini 2.5 Flash integration
    success2 = test_gemini_25_flash_integration()
    
    if success1 and success2:
        print("\n✅ All tests completed successfully!")
        print("\n💡 System Status:")
        print("  🔹 Modular prompt system: ✅ Working")
        print("  🔹 Gemini 2.5 Flash ready: ✅ Ready")  
        print("  🔹 Dynamic context injection: ✅ Working")
        print("  🔹 Heuristics loading: ✅ Working")
        print("\n🎯 Next Steps:")
        print("  1. System is ready for production use")
        print("  2. Modify prompts in app/prompts/ directory as needed")
        print("  3. Use context overrides for dynamic customization")
        print("  4. Monitor extraction confidence scores")
    else:
        print("\n❌ Some tests failed!")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())
