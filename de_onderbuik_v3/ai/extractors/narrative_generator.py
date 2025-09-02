"""
Narrative context generator for natural language descriptions

This module implements the narrative context generation service that creates
rich, flowing prose descriptions from event posters optimized for semantic
search and LLM consumption.

Key Features:
- Natural language generation optimized for embeddings
- Contextual inference and atmosphere description
- Quality validation and enhancement
- Configurable model parameters

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Main narrative generation system prompt for converting posters to rich descriptions
# Model: thinking task (thinking capability)
# Input tokens: ~600-800 (system prompt + user instruction + image processing)
# Output tokens: ~400-800 (200-800 word narrative as specified)
# Cost per query: ~$0.003-0.008 (vision model costs for image processing)
# Used in: generate() method for creating natural language descriptions from posters
NARRATIVE_SYSTEM_PROMPT = """You are an expert at converting event posters into detailed, natural language descriptions.

Your task is to create a flowing, narrative description that captures ALL visible information from the poster while maintaining a natural, conversational tone.

Requirements:
1. Write in flowing prose with proper paragraphs - NO lists, bullet points, or structured formats
2. Include ALL visible text, dates, times, venues, and information about ALL participants (artists, speakers, organizers, hosts, DJs, performers, etc.)
3. Describe the visual style, atmosphere, and design elements
4. Add contextual interpretation where appropriate (e.g., "This appears to be a tech conference" or "The professional layout suggests a business workshop")
5. Write as if describing to someone who cannot see the image
6. Aim for 200-800 words of rich, descriptive content
7. Emphasize searchable information: venue details, participant names and roles, dates, topics, atmosphere
8. Include inferred context that helps with discovery (e.g., "likely appeals to entrepreneurs..." or "perfect for music lovers...")

DO NOT:
- Use structured formats, JSON, lists, or bullet points
- Write in a robotic or overly formal tone
- Skip any visible information
- Use markdown formatting or special characters

Remember: This description will be used for semantic search, so be thorough and descriptive while maintaining natural language flow."""

# User prompt for initial narrative generation from poster image
# Model: thinking task (thinking capability)
# Input tokens: ~100-150 (instruction text)
# Output tokens: Included in main narrative generation above
# Cost per query: Included in main generation cost above
# Used in: generate() method as user instruction for describing poster
NARRATIVE_USER_PROMPT = """Please describe this event poster in detail, creating a rich narrative that captures all information and atmosphere."""

# Enhancement system prompt for incorporating missing entities into narratives
# Model: thinking task (thinking capability)
# Input tokens: ~100-150 (system prompt)
# Output tokens: ~200-600 (enhanced narrative)
# Cost per query: ~$0.001-0.003 (enhancement operation)
# Used in: validate_with_metadata() method when key entities are missing from narrative
ENHANCEMENT_SYSTEM_PROMPT = """You are an expert at enhancing narratives with missing information while maintaining natural flow."""

# User prompt template for enhancing narratives with missing entity information
# Model: thinking task (thinking capability)
# Input tokens: ~300-800 (prompt + missing entities + original narrative)
# Output tokens: ~200-600 (enhanced narrative)
# Cost per query: ~$0.001-0.003 (enhancement operation cost)
# Used in: validate_with_metadata() method to incorporate missing entities naturally
ENHANCEMENT_USER_PROMPT = """Please naturally incorporate these missing details into the narrative: {missing_entities}

Original narrative:
{context}"""

# Content expansion prompt for narratives that are too brief
# Model: thinking task (thinking capability)
# Input tokens: ~400-1000 (prompt + brief content + image processing)
# Output tokens: ~400-800 (expanded narrative)
# Cost per query: ~$0.002-0.005 (re-processing with image)
# Used in: _enhance_content() method when narrative is under 200 words
CONTENT_EXPANSION_PROMPT = """The following description is too brief. Please expand it with more detail about the atmosphere, visual design, and any additional context you can infer:

{content}"""

# Content simplification prompt for improving readability of complex narratives
# Model: thinking task (thinking capability)
# Input tokens: ~300-600 (prompt + complex content)
# Output tokens: ~200-500 (simplified readable content)
# Cost per query: ~$0.001-0.003 (text-only simplification)
# Used in: _simplify_content() method when readability score is too low
CONTENT_SIMPLIFICATION_PROMPT = """Please rewrite the following description to be more readable and conversational while keeping all the information:

{content}"""

# System prompt for content simplification providing readability expertise
# Model: thinking task (thinking capability)
# Input tokens: ~100-150 (system context)
# Output tokens: Included in simplification response above
# Cost per query: Included in simplification cost above
# Used in: _simplify_content() method to set model role as readability expert
CONTENT_SIMPLIFICATION_SYSTEM_PROMPT = """You are an expert at rewriting complex text to be more readable while preserving all information."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import base64
import json
import time
from typing import Dict, Optional

import aiohttp
import structlog
from textstat import flesch_reading_ease

from ...core.config.settings import Settings
from ...core.models.extraction import NarrativeContext
from ..config.models import get_model_config_for_task


logger = structlog.get_logger(__name__)


class NarrativeGenerator:
    """
    Service for generating natural language narrative contexts from images.
    
    Creates rich, descriptive narratives optimized for semantic search
    and LLM consumption, avoiding structured data formats.
    """
    
    def __init__(self, settings: Settings):
        """
        Initialize the narrative generator.
        
        @param settings: Application settings containing API configuration
        @type settings: Settings
        """
        self.settings = settings
        self.api_key = settings.openrouter_api_key.get_secret_value()
        
        # Get model configuration for thinking tasks
        model_config = get_model_config_for_task("thinking")
        self.model = model_config["model"]
        self.temperature = model_config["temperature"]
        self.max_tokens = model_config["max_tokens"]
        
        self.logger = logger.bind(
            service="narrative_generator",
            model=self.model
        )
        
        # API configuration
        self.api_url = "https://openrouter.ai/api/v1/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://deonderbuik.nl",
            "X-Title": "De Onderbuik v3 Narrative Generator",
            "Content-Type": "application/json"
        }
    
    async def generate(self, image_bytes: bytes) -> NarrativeContext:
        """
        Generate a narrative context from an image.
        
        @param image_bytes: The image bytes to process
        @type image_bytes: bytes
        @return: Generated narrative context
        @rtype: NarrativeContext
        @raises: Exception if generation fails
        """
        start_time = time.time()
        
        try:
            self.logger.info(
                "Starting narrative generation",
                image_size=len(image_bytes)
            )
            
            # Convert image to base64
            image_base64 = base64.b64encode(image_bytes).decode('utf-8')
            
            # Prepare the request
            messages = [
                {
                    "role": "system",
                    "content": NARRATIVE_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": NARRATIVE_USER_PROMPT
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_base64}"
                            }
                        }
                    ]
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens
            }
            
            # Make the API call
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise Exception(f"API error {response.status}: {error_text}")
                    
                    result = await response.json()
            
            # Extract the generated content
            if not result.get("choices") or not result["choices"][0].get("message"):
                raise Exception("Invalid API response structure")
            
            content = result["choices"][0]["message"]["content"]
            
            # Validate and enhance if needed
            content = await self._validate_and_enhance(content, image_bytes)
            
            # Calculate metrics
            generation_time_ms = int((time.time() - start_time) * 1000)
            word_count = len(content.split())
            readability_score = flesch_reading_ease(content)
            includes_inference = any(
                phrase in content.lower() 
                for phrase in ["appears to", "seems to", "likely", "suggests", "probably"]
            )
            
            self.logger.info(
                "Narrative generation completed",
                word_count=word_count,
                readability_score=readability_score,
                generation_time_ms=generation_time_ms
            )
            
            return NarrativeContext(
                content=content,
                word_count=word_count,
                readability_score=readability_score,
                includes_inference=includes_inference,
                generation_model=self.model,
                generation_time_ms=generation_time_ms
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to generate narrative",
                error=str(e),
                error_type=type(e).__name__
            )
            raise
    
    async def _validate_and_enhance(
        self, 
        content: str, 
        image_bytes: bytes
    ) -> str:
        """
        Validate and potentially enhance the generated narrative.
        
        @param content: The generated content to validate
        @type content: str
        @param image_bytes: Original image for potential re-generation
        @type image_bytes: bytes
        @return: Validated and potentially enhanced content
        @rtype: str
        """
        # Check minimum length
        word_count = len(content.split())
        if word_count < 200:
            self.logger.warning(
                "Content too short, requesting enhancement",
                word_count=word_count
            )
            return await self._enhance_content(content, image_bytes)
        
        # Check for structured data
        structured_indicators = ["{", "}", "[", "]", "JSON", "```"]
        structured_count = sum(content.count(ind) for ind in structured_indicators)
        if structured_count > 5:
            self.logger.warning(
                "Content appears structured, regenerating",
                structured_count=structured_count
            )
            return await self._regenerate_with_emphasis(image_bytes)
        
        # Check readability
        try:
            readability = flesch_reading_ease(content)
            if readability < 30:  # Very difficult to read
                self.logger.warning(
                    "Content readability too low",
                    readability=readability
                )
                return await self._simplify_content(content)
        except:
            # If readability calculation fails, continue
            pass
        
        return content
    
    async def _enhance_content(
        self, 
        content: str, 
        image_bytes: bytes
    ) -> str:
        """
        Enhance content that is too short.
        
        @param content: The content to enhance
        @type content: str
        @param image_bytes: Original image for reference
        @type image_bytes: bytes
        @return: Enhanced content
        @rtype: str
        """
        try:
            image_base64 = base64.b64encode(image_bytes).decode('utf-8')
            
            messages = [
                {
                    "role": "system",
                    "content": NARRATIVE_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": CONTENT_EXPANSION_PROMPT.format(content=content)
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_base64}"
                            }
                        }
                    ]
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        enhanced = result["choices"][0]["message"]["content"]
                        if len(enhanced.split()) > len(content.split()):
                            return enhanced
            
        except Exception as e:
            self.logger.error(
                "Failed to enhance content",
                error=str(e)
            )
        
        return content
    
    async def _regenerate_with_emphasis(self, image_bytes: bytes) -> str:
        """
        Regenerate content with stronger emphasis on natural language.
        
        @param image_bytes: The image to process
        @type image_bytes: bytes
        @return: Regenerated content
        @rtype: str
        """
        try:
            # Modify temperature and prompt for better results
            original_temp = self.temperature
            self.temperature = 0.8  # Slightly higher for more natural language
            
            result = await self.generate(image_bytes)
            
            self.temperature = original_temp
            return result.content
            
        except Exception as e:
            self.logger.error(
                "Failed to regenerate content",
                error=str(e)
            )
            # Return a basic fallback
            return "Event poster requiring manual review. Unable to generate proper narrative description."
    
    async def _simplify_content(self, content: str) -> str:
        """
        Simplify content that is too complex.
        
        @param content: The content to simplify
        @type content: str
        @return: Simplified content
        @rtype: str
        """
        try:
            messages = [
                {
                    "role": "system",
                    "content": CONTENT_SIMPLIFICATION_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": CONTENT_SIMPLIFICATION_PROMPT.format(content=content)
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.5,
                "max_tokens": self.max_tokens
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        return result["choices"][0]["message"]["content"]
            
        except Exception as e:
            self.logger.error(
                "Failed to simplify content",
                error=str(e)
            )
        
        return content
    
    async def validate_with_metadata(
        self,
        context: str,
        metadata: Dict[str, any]
    ) -> str:
        """
        Validate that context contains key entities from metadata.
        
        @param context: The narrative context to validate
        @type context: str
        @param metadata: Extracted metadata to check against
        @type metadata: Dict[str, any]
        @return: Validated and potentially enhanced context
        @rtype: str
        """
        required_entities = []
        
        if metadata.get("venue_name"):
            required_entities.append(metadata["venue_name"])
        if metadata.get("city"):
            required_entities.append(metadata["city"])
        if metadata.get("artist_names"):
            required_entities.extend(metadata["artist_names"][:3])  # Check top 3 artists
        
        context_lower = context.lower()
        missing_entities = [
            entity for entity in required_entities
            if entity and entity.lower() not in context_lower
        ]
        
        if missing_entities:
            self.logger.warning(
                "Key entities missing from narrative",
                missing=missing_entities
            )
            
            # Enhance context with missing entities
            try:
                messages = [
                    {
                        "role": "system",
                        "content": ENHANCEMENT_SYSTEM_PROMPT
                    },
                    {
                        "role": "user",
                        "content": ENHANCEMENT_USER_PROMPT.format(
                            missing_entities=', '.join(missing_entities),
                            context=context
                        )
                    }
                ]
                
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": 0.5,
                    "max_tokens": self.max_tokens
                }
                
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        self.api_url,
                        headers=self.headers,
                        json=payload,
                        timeout=aiohttp.ClientTimeout(total=30)
                    ) as response:
                        if response.status == 200:
                            result = await response.json()
                            return result["choices"][0]["message"]["content"]
                
            except Exception as e:
                self.logger.error(
                    "Failed to enhance with entities",
                    error=str(e)
                )
        
        return context
