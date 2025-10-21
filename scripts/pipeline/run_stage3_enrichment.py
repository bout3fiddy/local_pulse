"""
Standalone Stage 3 Enrichment Runner

Purpose:
    Run enrichment experiments on existing Stage 2 vision data
    without re-running vision analysis. Enables rapid iteration
    on enrichment strategies and prompts.
    
Usage:
    # By poster_id
    python scripts/run_stage3_enrichment.py --poster-id <uuid>
    
    # By image filename (looks up poster_id)
    python scripts/run_stage3_enrichment.py --image images/poster.jpg
    
    # Use specific event type override (experiment with different strategies)
    python scripts/run_stage3_enrichment.py --image images/poster.jpg --event-type activism
    
    # Output to custom directory
    python scripts/run_stage3_enrichment.py --poster-id <uuid> --output outputs/custom/

Example:
    # Test activism strategy on a music poster
    python scripts/run_stage3_enrichment.py \\
        --image images/6ED769E0-13AC-4886-A597-6F79995BD05E.JPG \\
        --event-type activism
"""

import argparse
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

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load environment
load_dotenv()

# Use DATABASE_URL from environment if set, otherwise use local database
if 'DATABASE_URL' not in os.environ:
    os.environ['DATABASE_URL'] = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class Stage3EnrichmentRunner:
    """
    Standalone enrichment runner for experimentation.
    
    Loads existing Stage 2 vision data and runs Stage 3 enrichment
    with optional event type override for testing strategies.
    """
    
    def __init__(self, output_dir: Optional[Path] = None):
        """
        Initialize enrichment runner.
        
        @param output_dir: Optional custom output directory
        @type output_dir: Optional[Path]
        """
        self.output_dir = output_dir or Path("outputs/enrichment_experiments")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.db_pool: Optional[asyncpg.Pool] = None
        self.results = {}
        
    async def initialize(self):
        """Initialize database connection."""
        logger.info("Connecting to local database...")
        self.db_pool = await asyncpg.create_pool(
            os.getenv('DATABASE_URL'),
            min_size=1,
            max_size=5
        )
        logger.info("✅ Database connected")
    
    async def cleanup(self):
        """Cleanup resources."""
        if self.db_pool:
            await self.db_pool.close()
    
    async def load_vision_data_by_poster_id(self, poster_id: str) -> Dict[str, Any]:
        """
        Load Stage 2 vision data from database by poster_id.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @return: Vision data dictionary
        @rtype: Dict[str, Any]
        @raises ValueError: If poster not found
        """
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT 
                    va.extracted_entities,
                    va.extracted_events,
                    va.vision_context,
                    va.poster_text,
                    va.vision_model,
                    va.prompt_version,
                    p.file_path
                FROM vision_analysis va
                JOIN posters p ON va.poster_id = p.poster_id
                WHERE va.poster_id = $1
            """, poster_id)
            
            if not row:
                raise ValueError(f"No vision data found for poster_id: {poster_id}")
            
            logger.info(f"Loaded vision data for poster: {row['file_path']}")
            logger.info(f"Vision model: {row['vision_model']}, prompt: {row['prompt_version']}")
            
            return {
                'poster_id': poster_id,
                'file_path': row['file_path'],
                'entities': json.loads(row['extracted_entities']) if row['extracted_entities'] else [],
                'events': json.loads(row['extracted_events']) if row['extracted_events'] else [],
                'vision_context': json.loads(row['vision_context']) if row['vision_context'] else {},
                'poster_text': row['poster_text'],
                'vision_model': row['vision_model'],
                'prompt_version': row['prompt_version']
            }
    
    async def lookup_poster_id_by_filename(self, filename: str) -> Optional[str]:
        """
        Look up poster_id by image filename.
        
        @param filename: Image filename or path
        @type filename: str
        @return: Poster UUID or None
        @rtype: Optional[str]
        """
        # Extract just the filename
        file_basename = Path(filename).name
        
        logger.info(f"Looking up poster_id for filename: {file_basename}")
        
        async with self.db_pool.acquire() as conn:
            # Try exact match first
            poster_id = await conn.fetchval("""
                SELECT poster_id FROM posters
                WHERE file_path LIKE $1
                ORDER BY created_at DESC
                LIMIT 1
            """, f"%{file_basename}%")
            
            if poster_id:
                logger.info(f"Found poster_id: {poster_id}")
                return str(poster_id)
            
            logger.warning(f"No poster found matching filename: {file_basename}")
            return None
    
    async def run_enrichment(
        self,
        vision_data: Dict[str, Any],
        event_type_override: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Run Stage 3 enrichment on vision data.
        
        @param vision_data: Vision data from Stage 2
        @type vision_data: Dict[str, Any]
        @param event_type_override: Optional event type override for experiments
        @type event_type_override: Optional[str]
        @return: Enriched entities
        @rtype: List[Dict[str, Any]]
        """
        from apps.de_onderbuik.enrichment.smart_search import SmartSearchQueryBuilder
        from apps.de_onderbuik.enrichment.consolidator import EnrichmentConsolidator
        
        # Override event type if specified
        original_event_type = vision_data['vision_context'].get('event_type', 'general')
        
        if event_type_override:
            logger.info(
                f"🔄 Overriding event_type: '{original_event_type}' → '{event_type_override}'"
            )
            vision_data['vision_context']['event_type'] = event_type_override
        else:
            logger.info(f"Using detected event_type: '{original_event_type}'")
        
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
        
        print(f"\n{'='*80}")
        print(f"STAGE 3: ENRICHMENT")
        print(f"{'='*80}")
        print(f"Processing {len(entities)} entities using '{vision_context.get('event_type')}' strategy\n")
        
        for i, entity in enumerate(entities, 1):
            entity_name = entity['name']
            entity_type = entity['entity_type']
            entity_confidence = entity.get('confidence', 0.9)
            entity_insights = entity.get('insights', '')
            
            print(f"[{i}/{len(entities)}] {entity_name} ({entity_type})")
            
            # Skip festival/event organizer entities (not performers)
            if entity_type in SKIP_ENTITY_TYPES:
                print(f"  ⏭️  Skipping: {entity_type} is not a performer entity\n")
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
                
                print(f"  🔍 Generated queries:")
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
                
                print(f"  ✅ Providers complete ({api_calls_made} API calls)")
                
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
                
                # Add metadata
                consolidated['entity_name'] = entity_name
                consolidated['entity_type'] = entity_type
                consolidated['raw_queries'] = queries
                consolidated['api_calls_made'] = api_calls_made
                
                enriched_entities.append(consolidated)
                
                if consolidated.get('is_relevant'):
                    print(f"  ✅ Relevant (confidence={consolidated.get('confidence', 0):.2f})")
                else:
                    print(f"  ❌ Rejected: {consolidated.get('rejection_reason', 'Unknown')}")
                
                print()
                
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
        
        self.results = {
            'entities': enriched_entities,
            'total_api_calls': total_api_calls,
            'relevant_count': len([e for e in enriched_entities if e.get('is_relevant')]),
            'rejected_count': len([e for e in enriched_entities if not e.get('is_relevant')]),
            'event_type_used': vision_context.get('event_type'),
            'original_event_type': original_event_type,
            'event_type_overridden': event_type_override is not None
        }
        
        print(f"✅ Enrichment complete:")
        print(f"   Total entities: {len(enriched_entities)}")
        print(f"   Relevant: {self.results['relevant_count']}")
        print(f"   Rejected: {self.results['rejected_count']}")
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
        
        # Run Google Places if venue (case-insensitive)
        if entity_type.lower() == "venue" and queries.get('google_places_query'):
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
    
    def generate_output_document(self, vision_data: Dict[str, Any]) -> str:
        """
        Generate markdown output document.
        
        @param vision_data: Vision data used for enrichment
        @type vision_data: Dict[str, Any]
        @return: Path to generated document
        @rtype: str
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = self.output_dir / f"stage3_enrichment_{timestamp}.md"
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# Stage 3 Enrichment Experiment Results\n\n")
            f.write(f"**Timestamp**: {datetime.now().isoformat()}\n")
            f.write(f"**Poster ID**: `{vision_data.get('poster_id', 'N/A')}`\n")
            f.write(f"**Image**: `{vision_data.get('file_path', 'N/A')}`\n")
            f.write(f"**Vision Model**: {vision_data.get('vision_model', 'N/A')}\n")
            f.write(f"**Prompt Version**: {vision_data.get('prompt_version', 'N/A')}\n\n")
            
            # Event type info
            if self.results.get('event_type_overridden'):
                f.write(f"**Event Type**: `{self.results['event_type_used']}` ")
                f.write(f"(overridden from `{self.results['original_event_type']}`)\n\n")
            else:
                f.write(f"**Event Type**: `{self.results['event_type_used']}` (detected)\n\n")
            
            f.write("---\n\n")
            
            # Enrichment results
            f.write("## Enrichment Results\n\n")
            f.write(f"- **Total Entities**: {len(self.results['entities'])}\n")
            f.write(f"- **Relevant**: {self.results['relevant_count']}\n")
            f.write(f"- **Rejected**: {self.results['rejected_count']}\n")
            f.write(f"- **API Calls**: {self.results['total_api_calls']}\n\n")
            
            # Entity details
            for entity in self.results['entities']:
                self._write_entity_details(f, entity)
        
        logger.info(f"✅ Output saved: {output_path}")
        return str(output_path)
    
    def _write_entity_details(self, f, entity: Dict[str, Any]):
        """Write entity details to output file."""
        entity_name = entity.get('entity_name', 'Unknown')
        entity_type = entity.get('entity_type', 'Unknown')
        is_relevant = entity.get('is_relevant', False)
        
        f.write(f"### {entity_name} ({entity_type})\n\n")
        
        if is_relevant:
            f.write(f"**Status**: ✅ RELEVANT (Confidence: {entity.get('confidence', 0):.2f})\n\n")
        else:
            f.write(f"**Status**: ❌ REJECTED\n")
            f.write(f"**Reason**: {entity.get('rejection_reason', 'Unknown')}\n\n")
        
        # Queries used
        if entity.get('raw_queries'):
            queries = entity['raw_queries']
            f.write("**Queries Used**:\n")
            if queries.get('spotify_query'):
                f.write(f"- Spotify: `{queries['spotify_query']}`\n")
            if queries.get('google_cse_query'):
                f.write(f"- Google CSE: `{queries['google_cse_query']}`\n")
            if queries.get('strategy_used'):
                f.write(f"- Strategy: `{queries['strategy_used']}`\n")
            f.write("\n")
        
        # Enriched data (if relevant)
        if is_relevant:
            filtered_data = entity.get('filtered_data', {})
            
            if filtered_data.get('spotify'):
                f.write("**Spotify**:\n")
                spotify = filtered_data['spotify']
                if spotify.get('url'):
                    f.write(f"- URL: {spotify['url']}\n")
                if spotify.get('genres'):
                    f.write(f"- Genres: {', '.join(spotify['genres'])}\n")
                f.write("\n")
            
            if filtered_data.get('social_media'):
                f.write("**Social Media**:\n")
                for platform, link in filtered_data['social_media'].items():
                    url = link if isinstance(link, str) else link.get('url', '')
                    if url:
                        f.write(f"- {platform.title()}: {url}\n")
                f.write("\n")
            
            if entity.get('consolidated_description'):
                f.write(f"**Description**: {entity['consolidated_description']}\n\n")
        
        f.write("---\n\n")


async def main():
    """Main execution."""
    parser = argparse.ArgumentParser(
        description='Run Stage 3 enrichment on existing vision data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    parser.add_argument(
        '--poster-id',
        help='Poster UUID to enrich'
    )
    parser.add_argument(
        '--image',
        help='Image filename to look up poster_id'
    )
    parser.add_argument(
        '--event-type',
        help='Override event type for experimentation (music|activism|art|general)'
    )
    parser.add_argument(
        '--output',
        help='Output directory for results',
        default='outputs/enrichment_experiments'
    )
    
    args = parser.parse_args()
    
    # Validate arguments
    if not args.poster_id and not args.image:
        parser.error("Must provide either --poster-id or --image")
    
    # Initialize runner
    runner = Stage3EnrichmentRunner(output_dir=Path(args.output))
    
    try:
        await runner.initialize()
        
        # Get poster_id
        poster_id = args.poster_id
        if not poster_id and args.image:
            poster_id = await runner.lookup_poster_id_by_filename(args.image)
            if not poster_id:
                print(f"\n❌ No poster found for image: {args.image}")
                return
        
        # Load vision data
        print(f"\n📥 Loading vision data for poster_id: {poster_id}")
        vision_data = await runner.load_vision_data_by_poster_id(poster_id)
        
        # Run enrichment
        await runner.run_enrichment(vision_data, event_type_override=args.event_type)
        
        # Generate output
        output_path = runner.generate_output_document(vision_data)
        
        print(f"\n{'='*80}")
        print("✅ STAGE 3 ENRICHMENT COMPLETE")
        print(f"{'='*80}")
        print(f"\n📄 Results saved to:\n   {output_path}\n")
        
    except Exception as e:
        logger.error(f"Enrichment failed: {e}", exc_info=True)
        print(f"\n❌ Enrichment failed: {e}")
        sys.exit(1)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())

