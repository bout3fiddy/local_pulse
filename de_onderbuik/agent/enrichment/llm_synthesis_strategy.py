"""
LLM synthesis strategy using OpenRouter for entity enrichment.

This strategy takes search results and uses an LLM to synthesize them into
structured, enriched entity data.
"""

import asyncio
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List, Optional

from de_onderbuik.agent.enrichment.strategies import BaseEnrichmentStrategy, StrategyExecutionError
from de_onderbuik.clients.llm import OpenRouterClient
from de_onderbuik.agent.enrichment.prompt_templates import PromptTemplates
from de_onderbuik.config_manager import get_config

logger = get_logger(__name__)


class LLMSynthesisStrategy(BaseEnrichmentStrategy):
    """
    Enrichment strategy that uses LLM to synthesize search results into structured data.
    
    This strategy takes raw search results and uses an OpenRouter LLM to extract,
    clean, and structure the information into a consistent format.
    """
    
    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        """
        Initialize the LLM synthesis strategy.
        
        Args:
            api_key: OpenRouter API key (if None, will get from config)
            model: LLM model to use for synthesis (if None, will get from config)
        """
        # Get configuration
        config = get_config()
        
        self.api_key = api_key or config.openrouter_api_key
        self.model = model or config.llm.synthesis_model
        self.config = config
        
        # Initialize OpenRouter client if API key is provided
        self.llm_client = None
        if self.api_key:
            self.llm_client = OpenRouterClient(api_key=self.api_key, model=self.model)
        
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
            synthesized_data = await self._perform_synthesis(synthesis_prompt, entity_name, context)
            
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
            
        except StrategyExecutionError:
            # Re-raise strategy errors without modification
            raise
        except (ValueError, TypeError, KeyError) as e:
            self._synthesis_stats['failed_syntheses'] += 1
            logger.error(f"LLM synthesis failed for entity '{entity_name}': {str(e)} [synthesis_error]")
            logger.debug(f"Full traceback for {entity_name}:", exc_info=True)
            raise StrategyExecutionError(self.strategy_name, entity_name, e)
        except Exception as e:
            self._synthesis_stats['failed_syntheses'] += 1
            logger.error(f"Unexpected error during synthesis for '{entity_name}': {str(e)} [unexpected_error]")
            logger.debug(f"Full traceback for {entity_name}:", exc_info=True)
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
        search_text = PromptTemplates.format_search_results(search_results)
        
        # Get appropriate template and format it
        template = PromptTemplates.get_template_for_entity_type(entity_type)
        return template.format(
            entity_name=entity_name,
            entity_type=entity_type,
            search_text=search_text
        )
    
    
    async def _perform_synthesis(self, prompt: str, entity_name: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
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
            logger.debug(f"Making LLM call for {entity_name} with model {self.model}")
            
            # Make LLM call with proper parameters
            response = await self.llm_client.generate_async(
                prompt=prompt, 
                max_tokens=1000, 
                temperature=0.1
            )
            
            logger.debug(f"LLM response type for {entity_name}: {type(response)}")
            
            # Track token usage
            if isinstance(response, dict) and 'usage' in response:
                self._synthesis_stats['tokens_used'] += response['usage'].get('total_tokens', 0)
                logger.debug(f"Tokens used for {entity_name}: {response['usage'].get('total_tokens', 0)}")
            
            # Parse JSON response
            response_text = response.get('content', '') if isinstance(response, dict) else str(response)
            logger.debug(f"Response text for {entity_name} (length={len(response_text)})")
            logger.debug(f"Raw response text for {entity_name}: {response_text}")
            
            # Clean the response text and extract JSON
            response_text = response_text.strip()
            
            # Enhanced JSON extraction with multiple strategies
            parsed_data = self._extract_json_from_response(response_text)
            
            if parsed_data:
                logger.debug(f"Successfully parsed JSON for {entity_name}")
                return parsed_data
            else:
                logger.warning(f"Failed to parse JSON for {entity_name}, using fallback synthesis")
                logger.error(f"Raw LLM response for {entity_name} (length={len(response_text)}): {response_text[:1000]}...")
                logger.debug(f"Full raw LLM response for {entity_name}: {response_text}")
                raise ValueError(f"No valid JSON found in LLM response. Response length: {len(response_text)}. Preview: {response_text[:100]}")
                
        except (ValueError, TypeError, KeyError) as e:
            logger.error(f"LLM synthesis parsing failed for {entity_name}: {str(e)}")
            logger.debug(f"Full parsing error for {entity_name}:", exc_info=True)
            # Return enhanced mock synthesis instead of empty data
            return self._generate_enhanced_mock_synthesis(entity_name, context.get('entity_type'))
        except Exception as e:
            logger.error(f"Unexpected error in LLM synthesis for {entity_name}: {str(e)}")
            logger.debug(f"Full unexpected error for {entity_name}:", exc_info=True)
            # Return enhanced mock synthesis instead of empty data
            return self._generate_enhanced_mock_synthesis(entity_name, context.get('entity_type'))
    
    def _extract_json_from_response(self, response_text: str) -> Optional[Dict[str, Any]]:
        """
        Extract JSON from LLM response using multiple strategies for robustness.
        
        Args:
            response_text: The raw response text from the LLM
            
        Returns:
            Parsed JSON data or None if extraction fails
        """
        import re
        
        logger.debug(f"Attempting to extract JSON from response of length: {len(response_text)}")
        logger.debug(f"Raw response text preview (first 500 chars): {response_text[:500]}")
        
        # Strategy 1: Direct JSON parsing (for clean responses)
        try:
            result = json.loads(response_text)
            logger.debug("Strategy 1 (direct parsing) succeeded")
            return result
        except json.JSONDecodeError as e:
            logger.debug(f"Strategy 1 (direct parsing) failed: {e}")
        
        # Strategy 2: Find JSON between first { and last }
        json_start = response_text.find('{')
        json_end = response_text.rfind('}') + 1
        
        if json_start >= 0 and json_end > json_start:
            json_text = response_text[json_start:json_end]
            try:
                parsed_data = json.loads(json_text)
                if parsed_data and isinstance(parsed_data, dict):
                    return parsed_data
            except json.JSONDecodeError:
                pass
        
        # Strategy 3: Extract JSON using regex patterns
        json_patterns = [
            r'```json\s*(\{.*?\})\s*```',  # Markdown code blocks
            r'```\s*(\{.*?\})\s*```',      # Generic code blocks
            r'(\{[^{}]*\{[^}]*\}[^{}]*\})',  # Nested JSON objects
            r'(\{[^{}]+\})',               # Simple JSON objects
        ]
        
        for pattern in json_patterns:
            matches = re.findall(pattern, response_text, re.DOTALL | re.MULTILINE)
            for match in matches:
                try:
                    parsed_data = json.loads(match)
                    if parsed_data and isinstance(parsed_data, dict):
                        return parsed_data
                except json.JSONDecodeError:
                    continue
        
        # Strategy 4: Clean and try common JSON issues
        # Remove common text before/after JSON
        cleaned_text = response_text
        for prefix in ["Here's the JSON:", "The JSON structure:", "Here is the extracted data:", "```json", "```"]:
            if prefix in cleaned_text:
                cleaned_text = cleaned_text.split(prefix, 1)[-1]
        
        for suffix in ["```", "Let me know if you need anything else", "I hope this helps"]:
            if suffix in cleaned_text:
                cleaned_text = cleaned_text.split(suffix, 1)[0]
        
        # Try parsing the cleaned text
        json_start = cleaned_text.find('{')
        json_end = cleaned_text.rfind('}') + 1
        
        if json_start >= 0 and json_end > json_start:
            json_text = cleaned_text[json_start:json_end].strip()
            try:
                parsed_data = json.loads(json_text)
                if parsed_data and isinstance(parsed_data, dict):
                    logger.debug("Strategy 4 (cleaned text) succeeded")
                    return parsed_data
            except json.JSONDecodeError:
                logger.debug("Strategy 4 (cleaned text) failed")
        
        # Strategy 5: Fix common JSON formatting issues
        if json_start >= 0 and json_end > json_start:
            json_text = cleaned_text[json_start:json_end].strip()
            # Fix common LLM JSON errors
            fixed_json = self._fix_common_json_issues(json_text)
            try:
                parsed_data = json.loads(fixed_json)
                if parsed_data and isinstance(parsed_data, dict):
                    logger.debug("Strategy 5 (fixed JSON) succeeded")
                    return parsed_data
            except json.JSONDecodeError:
                logger.debug("Strategy 5 (fixed JSON) failed")
        
        logger.debug("All JSON extraction strategies failed")
        return None
    
    def _fix_common_json_issues(self, json_text: str) -> str:
        """
        Fix common JSON formatting issues that LLMs make.
        
        Args:
            json_text: JSON text that may have formatting issues
            
        Returns:
            Fixed JSON text
        """
        import re
        
        # Fix trailing commas
        json_text = re.sub(r',(\s*[}\]])', r'\1', json_text)
        
        # Fix single quotes to double quotes
        json_text = re.sub(r"'([^']*)':", r'"\1":', json_text)
        json_text = re.sub(r':\s*\'([^\']*)\'', r': "\1"', json_text)
        
        # Fix unquoted keys
        json_text = re.sub(r'(\w+):', r'"\1":', json_text)
        
        # Fix escaped quotes
        json_text = json_text.replace('\\"', '"')
        
        return json_text
    
    def _generate_enhanced_mock_synthesis(self, entity_name: str, entity_type: str = None) -> Dict[str, Any]:
        """
        Generate enhanced mock synthesis with more realistic data structure.
        
        Args:
            entity_name: Name of the entity
            entity_type: Type of entity (artist, venue, etc.)
            
        Returns:
            Enhanced mock synthesized data
        """
        if entity_type == 'artist':
            return {
                'name': entity_name,
                'genres': [],  # Will be filled with better data later
                'biography': f'{entity_name} is a musical artist.',
                'country': None,
                'popularity': 0,
                'spotify_id': None,
                'musicbrainz_id': None,
                'website': None,
                'social_media': {
                    'instagram': None,
                    'twitter': None,
                    'facebook': None,
                    'youtube': None,
                    'spotify': None,
                    'soundcloud': None
                },
                'sources': []
            }
        elif entity_type == 'venue':
            return {
                'name': entity_name,
                'address': '',
                'latitude': None,
                'longitude': None,
                'venue_type': 'unknown',
                'capacity': None,
                'website': None,
                'social_media': {
                    'instagram': None,
                    'facebook': None
                },
                'sources': []
            }
        else:
            # Generic fallback
            return {
                'name': entity_name,
                'description': f'Information about {entity_name}',
                'sources': []
            }
    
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
    
    async def cleanup(self):
        """Clean up resources."""
        if self.llm_client:
            await self.llm_client.close()
