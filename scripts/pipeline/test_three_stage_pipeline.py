"""
Three-Stage Pipeline Local Test Runner

Purpose:
    Tests the three-stage pipeline locally and generates comprehensive
    markdown output showing each stage's results.
    
Usage:
    python scripts/test_three_stage_pipeline.py <image_path>
    
Output:
    Generates outputs/pipeline_test/pipeline_test_YYYYMMDD_HHMMSS.md
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import asyncpg
from dotenv import load_dotenv

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load environment variables from .env file
load_dotenv()

# Override with local database for testing
os.environ['DATABASE_URL'] = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ThreeStageTestRunner:
    """
    Test runner for three-stage pipeline.
    
    Executes all three stages and generates comprehensive output document.
    """
    
    def __init__(self, image_path: str):
        """
        Initialize test runner.
        
        @param image_path: Path to poster image
        @type image_path: str
        """
        self.image_path = image_path
        self.output_dir = Path("outputs/pipeline_test")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.results = {
            "test_run": datetime.now().isoformat(),
            "image": image_path,
            "stages": {}
        }
        
        self.db_pool: Optional[asyncpg.Pool] = None
    
    async def initialize(self):
        """Initialize database connection and clear test data."""
        logger.info("Connecting to local database...")
        self.db_pool = await asyncpg.create_pool(
            os.getenv('DATABASE_URL'),
            min_size=1,
            max_size=5
        )
        logger.info("✅ Database connected")
        
        # Clear database for fresh test run
        logger.info("Clearing test database for fresh run...")
        async with self.db_pool.acquire() as conn:
            await conn.execute("DELETE FROM entities")
            await conn.execute("DELETE FROM events")
            await conn.execute("DELETE FROM vision_analysis")
            await conn.execute("DELETE FROM posters")
        logger.info("✅ Database cleared - ready for fresh test")
    
    async def cleanup(self):
        """Cleanup resources."""
        if self.db_pool:
            await self.db_pool.close()
    
    async def run_stage_1_ingestion(self) -> str:
        """
        Stage 1: Poster detection, cropping, deduplication.
        
        @return: Poster ID
        @rtype: str
        """
        print("\n" + "="*80)
        print("STAGE 1: INGESTION (Detection, Cropping, Deduplication)")
        print("="*80)
        
        from apps.ingestion.core.pipeline import PosterIngestionPipeline
        
        # Initialize pipeline
        pipeline = PosterIngestionPipeline(
            db_pool=self.db_pool,
            storage_dir="storage/posters",
            similarity_threshold=0.90
        )
        
        # Run ingestion
        result = await pipeline.ingest(self.image_path)
        
        self.results["stages"]["ingestion"] = {
            "accepted": result.accepted,
            "poster_id": str(result.stored_path) if result.stored_path else None,
            "is_event_poster": result.is_event_poster,
            "sscd_similarity": result.sscd_similarity,
            "duplicate_poster_id": result.duplicate_poster_id,
            "processing_time": result.processing_time,
            "rejection_reason": result.rejection_reason
        }
        
        if not result.accepted:
            print(f"❌ Ingestion rejected: {result.rejection_reason}")
            return None
        
        print(f"✅ Ingestion complete")
        print(f"   Poster ID: {result.stored_path}")
        print(f"   Processing time: {result.processing_time:.2f}s")
        
        # Extract poster_id from stored_path or use mock ID for testing
        # For local testing, we need to query database for the actual poster_id
        async with self.db_pool.acquire() as conn:
            poster_id = await conn.fetchval("""
                SELECT poster_id FROM posters 
                WHERE file_path = $1
                ORDER BY created_at DESC
                LIMIT 1
            """, result.stored_path)
        
        return str(poster_id) if poster_id else None
    
    async def run_stage_2_vision(self, poster_id: str) -> Dict[str, Any]:
        """
        Stage 2: Vision analysis and OCR.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @return: Vision analysis results
        @rtype: Dict[str, Any]
        """
        print("\n" + "="*80)
        print("STAGE 2: VISION ANALYSIS (OCR, Entity Extraction, Context)")
        print("="*80)
        
        from apps.vision_worker.vision_processor import VisionProcessor
        
        # Get poster file path from database
        async with self.db_pool.acquire() as conn:
            poster_row = await conn.fetchrow("""
                SELECT file_path FROM posters WHERE poster_id = $1
            """, poster_id)
        
        if not poster_row:
            raise ValueError(f"Poster not found: {poster_id}")
        
        gcs_path = poster_row['file_path']
        
        # Initialize processor
        processor = VisionProcessor()
        
        # Run vision analysis
        vision_result = await processor.process(poster_id, self.db_pool, gcs_path)
        
        # Store results
        await processor.store_vision_result(poster_id, vision_result, self.db_pool)
        
        self.results["stages"]["vision"] = {
            "poster_text": vision_result.poster_text,
            "entities": vision_result.entities,
            "events": vision_result.events,
            "vision_context": vision_result.vision_context,
            "processing_time": vision_result.processing_time
        }
        
        print(f"✅ Vision analysis complete")
        print(f"   Entities detected: {len(vision_result.entities)}")
        print(f"   Events detected: {len(vision_result.events)}")
        print(f"   Processing time: {vision_result.processing_time:.2f}s")
        
        return {
            "entities": vision_result.entities,
            "events": vision_result.events,
            "poster_text": vision_result.poster_text,
            "vision_context": vision_result.vision_context
        }
    
    async def run_stage_3_enrichment(
        self,
        poster_id: str,
        vision_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Stage 3: Smart enrichment with LLM consolidation.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @param vision_data: Vision analysis results from Stage 2
        @type vision_data: Dict[str, Any]
        @return: Enriched entities
        @rtype: List[Dict[str, Any]]
        """
        print("\n" + "="*80)
        print("STAGE 3: ENRICHMENT (Smart Search + LLM Consolidation)")
        print("="*80)
        
        from apps.de_onderbuik.enrichment.smart_search import SmartSearchQueryBuilder
        from apps.de_onderbuik.enrichment.consolidator import EnrichmentConsolidator
        
        # Initialize components
        query_builder = SmartSearchQueryBuilder()
        consolidator = EnrichmentConsolidator()
        
        enriched_entities = []
        total_api_calls = 0
        
        entities = vision_data['entities']
        poster_text = vision_data['poster_text']
        vision_context = vision_data['vision_context']
        
        # Entity types that should not be enriched (festivals, organizers, etc.)
        SKIP_ENTITY_TYPES = [
            "Event Organizer",
            "Festival",
            "Festival Name",
            "Event Series",
            "Organizing Collective",
            "Event Organizer/Festival Name",  # Combined type from vision
            "Festival/Event Series"
        ]
        
        print(f"\nProcessing {len(entities)} entities...")
        
        for i, entity in enumerate(entities, 1):
            entity_name = entity['name']
            entity_type = entity['entity_type']
            entity_confidence = entity.get('confidence', 0.9)
            entity_insights = entity.get('insights', '')
            
            print(f"\n[{i}/{len(entities)}] {entity_name} ({entity_type})")
            
            # Skip festival/event organizer entities (not performers)
            if entity_type in SKIP_ENTITY_TYPES:
                print(f"  ⏭️  Skipping: {entity_type} is not a performer entity")
                enriched_entities.append({
                    "entity_name": entity_name,
                    "entity_type": entity_type,
                    "is_relevant": False,
                    "confidence": 0.0,
                    "rejection_reason": f"Festival/event organizer ({entity_type}) - not a performer",
                    "api_calls_made": 0,
                    "skipped": True
                })
                continue
            
            try:
                # Step 1: Generate smart search queries
                print(f"  📝 Generating smart queries...")
                queries = query_builder.generate_contextual_query(
                    entity_name,
                    entity_type,
                    vision_context,
                    poster_text,
                    entity_confidence,
                    entity_insights
                )
                
                print(f"  🔍 Queries generated:")
                if queries.get('spotify_query'):
                    print(f"     Spotify: {queries['spotify_query']}")
                if queries.get('google_cse_query'):
                    print(f"     Google CSE: {queries['google_cse_query']}")
                if queries.get('google_places_query'):
                    print(f"     Google Places: {queries['google_places_query']}")
                
                # Step 2: Run enrichment providers
                print(f"  🌐 Running enrichment providers...")
                raw_results = await self.run_enrichment_providers(
                    entity,
                    queries,
                    vision_context
                )
                
                api_calls_made = sum([
                    1 if raw_results.get('spotify') else 0,
                    1 if raw_results.get('google_cse') else 0,
                    1 if raw_results.get('google_places') else 0
                ])
                total_api_calls += api_calls_made
                
                print(f"  ✅ Enrichment providers complete ({api_calls_made} API calls)")
                
                # Step 3: Consolidate with LLM
                print(f"  🤖 Consolidating results with LLM...")
                consolidated = consolidator.consolidate_enrichment(
                    entity_name,
                    entity_type,
                    entity_confidence,
                    entity_insights,
                    vision_context,
                    raw_results
                )
                
                # Add entity metadata
                consolidated['entity_name'] = entity_name
                consolidated['entity_type'] = entity_type
                consolidated['raw_queries'] = queries
                consolidated['api_calls_made'] = api_calls_made
                
                enriched_entities.append(consolidated)
                
                if consolidated.get('is_relevant'):
                    print(f"  ✅ Relevant enrichment (confidence={consolidated.get('confidence', 0):.2f})")
                else:
                    print(f"  ❌ Rejected: {consolidated.get('rejection_reason', 'Unknown')}")
                
            except Exception as e:
                logger.error(f"Failed to enrich {entity_name}: {e}", exc_info=True)
                enriched_entities.append({
                    "entity_name": entity_name,
                    "entity_type": entity_type,
                    "is_relevant": False,
                    "confidence": 0.0,
                    "rejection_reason": f"Enrichment error: {str(e)}",
                    "api_calls_made": 0
                })
        
        self.results["stages"]["enrichment"] = {
            "entities": enriched_entities,
            "total_api_calls": total_api_calls,
            "relevant_count": len([e for e in enriched_entities if e.get('is_relevant')]),
            "rejected_count": len([e for e in enriched_entities if not e.get('is_relevant')])
        }
        
        print(f"\n✅ Enrichment complete:")
        print(f"   Total entities: {len(enriched_entities)}")
        print(f"   Relevant: {self.results['stages']['enrichment']['relevant_count']}")
        print(f"   Rejected: {self.results['stages']['enrichment']['rejected_count']}")
        print(f"   API calls: {total_api_calls}")
        
        return enriched_entities
    
    async def run_enrichment_providers(
        self,
        entity: Dict[str, Any],
        queries: Dict[str, Any],
        vision_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Run enrichment providers with generated queries.
        
        @param entity: Entity to enrich
        @type entity: Dict[str, Any]
        @param queries: Generated search queries
        @type queries: Dict[str, Any]
        @param vision_context: Vision context for filtering
        @type vision_context: Dict[str, Any]
        @return: Raw enrichment results
        @rtype: Dict[str, Any]
        """
        results = {}
        
        entity_name = entity['name']
        entity_type = entity['entity_type']
        is_musical = entity.get('is_musical', False)
        
        # Run Spotify if musical entity
        if is_musical and queries.get('spotify_query'):
            try:
                from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
                spotify = SpotifyExtractor()
                artists = spotify.search_artists(queries['spotify_query'], limit=5)
                if artists:
                    # Extract web URL instead of URI
                    artist = artists[0]
                    artist_data = {
                        'url': artist.get('external_urls', {}).get('spotify', ''),
                        'uri': artist.get('uri', ''),
                        'genres': artist.get('genres', []),
                        'followers': artist.get('followers', {}).get('total', 0),
                        'popularity': artist.get('popularity', 0),
                        'name': artist.get('name', entity_name)
                    }
                    results['spotify'] = artist_data
            except Exception as e:
                logger.warning(f"Spotify search failed for {entity_name}: {e}")
        
        # Run Google CSE for all entities
        if queries.get('google_cse_query'):
            try:
                from apps.de_onderbuik.extractors.google_custom_search_extractor import (
                    GoogleCustomSearchExtractor
                )
                cse = GoogleCustomSearchExtractor()
                search_results = cse.search_with_ai_synthesis(
                    query=queries['google_cse_query'],
                    entity_name=entity_name,
                    entity_type=entity_type
                )
                results['google_cse'] = search_results
            except Exception as e:
                logger.warning(f"Google CSE search failed for {entity_name}: {e}")
        
        # Run Google Places if venue
        if entity_type == "Venue" and queries.get('google_places_query'):
            try:
                from apps.de_onderbuik.extractors.google_places_extractor import (
                    GooglePlacesExtractor
                )
                places = GooglePlacesExtractor()
                places_results = places.search_places(queries['google_places_query'])
                if places_results:
                    results['google_places'] = places_results[0]  # Use best match
            except Exception as e:
                logger.warning(f"Google Places search failed for {entity_name}: {e}")
        
        return results
    
    def generate_output_document(self) -> str:
        """
        Generate comprehensive markdown output document.
        
        @return: Path to generated document
        @rtype: str
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = self.output_dir / f"pipeline_test_{timestamp}.md"
        
        with open(output_path, 'w', encoding='utf-8') as f:
            self._write_header(f)
            self._write_stage_1(f)
            self._write_stage_2(f)
            self._write_stage_3(f)
            self._write_summary(f)
        
        logger.info(f"✅ Output document saved: {output_path}")
        return str(output_path)
    
    def _write_header(self, f):
        """Write document header."""
        f.write("# Three-Stage Pipeline Test Results\n\n")
        f.write(f"**Test Run**: {self.results['test_run']}\n")
        f.write(f"**Image**: `{self.results['image']}`\n\n")
        f.write("---\n\n")
    
    def _write_stage_1(self, f):
        """Write Stage 1 results."""
        f.write("## Stage 1: Ingestion\n\n")
        f.write("**Purpose**: Poster detection, cropping, SSCD deduplication\n\n")
        
        stage1 = self.results['stages'].get('ingestion', {})
        
        f.write("### Results\n\n")
        f.write(f"- **Accepted**: {stage1.get('accepted')}\n")
        f.write(f"- **Poster ID**: `{stage1.get('poster_id')}`\n")
        f.write(f"- **Event Poster**: {stage1.get('is_event_poster')}\n")
        
        if stage1.get('sscd_similarity'):
            f.write(f"- **Duplicate Similarity**: {stage1.get('sscd_similarity', 0):.2%}\n")
            f.write(f"- **Duplicate ID**: `{stage1.get('duplicate_poster_id')}`\n")
        
        f.write(f"- **Processing Time**: {stage1.get('processing_time', 0):.2f}s\n\n")
        
        if stage1.get('rejection_reason'):
            f.write(f"**Rejection Reason**: {stage1['rejection_reason']}\n\n")
        
        f.write("---\n\n")
    
    def _write_stage_2(self, f):
        """Write Stage 2 results."""
        f.write("## Stage 2: Vision Analysis\n\n")
        f.write("**Purpose**: Vision/OCR analysis, entity extraction, context generation\n\n")
        
        stage2 = self.results['stages'].get('vision', {})
        
        # Extracted Text
        f.write("### Extracted Text (OCR)\n\n")
        f.write("```\n")
        f.write(stage2.get('poster_text', 'N/A'))
        f.write("\n```\n\n")
        
        # Detected Entities
        f.write("### Detected Entities\n\n")
        entities = stage2.get('entities', [])
        if entities:
            f.write("| Name | Type | Confidence | Search Query |\n")
            f.write("|------|------|------------|-------------|\n")
            for entity in entities:
                f.write(f"| {entity.get('name', 'N/A')} | ")
                f.write(f"{entity.get('entity_type', 'N/A')} | ")
                f.write(f"{entity.get('confidence', 0):.2f} | ")
                f.write(f"{entity.get('search_query', 'N/A')[:50]} |\n")
        else:
            f.write("No entities detected.\n")
        
        f.write("\n")
        
        # Events
        f.write("### Detected Events\n\n")
        events = stage2.get('events', [])
        if events:
            for event in events:
                f.write(f"- **{event.get('title', 'Untitled')}**\n")
                if event.get('schedule'):
                    f.write(f"  - Schedule: {', '.join(event['schedule'])}\n")
                if event.get('location'):
                    f.write(f"  - Location: {event['location']}\n")
                if event.get('performers'):
                    f.write(f"  - Performers: {', '.join(event['performers'][:5])}\n")
        else:
            f.write("No events detected.\n")
        
        f.write("\n")
        
        # Vision Context
        f.write("### Vision Context\n\n")
        context = stage2.get('vision_context', {})
        f.write(f"- **Theme**: {context.get('overall_theme', 'N/A')}\n")
        f.write(f"- **Visual Style**: {context.get('visual_style', 'N/A')}\n")
        f.write(f"- **Atmosphere Tags**: {', '.join(context.get('atmosphere_tags', []))}\n")
        f.write(f"- **Audience Tags**: {', '.join(context.get('audience_tags', []))}\n")
        f.write(f"- **Genre Hints**: {', '.join(context.get('genre_hints', []))}\n")
        f.write(f"- **Processing Time**: {stage2.get('processing_time', 0):.2f}s\n\n")
        
        f.write("---\n\n")
    
    def _write_stage_3(self, f):
        """Write Stage 3 results."""
        f.write("## Stage 3: Enrichment\n\n")
        f.write("**Purpose**: External API enrichment with smart queries and LLM consolidation\n\n")
        
        stage3 = self.results['stages'].get('enrichment', {})
        entities = stage3.get('entities', [])
        
        for entity in entities:
            entity_name = entity.get('entity_name', 'Unknown')
            entity_type = entity.get('entity_type', 'Unknown')
            is_relevant = entity.get('is_relevant', False)
            confidence = entity.get('confidence', 0)
            
            f.write(f"### {entity_name} ({entity_type})\n\n")
            
            # Relevance status
            if is_relevant:
                f.write(f"**Status**: ✅ RELEVANT (Confidence: {confidence:.2f})\n\n")
            else:
                f.write(f"**Status**: ❌ REJECTED\n")
                f.write(f"**Reason**: {entity.get('rejection_reason', 'Unknown')}\n\n")
            
            # Search queries used
            if entity.get('raw_queries'):
                queries = entity['raw_queries']
                f.write("**Search Queries Used**:\n")
                if queries.get('spotify_query'):
                    f.write(f"- Spotify: `{queries['spotify_query']}`\n")
                if queries.get('google_cse_query'):
                    f.write(f"- Google CSE: `{queries['google_cse_query']}`\n")
                if queries.get('google_places_query'):
                    f.write(f"- Google Places: `{queries['google_places_query']}`\n")
                if queries.get('exclusion_terms'):
                    f.write(f"- Exclusions: {', '.join(queries['exclusion_terms'])}\n")
                f.write("\n")
            
            # FRONTEND-READY DATA: Show actual enriched data
            if is_relevant:
                filtered_data = entity.get('filtered_data', {})
                
                # Spotify data (for frontend)
                spotify_data = filtered_data.get('spotify', {})
                if spotify_data:
                    f.write("**🎵 Spotify Data (Frontend)**:\n")
                    if spotify_data.get('url'):
                        f.write(f"- Spotify URL: {spotify_data['url']}\n")
                        f.write(f"- Embed URL: {spotify_data['url'].replace('open.spotify.com', 'open.spotify.com/embed')}\n")
                    if spotify_data.get('genres'):
                        f.write(f"- Genres: {', '.join(spotify_data.get('genres', []))}\n")
                    if spotify_data.get('followers'):
                        f.write(f"- Followers: {spotify_data.get('followers'):,}\n")
                    if spotify_data.get('top_tracks'):
                        f.write("- Top Tracks:\n")
                        for track in spotify_data['top_tracks'][:3]:
                            f.write(f"  - {track.get('name', 'Unknown')} ({track.get('url', 'N/A')})\n")
                    f.write("\n")
                
                # Social media links (for frontend)
                social_media = filtered_data.get('social_media', {})
                if social_media:
                    f.write("**📱 Social Media (Frontend)**:\n")
                    for platform, link in social_media.items():
                        if isinstance(link, dict) and link.get('url'):
                            f.write(f"- {platform.title()}: {link['url']}\n")
                        elif isinstance(link, str):
                            f.write(f"- {platform.title()}: {link}\n")
                    f.write("\n")
                
                # Google Places data (for frontend - venues)
                places_data = filtered_data.get('google_places', {})
                if places_data:
                    f.write("**📍 Venue Data (Frontend)**:\n")
                    if places_data.get('name'):
                        f.write(f"- Venue Name: {places_data['name']}\n")
                    if places_data.get('address'):
                        f.write(f"- Address: {places_data['address']}\n")
                    if places_data.get('phone'):
                        f.write(f"- Phone: {places_data['phone']}\n")
                    if places_data.get('website'):
                        f.write(f"- Website: {places_data['website']}\n")
                    if places_data.get('rating'):
                        f.write(f"- Rating: {places_data['rating']}⭐")
                        if places_data.get('user_rating_count'):
                            f.write(f" ({places_data['user_rating_count']} reviews)")
                        f.write("\n")
                    if places_data.get('google_maps_uri'):
                        f.write(f"- Google Maps: {places_data['google_maps_uri']}\n")
                    f.write("\n")
                
                # Consolidated description
                description = entity.get('consolidated_description', '')
                if description:
                    f.write("**Description**:\n\n")
                    f.write(f"> {description}\n\n")
                
                # Key facts
                key_facts = entity.get('key_facts', [])
                if key_facts:
                    f.write("**Key Facts**:\n")
                    for fact in key_facts:
                        f.write(f"- {fact}\n")
                    f.write("\n")
                
                # Domain match
                domain_match = entity.get('domain_match', 'unknown')
                f.write(f"**Domain Match**: {domain_match}\n\n")
            
            # API calls
            f.write(f"**API Calls**: {entity.get('api_calls_made', 0)}\n\n")
            
            f.write("---\n\n")
    
    def _write_summary(self, f):
        """Write summary section."""
        f.write("## Summary\n\n")
        
        # Calculate totals
        total_time = self._calculate_total_time()
        stage1 = self.results['stages'].get('ingestion', {})
        stage2 = self.results['stages'].get('vision', {})
        stage3 = self.results['stages'].get('enrichment', {})
        
        f.write("### Processing Times\n\n")
        f.write(f"- Stage 1 (Ingestion): {stage1.get('processing_time', 0):.2f}s\n")
        f.write(f"- Stage 2 (Vision): {stage2.get('processing_time', 0):.2f}s\n")
        f.write(f"- Stage 3 (Enrichment): Varies per entity\n")
        f.write(f"- **Total**: {total_time:.2f}s\n\n")
        
        f.write("### Entity Statistics\n\n")
        f.write(f"- Entities Detected: {len(stage2.get('entities', []))}\n")
        f.write(f"- Entities Enriched: {stage3.get('relevant_count', 0)}\n")
        f.write(f"- Entities Rejected: {stage3.get('rejected_count', 0)}\n\n")
        
        f.write("### API Usage\n\n")
        f.write(f"- Total API Calls: {stage3.get('total_api_calls', 0)}\n")
        f.write(f"- Average per Entity: {stage3.get('total_api_calls', 0) / max(len(stage2.get('entities', [])), 1):.1f}\n\n")
        
        # Success criteria check
        f.write("### Quality Checks\n\n")
        
        relevant_count = stage3.get('relevant_count', 0)
        total_entities = len(stage2.get('entities', []))
        relevance_rate = (relevant_count / total_entities * 100) if total_entities > 0 else 0
        
        f.write(f"- Relevance Rate: {relevance_rate:.1f}% ({relevant_count}/{total_entities})\n")
        
        # Check for known problem cases
        entities = stage3.get('entities', [])
        problem_cases = []
        for entity in entities:
            entity_name = entity.get('entity_name', '').upper()
            domain_match = entity.get('domain_match', '')
            
            if entity_name in ['HONEY BLONDE', 'PFAS'] and domain_match != 'music':
                problem_cases.append(f"{entity_name} → {domain_match}")
        
        if problem_cases:
            f.write(f"- **⚠️ Problem Cases Detected**: {', '.join(problem_cases)}\n")
        else:
            f.write(f"- **✅ No Known Problem Cases**\n")
        
        f.write("\n")
    
    def _calculate_total_time(self) -> float:
        """Calculate total processing time."""
        total = 0.0
        for stage_name in ['ingestion', 'vision']:
            stage = self.results['stages'].get(stage_name, {})
            total += stage.get('processing_time', 0.0)
        return total


async def main(image_path: str):
    """
    Main test execution.
    
    @param image_path: Path to poster image
    @type image_path: str
    """
    # Validate image exists
    if not Path(image_path).exists():
        print(f"❌ Image not found: {image_path}")
        sys.exit(1)
    
    print(f"\n🧪 Testing Three-Stage Pipeline")
    print(f"📁 Image: {image_path}")
    print(f"💾 Database: {os.getenv('DATABASE_URL', 'Not set')}\n")
    
    runner = ThreeStageTestRunner(image_path)
    
    try:
        # Initialize
        await runner.initialize()
        
        # Run Stage 1: Ingestion
        poster_id = await runner.run_stage_1_ingestion()
        
        if not poster_id:
            print("\n❌ Pipeline stopped: Ingestion rejected poster")
            output_path = runner.generate_output_document()
            print(f"\n📄 Partial results saved to: {output_path}")
            return
        
        # Run Stage 2: Vision
        vision_data = await runner.run_stage_2_vision(poster_id)
        
        # Run Stage 3: Enrichment
        await runner.run_stage_3_enrichment(poster_id, vision_data)
        
        # Generate output document
        output_path = runner.generate_output_document()
        
        print("\n" + "="*80)
        print("✅ THREE-STAGE PIPELINE TEST COMPLETE")
        print("="*80)
        print(f"\n📄 Review the detailed results at:")
        print(f"   {output_path}\n")
        
    except Exception as e:
        logger.error(f"Pipeline test failed: {e}", exc_info=True)
        print(f"\n❌ Pipeline test failed: {e}")
        sys.exit(1)
        
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/test_three_stage_pipeline.py <image_path>")
        print("\nExample:")
        print("  python scripts/test_three_stage_pipeline.py images/poster.jpg")
        sys.exit(1)
    
    image_path = sys.argv[1]
    asyncio.run(main(image_path))

