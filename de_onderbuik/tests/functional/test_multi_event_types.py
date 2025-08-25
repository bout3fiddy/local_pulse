"""
Test intelligent query builder with different event types.

Demonstrates how the system handles:
- Music events (artists, bands)
- Sports events (athletes, teams) 
- Conferences (speakers, topics)
- Workshops (instructors, curriculum)
- Exhibitions (artists, galleries)
- Food events (chefs, vendors)
"""
import asyncio
from pathlib import Path
import json
import sys
import os
from datetime import datetime

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.clients.search.intelligent_query_builder import IntelligentQueryBuilder


async def test_music_event():
    """Test query building for music events."""
    print("=== Testing Music Event ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    context = {
        "event_name": "ELEKTRON LONGING RESILIENCE",
        "artists": ["THE BUG CLUB", "BOWL", "CROWS"],
        "venue": "VOGELFREI UTRECHT",
        "location": "Utrecht",
        "genre_hint": "indie rock electronic"
    }
    
    # Test context detection
    detected_types = query_builder.detect_entity_types_from_context(context)
    print(f"Detected entity types: {detected_types}")
    
    # Test artist enrichment
    artist_queries = await query_builder.build_enrichment_queries(
        entity_name="THE BUG CLUB",
        entity_type="artist",
        context=context
    )
    
    print(f"Generated {len(artist_queries)} artist queries:")
    for query in artist_queries[:5]:  # Show first 5
        print(f"  {query['goal']}: {query['query']}")
    
    return {"type": "music", "detected_types": detected_types, "queries": artist_queries}


async def test_sports_event():
    """Test query building for sports events."""
    print("\n=== Testing Sports Event ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    context = {
        "event_name": "Champions League Final",
        "teams": ["Real Madrid", "Manchester City"],
        "sport": "football",
        "venue": "Wembley Stadium",
        "location": "London",
        "tournament": "Champions League"
    }
    
    detected_types = query_builder.detect_entity_types_from_context(context)
    print(f"Detected entity types: {detected_types}")
    
    # Test team enrichment
    team_queries = await query_builder.build_enrichment_queries(
        entity_name="Real Madrid",
        entity_type="sports_team",
        context=context
    )
    
    print(f"Generated {len(team_queries)} sports team queries:")
    for query in team_queries[:5]:
        print(f"  {query['goal']}: {query['query']}")
    
    # Test athlete enrichment
    athlete_queries = await query_builder.build_enrichment_queries(
        entity_name="Kylian Mbappé",
        entity_type="athlete",
        context=context
    )
    
    print(f"Generated {len(athlete_queries)} athlete queries:")
    for query in athlete_queries[:3]:
        print(f"  {query['goal']}: {query['query']}")
    
    return {"type": "sports", "detected_types": detected_types, "team_queries": team_queries, "athlete_queries": athlete_queries}


async def test_conference_event():
    """Test query building for conference events."""
    print("\n=== Testing Conference Event ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    context = {
        "event_name": "AI Research Summit 2025",
        "speakers": ["Dr. Sarah Chen", "Prof. Michael Rodriguez"],
        "topics": ["machine learning", "neural networks", "AI ethics"],
        "venue": "Convention Center Amsterdam",
        "location": "Amsterdam",
        "conference_type": "academic"
    }
    
    detected_types = query_builder.detect_entity_types_from_context(context)
    print(f"Detected entity types: {detected_types}")
    
    # Test speaker enrichment
    speaker_queries = await query_builder.build_enrichment_queries(
        entity_name="Dr. Sarah Chen",
        entity_type="speaker",
        context=context
    )
    
    print(f"Generated {len(speaker_queries)} speaker queries:")
    for query in speaker_queries:
        print(f"  {query['goal']}: {query['query']}")
    
    return {"type": "conference", "detected_types": detected_types, "queries": speaker_queries}


async def test_workshop_event():
    """Test query building for workshop events."""
    print("\n=== Testing Workshop Event ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    context = {
        "event_name": "Advanced Python Programming Workshop",
        "instructor": "Jane Smith",
        "topics": ["async programming", "performance optimization", "testing"],
        "venue": "Tech Hub Utrecht",
        "location": "Utrecht",
        "skill_level": "advanced"
    }
    
    detected_types = query_builder.detect_entity_types_from_context(context)
    print(f"Detected entity types: {detected_types}")
    
    # Test instructor enrichment  
    instructor_queries = await query_builder.build_enrichment_queries(
        entity_name="Jane Smith",
        entity_type="speaker",  # Use speaker type for instructors
        context=context
    )
    
    print(f"Generated {len(instructor_queries)} instructor queries:")
    for query in instructor_queries:
        print(f"  {query['goal']}: {query['query']}")
    
    return {"type": "workshop", "detected_types": detected_types, "queries": instructor_queries}


async def test_exhibition_event():
    """Test query building for art exhibitions."""
    print("\n=== Testing Exhibition Event ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    context = {
        "event_name": "Modern Dutch Masters Exhibition",
        "artists": ["Piet Mondrian", "Vincent van Gogh", "Johannes Vermeer"],
        "venue": "Rijksmuseum",
        "location": "Amsterdam",
        "art_period": "modern",
        "gallery": "main hall"
    }
    
    detected_types = query_builder.detect_entity_types_from_context(context)
    print(f"Detected entity types: {detected_types}")
    
    # Test artist enrichment for exhibition
    artist_queries = await query_builder.build_enrichment_queries(
        entity_name="Piet Mondrian",
        entity_type="artist",  # Will get art-focused queries vs music-focused
        context=context
    )
    
    print(f"Generated {len(artist_queries)} exhibition artist queries:")
    for query in artist_queries[:5]:
        print(f"  {query['goal']}: {query['query']}")
    
    return {"type": "exhibition", "detected_types": detected_types, "queries": artist_queries}


async def test_food_event():
    """Test query building for food events."""
    print("\n=== Testing Food Event ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    context = {
        "event_name": "Utrecht Food Festival",
        "vendors": ["Chef Marco's Pizza", "Thai Garden", "Local Brewery"],
        "cuisine": ["Italian", "Thai", "Dutch"],
        "venue": "Central Square",
        "location": "Utrecht",
        "food_type": "street food"
    }
    
    detected_types = query_builder.detect_entity_types_from_context(context)
    print(f"Detected entity types: {detected_types}")
    
    # Test food vendor enrichment
    vendor_queries = await query_builder.build_enrichment_queries(
        entity_name="Chef Marco's Pizza",
        entity_type="food_event",
        context=context
    )
    
    print(f"Generated {len(vendor_queries)} food vendor queries:")
    for query in vendor_queries:
        print(f"  {query['goal']}: {query['query']}")
    
    return {"type": "food", "detected_types": detected_types, "queries": vendor_queries}


async def test_multi_source_queries_by_type():
    """Test multi-source queries for different entity types."""
    print("\n=== Testing Multi-Source Queries by Type ===")
    
    query_builder = IntelligentQueryBuilder(llm_client=None)
    
    test_cases = [
        {
            "name": "Musical Artist",
            "entity": "Radiohead",
            "type": "artist",
            "sources": ["spotify", "bandcamp", "musicbrainz", "last.fm"]
        },
        {
            "name": "Football Player", 
            "entity": "Lionel Messi",
            "type": "athlete",
            "sources": ["espn", "sports_reference", "official_league", "wikipedia"]
        },
        {
            "name": "Academic Speaker",
            "entity": "Dr. Fei-Fei Li",
            "type": "speaker", 
            "sources": ["linkedin", "google_scholar", "university", "wikipedia"]
        }
    ]
    
    results = {}
    
    for case in test_cases:
        queries = await query_builder.build_multi_source_queries(
            entity_name=case["entity"],
            entity_type=case["type"],
            sources=case["sources"]
        )
        
        print(f"\n{case['name']} ({case['entity']}):")
        for query in queries:
            print(f"  {query.get('source', query.get('goal'))}: {query['query']}")
        
        results[case["name"]] = queries
    
    return results


async def main():
    """Run all multi-event type tests."""
    print("🚀 Testing Intelligent Query Builder with Multiple Event Types")
    
    results = {}
    
    # Test different event types
    results["music"] = await test_music_event()
    results["sports"] = await test_sports_event()
    results["conference"] = await test_conference_event()
    results["workshop"] = await test_workshop_event()
    results["exhibition"] = await test_exhibition_event()
    results["food"] = await test_food_event()
    results["multi_source"] = await test_multi_source_queries_by_type()
    
    # Save comprehensive results using standardized output
    sys.path.append(str(Path(__file__).parent.parent))
    from utils import save_test_output
    
    comprehensive_data = {
        "test_summary": {
            "event_types_tested": list(results.keys()),
            "total_queries_generated": sum(
                len(result.get("queries", [])) for result in results.values() 
                if isinstance(result, dict) and "queries" in result
            )
        },
        "results": results
    }
    
    output_file = save_test_output(
        data=comprehensive_data,
        category="workflows",
        filename="comprehensive_event_type_tests.json",
        test_name="test_multi_event_types_main",
        subcategory="multi_event_types"
    )
    
    print("\n✅ All multi-event type tests completed!")
    print(f"   - Event types tested: {len(results)}")
    print(f"   - Results saved to: {output_file}")
    
    # Show summary of entity type detection
    print(f"\n📊 Entity Type Detection Summary:")
    for event_type, result in results.items():
        if isinstance(result, dict) and "detected_types" in result:
            print(f"   - {event_type}: {result['detected_types']}")


if __name__ == "__main__":
    asyncio.run(main())