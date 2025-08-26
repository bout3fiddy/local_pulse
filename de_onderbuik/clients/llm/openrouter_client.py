"""
OpenRouter API client for multimodal LLM services.

This module provides a dedicated client for interacting with OpenRouter's
multimodal language models for poster analysis and event extraction.
"""

import asyncio
import base64
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import random
from datetime import datetime
from io import BytesIO
from typing import Dict, Any, Optional, List, Tuple

import aiohttp
from PIL import Image
from pydantic import ValidationError

from ..schemas import (
    PosterAnalysisResult, 
    PosterAnalysisInput, 
    ImageProcessingConfig, 
    RetryConfig,
    APIErrorResponse
)
from de_onderbuik.utils.cost_tracker import cost_tracker

logger = get_logger(__name__)


class OpenRouterClient:
    """
    Client for OpenRouter multimodal API.
    
    Handles poster analysis using various multimodal language models
    available through the OpenRouter platform.
    """
    
    def __init__(self, api_key: str, model: str = "google/gemini-2.5-flash-lite", 
                 base_url: str = "https://openrouter.ai/api/v1",
                 session: Optional[aiohttp.ClientSession] = None,
                 image_config: Optional[ImageProcessingConfig] = None,
                 retry_config: Optional[RetryConfig] = None):
        """
        Initialize the OpenRouter client.
        
        Args:
            api_key: OpenRouter API key
            model: Model identifier to use for analysis
            base_url: Base URL for OpenRouter API
            session: Optional shared aiohttp session
            image_config: Image processing configuration
            retry_config: Retry mechanism configuration
        """
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self._session = session
        self._owns_session = session is None
        
        # Use provided configs or defaults
        self.image_config = image_config or ImageProcessingConfig()
        self.retry_config = retry_config or RetryConfig()
        
        # Default analysis prompt
        self.default_prompt = """Analyze this event poster and extract:
- Event name
- Date and time (be specific)
- Venue name and location
- Artist/performer names
- Price information
- Event description

Return as structured JSON with the following format:
{
    "event_name": "string",
    "date_time": "string", 
    "venue_name": "string",
    "location": "string",
    "artists": ["string"],
    "price": "string",
    "description": "string",
    "confidence": 0.0-1.0
}"""
    
    async def __aenter__(self):
        """Async context manager entry."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._owns_session and self._session:
            await self._session.close()
            self._session = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create an aiohttp session."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self._session
    
    async def analyze_poster(self, image: Image.Image, segment_phash: str, 
                           custom_prompt: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Analyze a poster image using multimodal LLM with retry logic.
        
        Args:
            image: PIL Image of the poster segment
            segment_phash: Perceptual hash of the segment
            custom_prompt: Optional custom analysis prompt
            
        Returns:
            Analysis result dictionary or None if failed
        """
        if not self.api_key:
            logger.warning("No OpenRouter API key configured")
            return None
        
        # Validate and prepare input
        try:
            image_b64 = self._image_to_base64(image)
            prompt = custom_prompt or self.default_prompt
            
            # Validate input using Pydantic
            input_data = PosterAnalysisInput(
                image_b64=image_b64,
                segment_phash=segment_phash,
                custom_prompt=custom_prompt,
                model_name=self.model,
                max_tokens=1000,
                temperature=0.1
            )
            
        except ValidationError as e:
            logger.error(f"Input validation failed: [validation_error]")
            return None
        except Exception as e:
            logger.error(f"Error preparing input: [preparation_error]")
            return None
        
        # Retry logic with exponential backoff
        for attempt in range(self.retry_config.max_retries):
            try:
                logger.info(f"🤖 Calling OpenRouter {self.model} (attempt {attempt + 1}/{self.retry_config.max_retries})")
                
                # Prepare API request
                headers = {
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json',
                    'HTTP-Referer': 'https://localpulse.ai',
                    'X-Title': 'Local Pulse Image Processing'
                }
                
                payload = {
                    'model': input_data.model_name,
                    'messages': [
                        {
                            'role': 'user',
                            'content': [
                                {'type': 'text', 'text': prompt},
                                {
                                    'type': 'image_url',
                                    'image_url': {
                                        'url': f'data:image/jpeg;base64,{input_data.image_b64}'
                                    }
                                }
                            ]
                        }
                    ],
                    'max_tokens': input_data.max_tokens,
                    'temperature': input_data.temperature
                }
                
                # Make API request using managed session
                session = await self._get_session()
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    
                    if response.status == 200:
                        result = await response.json()
                        content = result['choices'][0]['message']['content']
                        
                        # Track cost for this request
                        usage = result.get('usage', {})
                        input_tokens = usage.get('prompt_tokens', 0)
                        output_tokens = usage.get('completion_tokens', 0)
                        
                        cost_tracker.track_openrouter_usage(
                            model=self.model,
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                            metadata={
                                'operation': 'poster_analysis',
                                'segment_phash': segment_phash
                            }
                        )
                        
                        # Parse and validate the response
                        return self._parse_analysis_response(content, segment_phash)
                    
                    elif response.status == 429:  # Rate limit
                        retry_after = int(response.headers.get('Retry-After', 60))
                        logger.warning(f"Rate limited, waiting {retry_after} seconds")
                        await asyncio.sleep(retry_after)
                        continue
                    
                    elif response.status >= 500:  # Server error - retry
                        error_text = await response.text()
                        logger.warning(f"Server error {response.status}: {error_text}")
                        if attempt < self.retry_config.max_retries - 1:
                            await self._wait_with_backoff(attempt)
                            continue
                    
                    else:  # Client error - don't retry
                        logger.error(f"Client error {response.status}: [response_error]")
                        return None
            
            except asyncio.TimeoutError:
                logger.warning(f"Request timeout on attempt {attempt + 1}")
                if attempt < self.retry_config.max_retries - 1:
                    await self._wait_with_backoff(attempt)
                    continue
            
            except Exception as e:
                logger.warning(f"Request failed on attempt {attempt + 1}: [request_error]")
                if attempt < self.retry_config.max_retries - 1:
                    await self._wait_with_backoff(attempt)
                    continue
        
        logger.error("All retry attempts failed")
        return None
    
    async def _wait_with_backoff(self, attempt: int) -> None:
        """
        Wait with exponential backoff and optional jitter.
        
        Args:
            attempt: Current attempt number (0-based)
        """
        delay = min(
            self.retry_config.base_delay * (self.retry_config.exponential_base ** attempt),
            self.retry_config.max_delay
        )
        
        if self.retry_config.jitter:
            # Add random jitter (±25% of delay)
            jitter = delay * 0.25 * (2 * random.random() - 1)
            delay = max(0.1, delay + jitter)
        
        logger.info(f"Waiting {delay:.1f} seconds before retry")
        await asyncio.sleep(delay)
    
    def _image_to_base64(self, image: Image.Image) -> str:
        """
        Convert PIL Image to base64 string with configurable optimization.
        
        Args:
            image: PIL Image object
            
        Returns:
            Base64 encoded image string
        """
        buffer = BytesIO()
        
        # Convert to RGB if necessary
        if image.mode in ('RGBA', 'LA', 'P'):
            image = image.convert('RGB')
        
        # Resize if image exceeds maximum dimensions
        width, height = image.size
        if width > self.image_config.max_width or height > self.image_config.max_height:
            # Calculate new dimensions maintaining aspect ratio
            ratio = min(
                self.image_config.max_width / width,
                self.image_config.max_height / height
            )
            new_width = int(width * ratio)
            new_height = int(height * ratio)
            
            logger.info(f"Resizing image from {width}x{height} to {new_width}x{new_height}")
            image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        # Save with configured format and quality
        save_kwargs = {
            'format': self.image_config.format,
            'optimize': self.image_config.optimize
        }
        
        if self.image_config.format == 'JPEG':
            save_kwargs['quality'] = self.image_config.quality
        
        image.save(buffer, **save_kwargs)
        
        # Encode to base64
        image_b64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
        
        return image_b64
    
    def _parse_analysis_response(self, content: str, segment_phash: str) -> Dict[str, Any]:
        """
        Parse and validate the analysis response from the LLM using Pydantic.
        
        Args:
            content: Raw response content from the LLM
            segment_phash: Perceptual hash of the analyzed segment
            
        Returns:
            Parsed and validated analysis result
        """
        try:
            # Clean the content by removing markdown code block wrappers
            cleaned_content = content.strip()
            if cleaned_content.startswith('```json'):
                # Remove opening ```json and closing ```
                cleaned_content = cleaned_content[7:]  # Remove ```json
                if cleaned_content.endswith('```'):
                    cleaned_content = cleaned_content[:-3]  # Remove closing ```
                cleaned_content = cleaned_content.strip()
            elif cleaned_content.startswith('```'):
                # Remove any generic code block wrappers
                cleaned_content = cleaned_content[3:]
                if cleaned_content.endswith('```'):
                    cleaned_content = cleaned_content[:-3]
                cleaned_content = cleaned_content.strip()
            
            # Try to parse as JSON
            raw_data = json.loads(cleaned_content)
            
            # Add metadata before validation
            raw_data.update({
                'segment_phash': segment_phash,
                'model': self.model,
                'timestamp': datetime.now().isoformat(),
                'source': 'openrouter'
            })
            
            # Validate using Pydantic model
            try:
                validated_result = PosterAnalysisResult(**raw_data)
                return validated_result.model_dump()
                
            except ValidationError as e:
                logger.warning(f"LLM response failed validation: {e}")
                logger.debug(f"Raw LLM response that failed: {raw_data}")
                
                # Try to extract what we can and fill in defaults
                fallback_data = {
                    'event_name': raw_data.get('event_name', 'Unknown Event'),
                    'date_time': raw_data.get('date_time', 'Date TBD'),
                    'venue_name': raw_data.get('venue_name', 'Unknown Venue'),
                    'location': raw_data.get('location', 'Location TBD'),
                    'artists': raw_data.get('artists', []) if isinstance(raw_data.get('artists'), list) else [],
                    'price': raw_data.get('price', 'Price TBD'),
                    'description': raw_data.get('description', 'No description available'),
                    'confidence': 0.3,  # Lower confidence for partially valid data
                    'segment_phash': segment_phash,
                    'model': self.model,
                    'timestamp': datetime.now().isoformat(),
                    'source': 'openrouter',
                    'validation_errors': str(e)
                }
                
                # Validate the fallback data
                try:
                    fallback_result = PosterAnalysisResult(**fallback_data)
                    return fallback_result.model_dump()
                except ValidationError:
                    # If even fallback fails, return minimal valid structure
                    pass
            
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse LLM response as JSON: {e}")
            logger.debug(f"Raw content that failed JSON parsing: {content[:500]}...")
        
        # Return minimal valid structure for completely invalid responses
        return {
            'event_name': 'Parse Error',
            'date_time': 'Unknown',
            'venue_name': 'Unknown',
            'location': 'Unknown',
            'artists': [],
            'price': 'Unknown',
            'description': 'Failed to parse response',
            'confidence': 0.1,
            'segment_phash': segment_phash,
            'model': self.model,
            'timestamp': datetime.now().isoformat(),
            'source': 'openrouter',
            'raw_response': content[:500],  # Truncate for storage
            'parse_error': True
        }
    
    async def batch_analyze(self, image_segments: List[Tuple[Image.Image, str]], 
                           custom_prompt: Optional[str] = None, 
                           max_concurrent: int = 3) -> List[Optional[Dict[str, Any]]]:
        """
        Analyze multiple poster segments concurrently.
        
        Args:
            image_segments: List of (image, phash) tuples
            custom_prompt: Optional custom analysis prompt
            max_concurrent: Maximum number of concurrent requests
            
        Returns:
            List of analysis results (same order as input)
        """
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def analyze_with_semaphore(image_phash_pair):
            async with semaphore:
                image, phash = image_phash_pair
                return await self.analyze_poster(image, phash, custom_prompt)
        
        # Execute all analyses concurrently with rate limiting
        tasks = [analyze_with_semaphore(pair) for pair in image_segments]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Error analyzing segment {i}: {result}")
                processed_results.append(None)
            else:
                processed_results.append(result)
        
        return processed_results
    
    def set_model(self, model: str) -> None:
        """
        Set the multimodal model to use.
        
        Args:
            model: Model identifier (e.g., 'google/gemini-2.5-flash-lite')
        """
        self.model = model
        logger.info(f"✅ Set multimodal model to: {model}")
    
    def set_prompt(self, prompt: str) -> None:
        """
        Set the default analysis prompt.
        
        Args:
            prompt: Analysis prompt template
        """
        self.default_prompt = prompt
        logger.info("✅ Updated default analysis prompt")
    
    def get_model_info(self) -> Dict[str, str]:
        """
        Get information about the current model configuration.
        
        Returns:
            Dictionary with model information
        """
        return {
            'model': self.model,
            'base_url': self.base_url,
            'has_api_key': bool(self.api_key),
            'prompt_length': len(self.default_prompt)
        }
    
    async def generate_async(self, prompt: str, max_tokens: int = 1000, 
                           temperature: float = 0.1) -> Dict[str, Any]:
        """
        Generate text using OpenRouter LLM for synthesis tasks.
        
        Args:
            prompt: Text prompt to generate from
            max_tokens: Maximum tokens to generate
            temperature: Generation temperature (0.0 to 1.0)
            
        Returns:
            Dictionary containing generated content and metadata
        """
        if not self.api_key:
            raise ValueError("OpenRouter API key not configured")
        
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            'HTTP-Referer': 'https://localpulse.ai',
            'X-Title': 'Local Pulse LLM Synthesis'
        }
        
        payload = {
            'model': self.model,
            'messages': [
                {
                    'role': 'user',
                    'content': prompt
                }
            ],
            'max_tokens': max_tokens,
            'temperature': temperature
        }
        
        session = await self._get_session()
        async with session.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=aiohttp.ClientTimeout(total=30)
        ) as response:
            
            if response.status == 200:
                result = await response.json()
                content = result['choices'][0]['message']['content']
                
                # Track cost for this request
                usage = result.get('usage', {})
                input_tokens = usage.get('prompt_tokens', 0)
                output_tokens = usage.get('completion_tokens', 0)
                
                cost_tracker.track_openrouter_usage(
                    model=self.model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    metadata={
                        'operation': 'text_generation'
                    }
                )
                
                return {
                    'content': content,
                    'usage': result.get('usage', {}),
                    'model': self.model,
                    'timestamp': datetime.now().isoformat()
                }
            
            else:
                error_text = await response.text()
                raise Exception(f"OpenRouter API error {response.status}: {error_text}")
    
    async def close(self):
        """Close the aiohttp session if we own it."""
        if self._owns_session and self._session:
            await self._session.close()
            self._session = None
