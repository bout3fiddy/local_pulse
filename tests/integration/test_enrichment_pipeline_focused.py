#!/usr/bin/env python3
"""
Focused Enrichment Pipeline Test

Purpose:
    Specifically test the enrichment pipeline with detailed entity detection
    and enrichment process logging. Uses real APIs to validate enrichment quality.

Critical Components:
    - Entity detection from extracted event data
    - Step-by-step enrichment pipeline execution
    - Detailed logging of enrichment inputs/outputs
    - Real API calls with verbose response analysis

Navigation Guide:
    1. Raw poster processing (lines 50-100)
    2. Entity detection (lines 101-150)
    3. Enrichment pipeline execution (lines 151-250)
    4. Enrichment result analysis (lines 251-300)

Design Decisions:
    - Focus only on enrichment pipeline
    - Use separate test database
    - Maximum verbosity for enrichment process
    - Real API calls with detailed cost tracking

Dependencies:
    - Requires: OPENROUTER_API_KEY, TAVILY_API_KEY, GOOGLE_APPLICATION_CREDENTIALS
    - Uses: tests/example/example_image.JPG
    - External: Real enrichment APIs

Example Usage:
    poetry run python tests/integration/test_enrichment_pipeline_focused.py
    
Performance Notes:
    - Enrichment focus: 2-10 seconds
    - Cost per enrichment: $0.00-0.05
    - Detailed API logging included
"""

import os
import asyncio
import base64
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Import the modules we need
from de_onderbuik_v4.core.extraction.unified import UnifiedExtractor, ExtractionMode
from de_onderbuik_v4.core.enrichment.resilient_enrichment import ResilientEnrichmentPipeline, EntityType
from de_onderbuik_v4.core.enrichment.dual_path import DualPathEnricher
from de_onderbuik_v4.core.services.service_config import ServiceConfiguration
from de_onderbuik_v4.core.services.service_registry import ServiceRegistry, RegistryFactory
import chromadb


class FocusedEnrichmentTest:
    """Focused test for enrichment pipeline with detailed logging."""
    
    def __init__(self):
        """Initialize the focused enrichment test."""
        self.start_time = datetime.now()
        self.enrichment_costs = 0.0
        self.api_calls = []
        
        # Paths and configuration
        self.example_image_path = Path(__file__).parent.parent / "example" / "example_image.JPG"
        self.chromadb_path = f"./test_enrichment_focused_{int(time.time())}"
        
        # Validate environment
        self.openrouter_key = os.getenv('OPENROUTER_API_KEY')
        self.tavily_key = os.getenv('TAVILY_API_KEY')
        self.google_creds = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        
        print(f"\n🔍 FOCUSED ENRICHMENT PIPELINE TEST")
        print(f"{'='*60}")
        print(f"📅 Started: {self.start_time.isoformat()}")
        print(f"🖼️ Image: {self.example_image_path.name}")
        print(f"💾 Database: {self.chromadb_path}")
        print(f"🔑 OpenRouter API: {'✅' if self.openrouter_key else '❌'}")
        print(f"🔑 Tavily API: {'✅' if self.tavily_key else '❌'}")
        print(f"🔑 Google APIs: {'✅' if self.google_creds else '❌'}")

    async def step_1_raw_extraction(self):
        """Step 1: Extract raw event data from poster."""
        print(f"\n📷 STEP 1: RAW POSTER EXTRACTION")
        print(f"{'─'*50}")
        
        # Load and process image
        with open(self.example_image_path, 'rb') as f:
            image_data = f.read()
        
        print(f"📁 Image loaded: {len(image_data)} bytes")
        
        # Call vision API directly for raw extraction
        image_b64 = base64.b64encode(image_data).decode('utf-8')
        
        raw_vision_result = await self._call_vision_api_for_extraction(image_b64)
        
        if raw_vision_result:
            print(f"✅ Raw vision extraction successful")
            print(f"📄 Raw vision content: {raw_vision_result}")
            
            # Extract structured data
            extractor = UnifiedExtractor()
            extraction_result = await extractor.extract(
                content=raw_vision_result,
                mode=ExtractionMode.TEXT_SEMANTIC,
                correlation_id="focused_extraction"
            )
            
            print(f"\n📊 STRUCTURED EXTRACTION RESULT:")
            print(f"   Status: {extraction_result.status}")
            print(f"   Confidence: {extraction_result.confidence:.3f}")
            
            if extraction_result.event_data:
                event_data = extraction_result.event_data
                print(f"🎭 EXTRACTED EVENT DATA:")
                for key, value in event_data.items():
                    if isinstance(value, list):
                        print(f"   {key}: {value}")
                    elif isinstance(value, str) and len(value) > 100:
                        print(f"   {key}: {value[:100]}...")
                    else:
                        print(f"   {key}: {value}")
                
                return event_data
            else:
                print(f"❌ No structured event data extracted")
                return None
        else:
            print(f"❌ Vision extraction failed")
            return None

    async def step_2_entity_detection(self, event_data):
        """Step 2: Detect entities for enrichment."""
        print(f"\n🔍 STEP 2: ENTITY DETECTION")
        print(f"{'─'*50}")
        
        if not event_data:
            print(f"❌ No event data to analyze")
            return []
        
        entities = []
        
        # Detect venue entity
        venue_name = event_data.get('venue_name')
        if venue_name:
            entities.append({
                'type': 'venue',
                'name': venue_name,
                'source_field': 'venue_name',
                'priority': 1
            })
            print(f"🏢 Venue entity detected: {venue_name}")
        
        # Detect entity entities
        artists = event_data.get('artists', [])
        if artists:
            for i, entity in enumerate(artists[:3]):  # Limit to top 3 for cost
                entities.append({
                    'type': 'entity',
                    'name': entity,
                    'source_field': 'artists',
                    'priority': 2 + i
                })
                print(f"🎤 Entity entity detected: {entity}")
        
        # Detect event/genre entity
        genre = event_data.get('genre')
        if genre:
            entities.append({
                'type': 'event',
                'name': f"{event_data.get('event_name', '')} {genre}",
                'source_field': 'genre',
                'priority': 10
            })
            print(f"🎭 Event/Genre entity detected: {genre}")
        
        print(f"\n📊 TOTAL ENTITIES DETECTED: {len(entities)}")
        for entity in entities:
            print(f"   {entity['type'].upper()}: {entity['name']} (priority: {entity['priority']})")
        
        return entities

    async def step_3_enrichment_pipeline(self, entities):
        """Step 3: Execute enrichment pipeline for each entity."""
        print(f"\n🔍 STEP 3: ENRICHMENT PIPELINE EXECUTION")
        print(f"{'─'*50}")
        
        if not entities:
            print(f"❌ No entities to enrich")
            return {}
        
        enrichment_results = {}
        
        # Load service configuration
        print(f"⚙️ Loading service configuration...")
        config = ServiceConfiguration.load_from_env()
        
        print(f"🔧 SERVICE CONFIGURATION:")
        print(f"   Tavily enabled: {config.tavily.enabled}")
        print(f"   Google KG enabled: {config.google_kg.enabled}")
        print(f"   Google Places enabled: {config.google_places.enabled}")
        print(f"   OpenRouter enabled: {config.openrouter.enabled}")
        print(f"   Cache first: {config.cache_first}")
        
        # Create enrichment pipeline
        enrichment_pipeline = ResilientEnrichmentPipeline(
            project_id="focused-enrichment-test"
        )
        
        # Enrich each entity
        for entity in entities:
            print(f"\n🔍 ENRICHING {entity['type'].upper()}: {entity['name']}")
            print(f"{'─'*30}")
            
            enrichment_start = time.time()
            
            try:
                # Force refresh to bypass cache for testing
                print(f"📡 Calling enrichment API for: {entity['name']}")
                print(f"   Entity type: {entity['type']}")
                print(f"   Priority: {entity['priority']}")
                
                enrichment_result = await enrichment_pipeline.enrich_entity(
                    entity_type=entity['type'],
                    entity_name=entity['name'],
                    correlation_id=f"focused_{entity['type']}_enrichment"
                )
                
                enrichment_time = time.time() - enrichment_start
                
                print(f"⏱️ Enrichment time: {enrichment_time:.2f}s")
                
                if enrichment_result:
                    print(f"✅ Enrichment successful for {entity['name']}")
                    
                    # Show COMPLETE enrichment result
                    print(f"📊 COMPLETE ENRICHMENT RESULT:")
                    print(f"{json.dumps(enrichment_result, indent=2, default=str)}")
                    
                    # Analyze enrichment quality
                    enrichment_source = enrichment_result.get('source', 'unknown')
                    enrichment_cost = enrichment_result.get('cost_usd', 0.0)
                    enrichment_cached = enrichment_result.get('cached', False)
                    
                    print(f"📈 ENRICHMENT ANALYSIS:")
                    print(f"   Source: {enrichment_source}")
                    print(f"   Cost: ${enrichment_cost:.4f}")
                    print(f"   Cached: {enrichment_cached}")
                    print(f"   Time: {enrichment_time:.2f}s")
                    
                    # If cached, try to bypass cache
                    if enrichment_cached and enrichment_source == 'cache':
                        print(f"\n🔄 BYPASSING CACHE for real enrichment...")
                        
                        # Try with different correlation ID to bypass cache
                        fresh_result = await enrichment_pipeline.enrich_entity(
                            entity_type=entity['type'],
                            entity_name=entity['name'] + " FRESH",  # Slightly different to bypass cache
                            correlation_id=f"fresh_{entity['type']}_enrichment"
                        )
                        
                        if fresh_result and not fresh_result.get('cached', False):
                            print(f"✅ Fresh enrichment successful")
                            print(f"📊 FRESH ENRICHMENT RESULT:")
                            print(f"{json.dumps(fresh_result, indent=2, default=str)}")
                            enrichment_result = fresh_result
                        else:
                            print(f"⚠️ Still getting cached result")
                    
                    enrichment_results[entity['name']] = enrichment_result
                    self.enrichment_costs += enrichment_cost
                    
                else:
                    print(f"❌ No enrichment result for {entity['name']}")
                
            except Exception as e:
                print(f"❌ Enrichment failed for {entity['name']}: {e}")
                import traceback
                traceback.print_exc()
        
        print(f"\n📊 ENRICHMENT SUMMARY:")
        print(f"   Total entities processed: {len(entities)}")
        print(f"   Successful enrichments: {len(enrichment_results)}")
        print(f"   Total enrichment cost: ${self.enrichment_costs:.4f}")
        
        return enrichment_results

    async def _call_vision_api_for_extraction(self, image_b64: str) -> Optional[str]:
        """Call OpenRouter vision API for raw extraction."""
        import aiohttp
        
        headers = {
            "Authorization": f"Bearer {self.openrouter_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://local-pulse.ai",
            "X-Title": "Local Pulse Enrichment Test"
        }
        
        payload = {
            "model": os.getenv('MULTIMODAL_MODEL', 'google/gemini-2.5-flash-lite'),
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Analyze this event poster image and extract ALL event information. Focus on: event name, venue name, location/city, date, time, artists/performers, genre/category, price, description. Be extremely detailed and accurate about what you see."
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_b64}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": 1500,
            "temperature": 0.1
        }
        
        print(f"🌐 Calling OpenRouter Vision API...")
        print(f"   Model: {os.getenv('MULTIMODAL_MODEL', 'google/gemini-2.5-flash-lite')}")
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=30
            ) as response:
                
                if response.status == 200:
                    result = await response.json()
                    content = result['choices'][0]['message']['content']
                    print(f"✅ Vision API success - {len(content)} characters")
                    return content
                else:
                    error_text = await response.text()
                    print(f"❌ Vision API error: {response.status} - {error_text}")
                    return None

    async def step_4_enrichment_analysis(self, enrichment_results):
        """Step 4: Analyze enrichment quality and completeness."""
        print(f"\n📊 STEP 4: ENRICHMENT ANALYSIS")
        print(f"{'─'*50}")
        
        if not enrichment_results:
            print(f"❌ No enrichment results to analyze")
            return
        
        total_enrichment_data = {}
        
        for entity_name, result in enrichment_results.items():
            print(f"\n🔍 ANALYZING ENRICHMENT FOR: {entity_name}")
            print(f"{'─'*30}")
            
            # Check enrichment quality
            source = result.get('source', 'unknown')
            confidence = result.get('confidence', 0.0)
            cost = result.get('cost_usd', 0.0)
            
            print(f"📈 Quality Metrics:")
            print(f"   Source: {source}")
            print(f"   Confidence: {confidence:.3f}")
            print(f"   Cost: ${cost:.4f}")
            
            # Analyze data completeness
            if 'data' in result:
                data = result['data']
                print(f"📊 Enriched Data Fields:")
                for key, value in data.items():
                    if isinstance(value, str) and len(value) > 100:
                        print(f"   {key}: {value[:100]}...")
                    else:
                        print(f"   {key}: {value}")
                        
                total_enrichment_data[entity_name] = data
            else:
                print(f"⚠️ No 'data' field in enrichment result")
                print(f"📊 Direct enrichment fields:")
                for key, value in result.items():
                    if key not in ['source', 'confidence', 'cost_usd', 'cached']:
                        if isinstance(value, str) and len(value) > 100:
                            print(f"   {key}: {value[:100]}...")
                        else:
                            print(f"   {key}: {value}")
        
        # Overall enrichment assessment
        print(f"\n🎯 OVERALL ENRICHMENT ASSESSMENT:")
        print(f"   Entities enriched: {len(enrichment_results)}")
        print(f"   Total cost: ${self.enrichment_costs:.4f}")
        print(f"   Average cost per entity: ${self.enrichment_costs/len(enrichment_results):.4f}")
        
        # Check if we got real enrichment or just cached placeholders
        real_enrichments = 0
        cached_enrichments = 0
        
        for result in enrichment_results.values():
            if result.get('cached', False):
                cached_enrichments += 1
            else:
                real_enrichments += 1
        
        print(f"   Real enrichments: {real_enrichments}")
        print(f"   Cached enrichments: {cached_enrichments}")
        
        if real_enrichments == 0:
            print(f"⚠️ WARNING: All enrichments were cached - may need cache clearing")
        else:
            print(f"✅ Got {real_enrichments} real enrichments")

    async def test_service_registry_directly(self):
        """Test the service registry directly to see what enrichment services are available."""
        print(f"\n🔧 TESTING SERVICE REGISTRY DIRECTLY")
        print(f"{'─'*50}")
        
        try:
            # Load configuration
            config = ServiceConfiguration.load_from_env()
            
            print(f"📋 SERVICE CONFIGURATION LOADED:")
            print(f"   Tavily API key present: {bool(config.tavily.api_key)}")
            print(f"   Tavily enabled: {config.tavily.enabled}")
            print(f"   Google KG enabled: {config.google_kg.enabled}")
            print(f"   Google Places enabled: {config.google_places.enabled}")
            
            # Create service registry using correct method
            registry = await RegistryFactory.create_configured_registry()
            
            print(f"\n🏭 SERVICE REGISTRY CREATED:")
            print(f"   Available providers: {list(registry.providers.keys()) if hasattr(registry, 'providers') else 'Unknown'}")
            
            # Test direct enrichment call
            if hasattr(registry, 'execute_enrichment_with_fallback'):
                print(f"\n🧪 TESTING DIRECT ENRICHMENT CALL:")
                
                direct_result = await registry.execute_enrichment_with_fallback(
                    enrichment_type="venue_enrichment",
                    entity_name="VOGELFREI UTRECHT",
                    correlation_id="direct_test"
                )
                
                print(f"📊 DIRECT ENRICHMENT RESULT:")
                print(f"{json.dumps(direct_result, indent=2, default=str)}")
                
            else:
                print(f"⚠️ Registry doesn't have execute_enrichment_with_fallback method")
                
        except Exception as e:
            print(f"❌ Service registry test failed: {e}")
            import traceback
            traceback.print_exc()

    async def run_focused_enrichment_test(self):
        """Run the focused enrichment test."""
        try:
            print(f"🚀 Starting focused enrichment test...")
            
            # Step 1: Raw extraction
            event_data = await self.step_1_raw_extraction()
            
            # Step 2: Entity detection
            entities = await self.step_2_entity_detection(event_data)
            
            # Step 3: Enrichment pipeline
            enrichment_results = await self.step_3_enrichment_pipeline(entities)
            
            # Step 4: Analysis
            await self.step_4_enrichment_analysis(enrichment_results)
            
            # Step 5: Test service registry directly
            await self.test_service_registry_directly()
            
            print(f"\n🎉 FOCUSED ENRICHMENT TEST COMPLETED!")
            print(f"{'='*60}")
            
        except Exception as e:
            print(f"\n💥 ENRICHMENT TEST FAILED: {e}")
            import traceback
            traceback.print_exc()
        finally:
            # Cleanup
            print(f"\n🧹 CLEANUP")
            try:
                import shutil
                if Path(self.chromadb_path).exists():
                    shutil.rmtree(self.chromadb_path)
                    print(f"✅ Cleaned up test database: {self.chromadb_path}")
            except Exception as e:
                print(f"⚠️ Cleanup warning: {e}")


async def main():
    """Main test execution."""
    # Validate environment
    required_keys = ['OPENROUTER_API_KEY']
    missing_keys = [key for key in required_keys if not os.getenv(key)]
    
    if missing_keys:
        print(f"❌ Missing required environment variables: {missing_keys}")
        print("Make sure your .env file is in the project root with the API keys")
        return
    
    # Run the focused enrichment test
    test = FocusedEnrichmentTest()
    await test.run_focused_enrichment_test()


if __name__ == "__main__":
    asyncio.run(main())
