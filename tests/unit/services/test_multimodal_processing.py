#!/usr/bin/env python3
"""
Multimodal Processing Test - LLM Analysis

Test suite to verify multimodal poster analysis functionality.
Tests that the 6ED7 image produces the expected event extraction.

Usage:
    pytest tests/test_multimodal_processing.py

@author: Local Pulse Team
@version: 1.0.0
"""

import asyncio
import sys
import os
from pathlib import Path

# Add parent directory to path for importing local_pulse
sys.path.insert(0, str(Path(__file__).parent.parent))

import local_pulse


def test_multimodal_processing():
    """
    Test multimodal processing with 6ED7 image.
    
    Tests that the multimodal analysis pipeline runs successfully and extracts
    reasonable event data (event name, venue, artists, confidence > 0.5).
    
    @raises AssertionError: If any test validation fails
    """
    # Test image path
    test_image_path = Path(__file__).parent.parent.parent / "fixtures" / "images" / "6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
    
    # Assert test image exists
    assert test_image_path.exists(), f"Test image not found: {test_image_path}"
    
    # Run multimodal analysis using synchronous wrapper
    result = local_pulse.analyze_poster_sync(str(test_image_path))
    
    # Print the full JSON result for inspection
    print("\n" + "="*80)
    print("🔍 OPENROUTER ANALYSIS RESULT:")
    print("="*80)
    import json
    print(json.dumps(result, indent=2, default=str))
    print("="*80)
    
    # Assert analysis succeeded
    assert result.get("success", False), f"Analysis failed: {result.get('error', 'Unknown error')}"
    
    events = result.get("events", [])
    total_analyzed = result.get("total_posters_analyzed", 0)
    successful_extractions = result.get("successful_extractions", 0)

    # Assert that analysis was attempted
    assert total_analyzed > 0, "No posters were analyzed"
    
    # Print events for inspection
    if events:
        print(f"\n📊 EXTRACTED EVENTS ({len(events)}):")
        for i, event in enumerate(events):
            print(f"\nEvent {i+1}:")
            print(f"  Name: {event.get('eventName', 'N/A')}")
            print(f"  Venue: {event.get('venue', {}).get('name', 'N/A')}")
            print(f"  Artists: {len(event.get('artists', []))} found")
            print(f"  Confidence: {event.get('extractionConfidence', 0.0):.3f}")
            print(f"  Date: {event.get('date', {}).get('rawText', 'N/A')}")
    else:
        print(f"\n⚠️ NO EVENTS EXTRACTED")
    
    print(f"\n📈 PROCESSING METRICS:")
    print(f"  Total posters analyzed: {total_analyzed}")
    print(f"  Successful extractions: {successful_extractions}")
    print(f"  Processing time: {result.get('processing_time_seconds', 'N/A')}s")
    
    # Strict validation - should FAIL if no meaningful data extracted
    assert total_analyzed > 0, "No posters were analyzed - analysis pipeline failed"
    assert len(events) > 0, "No events extracted from image - multimodal analysis failed"
    
    # Get first event for detailed validation
    event = events[0]
    
    # Extract event details
    event_name = event.get("eventName", "")
    venue = event.get("venue", {})
    venue_name = venue.get("name", "")
    artists = event.get("artists", [])
    confidence = event.get("extractionConfidence", 0.0)
    
    # Print detailed event data
    print(f"\n🎯 VALIDATING FIRST EVENT:")
    print(f"  Event Name: '{event_name}'")
    print(f"  Venue Name: '{venue_name}'") 
    print(f"  Artists Count: {len(artists)}")
    print(f"  Artists: {artists[:3] if artists else []}")  # Show first 3
    print(f"  Confidence: {confidence:.3f}")
    
    # Strict validation assertions - these should cause test to FAIL if data quality is poor
    assert event_name and event_name.strip() and event_name != "N/A", f"Event name missing/invalid: '{event_name}'"
    assert len(artists) > 0, f"No artists found in event - should have at least one"
    assert venue_name and venue_name.strip() and venue_name != "N/A", f"Venue name missing/invalid: '{venue_name}'"
    assert confidence >= 0.5, f"Extraction confidence too low: {confidence:.3f} (minimum 0.5)"
    
    # Additional quality checks
    assert len(event_name) >= 3, f"Event name too short: '{event_name}' (minimum 3 chars)"
    assert len(venue_name) >= 3, f"Venue name too short: '{venue_name}' (minimum 3 chars)"
    
    # Check that we have meaningful artist names
    meaningful_artists = [a for a in artists if a and len(a.strip()) >= 2]
    assert len(meaningful_artists) > 0, f"No meaningful artist names found: {artists}"
    
    # Assert processing metrics are reasonable
    processing_time = result.get("processing_time_seconds")
    if processing_time is not None:
        assert processing_time > 0, "Processing time should be positive"
        assert processing_time < 300, "Processing time too long (>5min)"

