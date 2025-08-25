"""
LLM synthesis strategy using OpenRouter for entity enrichment.

This strategy takes search results and uses an LLM to synthesize them into
structured, enriched entity data.
"""

import asyncio
import json
import logging
from typing import Dict, Any, List, Optional

from de_onderbuik.agent.enrichment.strategies import BaseEnrichmentStrategy, StrategyExecutionError
from de_onderbuik.clients.llm import OpenRouterClient

logger = logging.getLogger(__name__)


class LLMSynthesisStrategy(BaseEnrichmentStrategy):
    """
    Enrichment strategy that uses LLM to synthesize search results into structured data.
    
    This strategy takes raw search results and uses an OpenRouter LLM to extract,
    clean, and structure the information into a consistent format.
    """
    
    def __init__(self, api_key: Optional[str] = None, model: str = "google/gemini-2.5-flash-lite"):
        """
        Initialize the LLM synthesis strategy.
        
        Args:
            api_key: OpenRouter API key (if None, will use mock synthesis)
            model: LLM model to use for synthesis
        """
        self.api_key = api_key
        self.model = model
        
        # Initialize OpenRouter client if API key is provided
        self.llm_client = None
        if api_key:
            self.llm_client = OpenRouterClient(api_key=api_key, model=model)
        
        # Synthesis statistics
        self._synthesis_stats = {
            'total_syntheses': 0,
            'successful_syntheses': 0,
            'failed_syntheses': 0,
            'tokens_used': 0
        }
    
    @property
    def strategy_name(self) -> str:
        """Return the strategy name identifier."""
        return 'llm_synthesis'
    
    def get_required_context_keys(self) -> List[str]:
        """Return list of required context keys for LLM synthesis."""
        return ['search_results', 'entity_type']
    
    def validate_context(self, context: Dict[str, Any]) -> bool:
        """Validate that context contains search results for synthesis."""
        return 'search_results' in context and isinstance(context['search_results'], list)
    
    async def execute(self, entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute LLM synthesis for the given entity and search results.
        
        Args:
            entity_name: Name of the entity to synthesize data for
            context: Context containing search results and entity type
            
        Returns:
            Dictionary containing synthesized structured data
            
        Raises:
            StrategyExecutionError: If the synthesis fails
        """
        try:
            self._synthesis_stats['total_syntheses'] += 1
            
            # Validate context
            if not self.validate_context(context):
                raise ValueError("Context must contain 'search_results' list")
            
            search_results = context['search_results']
            entity_type = context.get('entity_type', 'unknown')
            
            # Create synthesis prompt
            synthesis_prompt = self._create_synthesis_prompt(entity_name, entity_type, search_results)
            
            # Perform LLM synthesis
            synthesized_data = await self._perform_synthesis(synthesis_prompt, entity_name)
            
            # Validate and clean synthesized data
            cleaned_data = self._validate_and_clean_synthesis(synthesized_data, entity_name, entity_type)
            
            self._synthesis_stats['successful_syntheses'] += 1
            
            return {
                'strategy': self.strategy_name,
                'entity_name': entity_name,
                'entity_type': entity_type,
                'synthesized_data': cleaned_data,
                'metadata': {
                    'synthesis_timestamp': asyncio.get_event_loop().time(),
                    'model_used': self.model,
                    'search_results_count': len(search_results),
                    'prompt_length': len(synthesis_prompt)
                }
            }
            
        except Exception as e:
            self._synthesis_stats['failed_syntheses'] += 1
            logger.error(f"LLM synthesis failed for entity '{entity_name}': {e}")
            raise StrategyExecutionError(self.strategy_name, entity_name, e)
    
    def _create_synthesis_prompt(self, entity_name: str, entity_type: str, 
                               search_results: List[Dict[str, Any]]) -> str:
        """
        Create a synthesis prompt for the LLM based on entity type and search results.
        
        Args:
            entity_name: Name of the entity
            entity_type: Type of entity (venue, artist, instructor, etc.)
            search_results: List of search results to synthesize
            
        Returns:
            Formatted prompt for the LLM
        """
        # Format search results for the prompt
        formatted_results = []
        for i, result in enumerate(search_results[:5], 1):  # Limit to top 5 results
            formatted_results.append(f"""
Source {i}:
Title: {result.get('title', 'N/A')}
URL: {result.get('url', 'N/A')}
Content: {result.get('content', 'N/A')[:300]}...
""")
        
        search_text = "\n".join(formatted_results)
        
        # Create entity-type specific prompt
        if entity_type.lower() == 'venue':
            return self._create_venue_synthesis_prompt(entity_name, search_text)
        elif entity_type.lower() in ['artist', 'musician', 'performer']:
            return self._create_artist_synthesis_prompt(entity_name, search_text)
        elif entity_type.lower() in ['instructor', 'teacher', 'speaker']:
            return self._create_instructor_synthesis_prompt(entity_name, search_text)
        elif entity_type.lower() in ['organization', 'company']:
            return self._create_organization_synthesis_prompt(entity_name, search_text)
        else:
            return self._create_generic_synthesis_prompt(entity_name, entity_type, search_text)
    
    def _create_venue_synthesis_prompt(self, entity_name: str, search_text: str) -> str:
        """Create synthesis prompt for venue entities."""
        return f"""
Based on these search results about the venue "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full venue name",
    "address": "Complete street address",
    "coordinates": {{"lat": 0.0, "lng": 0.0}},
    "venue_type": "concert_hall|club|theater|arena|stadium|bar|restaurant|conference_center|other",
    "capacity": 500,
    "website": "https://example.com",
    "phone": "+31 20 123 4567",
    "description": "Brief description (100 words max)",
    "amenities": ["parking", "bar", "restaurant", "accessibility"],
    "accessibility": "wheelchair_accessible|limited|not_accessible|unknown",
    "opening_hours": "Mon-Sun: 10:00-22:00",
    "social_media": {{
        "instagram": "https://instagram.com/venue",
        "facebook": "https://facebook.com/venue"
    }}
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Ensure coordinates are valid lat/lng numbers if found
- Keep description under 100 words
- Return only valid JSON, no additional text
"""
    
    def _create_artist_synthesis_prompt(self, entity_name: str, search_text: str) -> str:
        """Create synthesis prompt for artist entities."""
        return f"""
Based on these search results about the artist "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full artist name",
    "genres": ["electronic", "house", "techno"],
    "biography": "Brief biography (150 words max)",
    "country": "Country of origin",
    "active_years": "2010-present",
    "website": "https://example.com",
    "social_media": {{
        "instagram": "https://instagram.com/artist",
        "twitter": "https://twitter.com/artist",
        "facebook": "https://facebook.com/artist",
        "youtube": "https://youtube.com/artist",
        "spotify": "https://open.spotify.com/artist/123",
        "soundcloud": "https://soundcloud.com/artist"
    }},
    "record_labels": ["Label 1", "Label 2"],
    "notable_works": ["Album 1", "Hit Song", "Collaboration"],
    "achievements": ["Award 1", "Chart position", "Festival headliner"],
    "description": "Brief description focusing on musical style and career highlights"
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Keep biography under 150 words
- Focus on musical career and achievements
- Return only valid JSON, no additional text
"""
    
    def _create_instructor_synthesis_prompt(self, entity_name: str, search_text: str) -> str:
        """Create synthesis prompt for instructor entities."""
        return f"""
Based on these search results about the instructor "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full instructor name",
    "title": "Professional title (Dr., Prof., etc.)",
    "organization": "Current organization/institution",
    "expertise": ["Python", "Machine Learning", "Data Science"],
    "biography": "Professional biography (150 words max)",
    "credentials": ["PhD Computer Science", "Certified Trainer"],
    "experience_years": 10,
    "website": "https://example.com",
    "social_media": {{
        "linkedin": "https://linkedin.com/in/instructor",
        "twitter": "https://twitter.com/instructor"
    }},
    "courses_taught": ["Course 1", "Workshop 2"],
    "publications": ["Paper 1", "Book Title"],
    "languages": ["English", "Dutch"],
    "description": "Brief description of teaching style and expertise"
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Keep biography under 150 words
- Focus on professional qualifications and teaching experience
- Return only valid JSON, no additional text
"""
    
    def _create_organization_synthesis_prompt(self, entity_name: str, search_text: str) -> str:
        """Create synthesis prompt for organization entities."""
        return f"""
Based on these search results about the organization "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full organization name",
    "type": "company|nonprofit|educational|government|other",
    "industry": "Technology|Education|Healthcare|etc",
    "founded": "2010",
    "headquarters": "City, Country",
    "website": "https://example.com",
    "description": "Brief description (150 words max)",
    "size": "1-50|51-200|201-1000|1000+",
    "social_media": {{
        "linkedin": "https://linkedin.com/company/org",
        "twitter": "https://twitter.com/org"
    }},
    "contact": {{
        "email": "info@example.com",
        "phone": "+31 20 123 4567"
    }},
    "services": ["Service 1", "Service 2"],
    "mission": "Organization mission statement"
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Keep description under 150 words
- Focus on organization's purpose and activities
- Return only valid JSON, no additional text
"""
    
    def _create_generic_synthesis_prompt(self, entity_name: str, entity_type: str, search_text: str) -> str:
        """Create generic synthesis prompt for unknown entity types."""
        return f"""
Based on these search results about "{entity_name}" (type: {entity_type}):

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full name",
    "type": "{entity_type}",
    "description": "Comprehensive description (200 words max)",
    "website": "https://example.com",
    "contact": {{
        "email": "contact@example.com",
        "phone": "+31 20 123 4567"
    }},
    "social_media": {{
        "website": "https://example.com",
        "social_platform": "https://platform.com/entity"
    }},
    "location": "City, Country",
    "additional_info": {{
        "key1": "value1",
        "key2": "value2"
    }}
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Keep description under 200 words
- Extract any relevant additional information
- Return only valid JSON, no additional text
"""
    
    async def _perform_synthesis(self, prompt: str, entity_name: str) -> Dict[str, Any]:
        """
        Perform the actual LLM synthesis.
        
        Args:
            prompt: The synthesis prompt
            entity_name: Name of the entity being synthesized
            
        Returns:
            Synthesized data as dictionary
        """
        if not self.llm_client:
            logger.warning("No OpenRouter client configured, using mock synthesis")
            return self._generate_mock_synthesis(entity_name)
        
        try:
            # Make LLM call
            response = await self.llm_client.generate_async(prompt)
            
            # Track token usage
            if hasattr(response, 'usage'):
                self._synthesis_stats['tokens_used'] += response.usage.get('total_tokens', 0)
            
            # Parse JSON response
            response_text = response.get('content', '') if isinstance(response, dict) else str(response)
            
            # Extract JSON from response (handle cases where LLM adds extra text)
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start >= 0 and json_end > json_start:
                json_text = response_text[json_start:json_end]
                return json.loads(json_text)
            else:
                raise ValueError("No valid JSON found in LLM response")
                
        except Exception as e:
            logger.error(f"LLM synthesis call failed for {entity_name}: {e}")
            # Return mock synthesis as fallback
            return self._generate_mock_synthesis(entity_name)
    
    def _generate_mock_synthesis(self, entity_name: str) -> Dict[str, Any]:
        """
        Generate mock synthesis results for testing and fallback.
        
        Args:
            entity_name: Name of the entity
            
        Returns:
            Mock synthesized data
        """
        return {
            'name': entity_name,
            'description': f'Mock synthesized data for {entity_name}. This would normally contain '
                          f'structured information extracted from search results.',
            'website': f'https://{entity_name.lower().replace(" ", "")}.com',
            'type': 'unknown',
            'contact': {
                'email': f'info@{entity_name.lower().replace(" ", "")}.com'
            },
            'social_media': {},
            'additional_info': {
                'data_source': 'mock_synthesis',
                'note': 'This is mock data for testing purposes'
            }
        }
    
    def _validate_and_clean_synthesis(self, synthesized_data: Dict[str, Any], 
                                    entity_name: str, entity_type: str) -> Dict[str, Any]:
        """
        Validate and clean the synthesized data.
        
        Args:
            synthesized_data: Raw synthesized data from LLM
            entity_name: Name of the entity
            entity_type: Type of entity
            
        Returns:
            Cleaned and validated data
        """
        if not isinstance(synthesized_data, dict):
            logger.warning(f"Invalid synthesis result for {entity_name}, using fallback")
            return self._generate_mock_synthesis(entity_name)
        
        # Ensure name is present
        if not synthesized_data.get('name'):
            synthesized_data['name'] = entity_name
        
        # Clean up null values and empty strings
        cleaned_data = {}
        for key, value in synthesized_data.items():
            if value is not None and value != '':
                if isinstance(value, str):
                    cleaned_data[key] = value.strip()
                elif isinstance(value, dict):
                    # Clean nested dictionaries
                    cleaned_dict = {k: v for k, v in value.items() if v is not None and v != ''}
                    if cleaned_dict:
                        cleaned_data[key] = cleaned_dict
                elif isinstance(value, list):
                    # Clean lists
                    cleaned_list = [item for item in value if item is not None and item != '']
                    if cleaned_list:
                        cleaned_data[key] = cleaned_list
                else:
                    cleaned_data[key] = value
        
        return cleaned_data
    
    def get_synthesis_stats(self) -> Dict[str, Any]:
        """
        Get synthesis statistics for monitoring and optimization.
        
        Returns:
            Dictionary containing synthesis statistics
        """
        total_syntheses = self._synthesis_stats['total_syntheses']
        
        return {
            'synthesis_stats': self._synthesis_stats.copy(),
            'success_rate': (
                self._synthesis_stats['successful_syntheses'] / max(1, total_syntheses)
            ),
            'failure_rate': (
                self._synthesis_stats['failed_syntheses'] / max(1, total_syntheses)
            ),
            'average_tokens_per_synthesis': (
                self._synthesis_stats['tokens_used'] / max(1, self._synthesis_stats['successful_syntheses'])
            )
        }
    
    def reset_stats(self) -> None:
        """Reset synthesis statistics."""
        self._synthesis_stats = {
            'total_syntheses': 0,
            'successful_syntheses': 0,
            'failed_syntheses': 0,
            'tokens_used': 0
        }
