"""
Provider-agnostic web enrichment strategy.

This strategy uses pluggable search providers to gather information
and then synthesizes it using LLM prompts.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List, Optional

from de_onderbuik.agent.enrichment.strategies import BaseEnrichmentStrategy, StrategyExecutionError
from de_onderbuik.agent.enrichment.providers import BaseSearchProvider
from de_onderbuik.agent.enrichment.prompt_templates import PromptTemplates

logger = get_logger(__name__)


class WebEnrichmentStrategy(BaseEnrichmentStrategy):
    """
    Provider-agnostic web enrichment strategy.
    
    Uses configurable search providers and intelligent query construction
    with fallback logic and LLM synthesis.
    """

    def __init__(self, search_provider: BaseSearchProvider, llm_client=None):
        """
        Initialize the web enrichment strategy.
        
        Args:
            search_provider: The search provider to use
            llm_client: Optional LLM client for synthesis
        """
        self.search_provider = search_provider
        self.llm_client = llm_client

        # Strategy statistics
        self._stats = {
            'total_searches': 0,
            'successful_searches': 0,
            'fallback_searches': 0,
            'synthesis_calls': 0
        }

    @property
    def strategy_name(self) -> str:
        """Return strategy name."""
        return 'web_enrichment'

    def get_required_context_keys(self) -> List[str]:
        """Return helpful context keys."""
        return ['entity_type', 'location_hint', 'event_type']

    async def execute(self, entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute web enrichment with two-step fallback and synthesis.
        
        Args:
            entity_name: Entity to enrich
            context: Enrichment context
            
        Returns:
            Enriched entity data with synthesis
        """
        try:
            self._stats['total_searches'] += 1

            # Step 1: Simple search
            simple_query = self._construct_simple_query(entity_name, context)
            search_results = await self.search_provider.search(simple_query, context)

            # Step 2: Check if we need enriched search
            if self._needs_enriched_search(search_results, context):
                logger.info(f"Simple search insufficient for {entity_name}, trying enriched search")
                enriched_query = self._construct_enriched_query(entity_name, context)
                search_results = await self.search_provider.search(enriched_query, context)
                self._stats['fallback_searches'] += 1

            # Ensure search_results is valid
            if not search_results:
                logger.warning(f"No search results returned for {entity_name}")
                search_results = {'provider': 'unknown', 'retrieved_at': None, 'organic_results': []}

            # Step 3: Process results using structured-data-first approach
            processed_data = self._process_search_results(search_results, entity_name, context)

            # Step 4: Synthesize using LLM if available
            if self.llm_client:
                synthesized_data = await self._synthesize_with_llm(processed_data, entity_name, context)
                processed_data.update(synthesized_data)
                self._stats['synthesis_calls'] += 1

            self._stats['successful_searches'] += 1

            return {
                'strategy': self.strategy_name,
                'entity_name': entity_name,
                'provider': search_results.get('provider', 'unknown'),
                'enriched_data': processed_data,
                'search_results': search_results.get('search_results', []),  # Pass through standardized search results
                'metadata': {
                    'search_timestamp': search_results.get('retrieved_at'),
                    'used_fallback': self._stats['fallback_searches'] > 0,
                    'synthesized': self.llm_client is not None
                }
            }

        except Exception as e:
            logger.error(f"Web enrichment failed for {entity_name}: {e}")
            raise StrategyExecutionError(self.strategy_name, entity_name, e)

    def _construct_simple_query(self, entity_name: str, context: Dict[str, Any]) -> str:
        """
        Construct a simple, focused search query.
        
        Args:
            entity_name: Name of entity
            context: Search context
            
        Returns:
            Simple search query
        """
        entity_type = context.get('entity_type', '').lower()

        # Simple queries for first attempt
        if entity_type == 'artist':
            return f'"{entity_name}" music'
        elif entity_type == 'venue':
            return f'"{entity_name}" venue'
        elif entity_type in ['instructor', 'speaker']:
            return f'"{entity_name}" instructor'
        elif entity_type == 'organization':
            return f'"{entity_name}" organization'
        else:
            return f'"{entity_name}"'

    def _construct_enriched_query(self, entity_name: str, context: Dict[str, Any]) -> str:
        """
        Construct an enriched search query with more context.
        
        Args:
            entity_name: Name of entity
            context: Search context
            
        Returns:
            Context-enriched search query
        """
        entity_type = context.get('entity_type', '').lower()
        location_hint = context.get('location_hint', '')
        event_type = context.get('event_type', '')

        # More detailed queries for second attempt
        if entity_type == 'artist':
            query = f'"{entity_name}" music artist biography spotify instagram'
            if event_type:
                query += f' {event_type}'
        elif entity_type == 'venue':
            query = f'"{entity_name}" venue location address events'
            if location_hint:
                query += f' {location_hint}'
        elif entity_type in ['instructor', 'speaker']:
            query = f'"{entity_name}" instructor teacher professor credentials biography'
        elif entity_type == 'organization':
            query = f'"{entity_name}" organization company about contact information'
        else:
            query = f'"{entity_name}" information about biography'

        return query

    def _needs_enriched_search(self, search_results: Dict[str, Any], context: Dict[str, Any]) -> bool:
        """
        Determine if we need to do an enriched search.
        
        Args:
            search_results: Results from simple search
            context: Search context
            
        Returns:
            True if enriched search is needed
        """
        # Check if we have sufficient structured data
        has_knowledge_graph = search_results.get('knowledge_graph') is not None
        has_profiles = search_results.get('profiles') is not None
        organic_count = len(search_results.get('organic_results', []))

        # Need enriched search if:
        # - No knowledge graph or profiles AND few organic results
        # - OR specifically for artists, no music-specific structured data
        entity_type = context.get('entity_type', '').lower()

        if entity_type == 'artist':
            has_music_data = (
                search_results.get('albums') is not None or
                search_results.get('listen') is not None or
                (has_knowledge_graph and 'music' in str(search_results.get('knowledge_graph', {})).lower())
            )
            return not has_music_data and organic_count == 0

        # For other entities, need enriched search if no structured data and no results
        return not (has_knowledge_graph or has_profiles) and organic_count == 0

    def _process_search_results(self, search_results: Dict[str, Any], 
                              entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process search results using structured-data-first approach.
        
        Prioritizes knowledge_graph > profiles > other structured > organic snippets.
        """
        processed_data = {
            'name': entity_name,
            'type': context.get('entity_type', 'unknown'),
            'sources': []
        }

        # Priority 1: Knowledge Graph (most reliable)
        knowledge_graph = search_results.get('knowledge_graph')
        if knowledge_graph:
            processed_data.update(self._extract_from_knowledge_graph(knowledge_graph, context))
            processed_data['sources'].append('knowledge_graph')

        # Priority 2: Profiles (structured biographical data)
        profiles = search_results.get('profiles')
        if profiles:
            processed_data.update(self._extract_from_profiles(profiles, context))
            processed_data['sources'].append('profiles')

        # Priority 3: Other structured fields
        for field in ['albums', 'listen', 'inline_images']:
            field_data = search_results.get(field)
            if field_data:
                processed_data[field] = field_data
                processed_data['sources'].append(field)

        # Priority 4: Organic results (least reliable, most work)
        organic_results = search_results.get('organic_results', [])
        if organic_results and not processed_data.get('sources'):
            # Only use organic results if we have no structured data
            processed_data.update(self._extract_from_organic_results(organic_results, entity_name, context))
            processed_data['sources'].append('organic_synthesis')

        # Add retrieval timestamp
        processed_data['retrieved_at'] = search_results.get('retrieved_at')

        return processed_data

    def _extract_from_knowledge_graph(self, knowledge_graph: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Extract information from knowledge graph data."""
        extracted = {}

        entity_type = context.get('entity_type', '').lower()

        if entity_type == 'artist':
            # Extract artist-specific fields
            extracted['description'] = knowledge_graph.get('description')
            extracted['genres'] = knowledge_graph.get('genres', [])
            extracted['birth_date'] = knowledge_graph.get('born')
            extracted['nationality'] = knowledge_graph.get('nationality')

        elif entity_type == 'venue':
            # Extract venue-specific fields
            extracted['address'] = knowledge_graph.get('address')
            extracted['coordinates'] = knowledge_graph.get('coordinates')
            extracted['description'] = knowledge_graph.get('description')

        # Generic fields
        extracted['website'] = knowledge_graph.get('website')

        return {k: v for k, v in extracted.items() if v is not None}

    def _extract_from_profiles(self, profiles: List[Dict[str, Any]], context: Dict[str, Any]) -> Dict[str, Any]:
        """Extract information from profile data."""
        if not profiles:
            return {}

        # Use the first/best profile
        profile = profiles[0]

        extracted = {
            'biography': profile.get('description'),
            'profile_source': profile.get('source')
        }

        return {k: v for k, v in extracted.items() if v is not None}

    def _extract_from_organic_results(self, organic_results: List[Dict[str, Any]], 
                                    entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Extract information from organic search results (fallback)."""
        # This is the most complex extraction - combine snippets for synthesis
        combined_text = ""
        sources = []

        for result in organic_results[:5]:  # Limit to top 5 results
            title = result.get('title', '')
            snippet = result.get('content', '')
            url = result.get('url', '')

            if snippet:
                combined_text += f"From {title}: {snippet}\n\n"
                sources.append(url)

        return {
            'raw_search_text': combined_text,
            'organic_sources': sources,
            'needs_synthesis': True  # Flag for LLM synthesis
        }

    async def _synthesize_with_llm(self, processed_data: Dict[str, Any], 
                                 entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Synthesize information using LLM with appropriate templates.
        
        Args:
            processed_data: Processed search data
            entity_name: Entity name
            context: Context including entity_type
            
        Returns:
            Synthesized structured data
        """
        if not self.llm_client or not processed_data.get('needs_synthesis'):
            return {}

        entity_type = context.get('entity_type', 'generic')

        # Get appropriate template
        template = PromptTemplates.get_template_for_entity_type(entity_type)

        # Format search text
        search_text = processed_data.get('raw_search_text', '')
        if not search_text:
            # Create search text from available data
            search_text = self._format_data_for_synthesis(processed_data)

        # Fill template
        prompt = template.format(
            entity_name=entity_name,
            entity_type=entity_type,
            search_text=search_text
        )

        try:
            # Call LLM (implementation depends on your LLM client)
            response = await self.llm_client.generate(prompt)

            # Parse JSON response
            import json
            synthesized = json.loads(response)

            return {
                'synthesized_data': synthesized,
                'synthesis_prompt_used': entity_type,
                'synthesis_successful': True
            }

        except Exception as e:
            logger.error(f"LLM synthesis failed: {e}")
            return {
                'synthesis_successful': False,
                'synthesis_error': str(e)
            }

    def _format_data_for_synthesis(self, processed_data: Dict[str, Any]) -> str:
        """Format existing processed data for LLM synthesis."""
        formatted_parts = []

        if processed_data.get('description'):
            formatted_parts.append(f"Description: {processed_data['description']}")

        if processed_data.get('biography'):
            formatted_parts.append(f"Biography: {processed_data['biography']}")

        if processed_data.get('website'):
            formatted_parts.append(f"Website: {processed_data['website']}")

        return "\n".join(formatted_parts) if formatted_parts else "Limited information available."

    def get_stats(self) -> Dict[str, Any]:
        """Get strategy statistics."""
        return self._stats.copy()


# Backwards compatibility alias
TavilySearchStrategy = WebEnrichmentStrategy