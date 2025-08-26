#!/usr/bin/env python3
"""
Test fresh processing with a different image to demonstrate full enrichment.
"""

import asyncio
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.agent.agents.image_processing import ImageProcessingAgent
from de_onderbuik.agent.agents.enrichment_orchestrator import EnrichmentOrchestratorAgent
from de_onderbuik.agent.core.protocols import AgentTask

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = get_logger(__name__)

async def test_with_mock_data():
    """Test enrichment with properly structured mock data."""
    
    print("🧪 TESTING V2 ENRICHMENT WITH PROPER EVENT DATA")
    print("=" * 60)
    
    # Create proper mock event data (simulating successful image processing)
    mock_raw_event_data = {
        'id': 'mock_event_12345',
        'extractedData': [
            {
                'event_name': 'ELEKTRON LONGING RESILIENCE',
                'date_time': '31 okt + 01 nov, 20:00 - 01:00',
                'venue_name': 'VOGELFREI UTRECHT', 
                'location': 'UTRECHT',
                'artists': [
                    'THE BUG CLUB',
                    'BOWL',
                    'CROWS', 
                    'DAUFØDT',
                    'FEMME FUGAZI'
                ],
                'price': 'Entry fee applies',
                'description': 'Electronic music event with multiple artists',
                'confidence': 0.85
            }
        ],
        'processingStatus': 'extracted',
        'createdAt': '2025-08-25T14:00:00Z'
    }
    
    print("📊 MOCK RAW EVENT DATA:")
    print("-" * 30)
    print(json.dumps(mock_raw_event_data['extractedData'][0], indent=2))
    
    # Initialize enrichment agent
    enrichment_agent = EnrichmentOrchestratorAgent()
    
    # Create enrichment task
    enrichment_task = AgentTask(
        task_id="test_proper_enrichment",
        capability="coordinate_dynamic_enrichment",
        payload={
            'raw_event_id': 'mock_event_12345',
            'extracted_data': mock_raw_event_data['extractedData'],
            'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
        }
    )
    
    print("\n🌟 RUNNING ENRICHMENT ORCHESTRATION...")
    print("⏳ This will perform entity recognition, web search, and synthesis...")
    
    # Execute enrichment
    result = await enrichment_agent.execute(enrichment_task)
    
    if result.status.value == "success":
        print("\n✅ ENRICHMENT SUCCESSFUL!")
        print("=" * 40)
        
        # Display results
        enriched_id = result.result.get('enriched_event_id')
        entities_processed = result.result.get('entities_processed', 0)
        execution_time = result.result.get('enrichment_time_ms', 0)
        stats = result.result.get('orchestrator_stats', {})
        
        print(f"📊 Enriched Event ID: {enriched_id}")
        print(f"🎯 Entities Processed: {entities_processed}")
        print(f"⏱️ Execution Time: {execution_time:.1f}ms")
        print()
        print("📈 ENRICHMENT STATISTICS:")
        print(f"   - Total enrichments: {stats.get('total_enrichments', 0)}")
        print(f"   - Successful enrichments: {stats.get('successful_enrichments', 0)}")
        print(f"   - Venues enriched: {stats.get('venues_enriched', 0)}")
        print(f"   - Artists enriched: {stats.get('artists_enriched', 0)}")
        print(f"   - Search operations: {stats.get('search_operations', 0)}")
        print(f"   - Synthesis operations: {stats.get('synthesis_operations', 0)}")
        
        # Show what enrichment accomplished
        print("\n🔍 WHAT HAPPENED DURING ENRICHMENT:")
        print("-" * 40)
        if stats.get('search_operations', 0) > 0:
            print("✅ Web searches performed for entities")
            print("✅ Entity information gathered from web")
        if stats.get('synthesis_operations', 0) > 0:
            print("✅ LLM synthesis performed on search results")
            print("✅ Structured entity data created")
        if stats.get('venues_enriched', 0) > 0:
            print(f"✅ {stats.get('venues_enriched', 0)} venue(s) enriched with address/details")
        if stats.get('artists_enriched', 0) > 0:
            print(f"✅ {stats.get('artists_enriched', 0)} artist(s) enriched with genre/bio data")
        
        # Save the results
        enrichment_results = {
            'input_data': mock_raw_event_data,
            'enrichment_output': {
                'enriched_event_id': enriched_id,
                'entities_processed': entities_processed,
                'execution_time_ms': execution_time,
                'orchestrator_stats': stats
            },
            'demonstration': 'This shows V2 enrichment working with proper event data'
        }
        
        output_file = f"enrichment_demonstration_{enriched_id}.json"
        with open(output_file, 'w') as f:
            json.dump(enrichment_results, f, indent=2, default=str)
        
        print(f"\n💾 Full results saved to: {output_file}")
        
        return True
    else:
        print(f"❌ ENRICHMENT FAILED: {result.error}")
        return False

async def show_entity_recognition():
    """Show what entity recognition finds in proper event data."""
    
    print("\n" + "🔍 ENTITY RECOGNITION DEMONSTRATION")
    print("=" * 50)
    
    from de_onderbuik.agent.agents.entity_recognition import EntityRecognitionAgent
    
    # Sample event data
    sample_data = {
        'extractedData': [
            {
                'event_name': 'JAZZ NIGHT AT PARADISO',
                'venue_name': 'PARADISO AMSTERDAM',
                'location': 'AMSTERDAM',
                'artists': ['MILES DAVIS TRIBUTE', 'JOHN COLTRANE ENSEMBLE'],
                'confidence': 0.9
            }
        ]
    }
    
    entity_agent = EntityRecognitionAgent()
    
    task = AgentTask(
        task_id="demo_entity_recognition",
        capability="identify_enrichable_entities",
        payload={'raw_event_data': sample_data}
    )
    
    result = await entity_agent.execute(task)
    
    if result.status.value == "success":
        entities = result.result.get('entities', [])
        print(f"🎯 Found {len(entities)} entities:")
        
        for i, entity in enumerate(entities, 1):
            print(f"   {i}. {entity.get('entity_name', 'Unknown')} ({entity.get('entity_type', 'unknown')})")
        
        print("\n✅ These entities would then be enriched with:")
        print("   - Venue: Address, capacity, website, phone")
        print("   - Artists: Genres, biography, social media, popularity")
    else:
        print(f"❌ Entity recognition failed: {result.error}")

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    
    async def run_demonstration():
        print("🚀 V2 ENRICHMENT SYSTEM DEMONSTRATION")
        print("This shows what happens when enrichment works properly")
        print()
        
        # Test 1: Entity recognition
        await show_entity_recognition()
        
        # Test 2: Full enrichment with proper data
        success = await test_with_mock_data()
        
        if success:
            print("\n" + "🎉 ENRICHMENT DEMONSTRATION COMPLETE!")
            print("✅ V2 system successfully processes events and enriches them")
        else:
            print("\n❌ Enrichment demonstration failed")
    
    asyncio.run(run_demonstration())