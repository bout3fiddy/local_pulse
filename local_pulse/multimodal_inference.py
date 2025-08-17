"""
Multimodal Inference Module - OpenRouter Integration

Handles multimodal analysis of poster images using OpenRouter's unified API
for accessing multiple LLM providers with vision capabilities.

Features:
- OpenRouter integration for multiple LLM providers
- Structured prompt system with configurable templates
- JSON schema validation for extracted data
- Confidence scoring based on data completeness
- Detailed error handling and logging

@author: Local Pulse Team
@version: 3.0.0
"""

import base64
import json
import os
import time
from pathlib import Path
from typing import Dict, Any, Optional
import aiohttp
import cv2
import numpy as np

from .logger import get_logger, log_api_call, log_step, timing_context
from .config import get_config, get_master_prompt


class MultimodalInferenceError(Exception):
    """Exception for multimodal inference errors."""
    pass


def load_master_prompt(current_year: Optional[int] = None) -> str:
    """
    Get the formatted master prompt template from config.
    
    @param current_year: Current year for date validation (defaults to current year)
    @return: Formatted prompt string
    """
    return get_master_prompt(current_year)


def image_to_base64(image: np.ndarray) -> str:
    """
    Convert numpy array image to base64 string for API calls.
    
    @param image: Input image as numpy array
    @return: Base64 encoded image string
    @raise MultimodalInferenceError: If encoding fails
    """
    try:
        # Ensure image is in the right format for encoding
        if len(image.shape) == 2:
            # Convert grayscale to BGR for consistent encoding
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        
        # Encode with high quality PNG for best API results
        _, buffer = cv2.imencode('.png', image, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        base64_str = base64.b64encode(buffer).decode('utf-8')
        
        logger = get_logger()
        logger.debug(f"🔄 Image encoded to base64: {len(base64_str)} characters")
        return base64_str
        
    except Exception as e:
        raise MultimodalInferenceError(f"Failed to encode image to base64: {e}")


async def analyze_poster_openrouter(image_base64: str, config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Analyze poster using OpenRouter multimodal API.
    
    @param image_base64: Base64 encoded image
    @param config: Configuration dictionary
    @return: Extracted event data or None
    @raise MultimodalInferenceError: If API call fails
    """
    logger = get_logger()
    
    with timing_context("Multimodal Analysis API Call"):
        logger.info("🧠 Starting poster analysis with OpenRouter")
        
        api_key = config.get('openrouter_api_key')
        if not api_key:
            raise MultimodalInferenceError(
                "OpenRouter API key is required. Set OPENROUTER_API_KEY environment variable "
                "or pass openrouter_api_key parameter."
            )
        
        # Create analysis prompt
        prompt = load_master_prompt(config.get('current_year', 2025))
        
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": config.get('openrouter_site_url', 'https://local-pulse.ai'),
            "X-Title": config.get('openrouter_site_name', 'Local Pulse')
        }
        
        payload = {
            "model": config.get('openrouter_model', 'google/gemini-2.5-flash-lite'),
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": prompt
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_base64}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": config.get('max_tokens', 3000),
            "temperature": config.get('temperature', 0.1)
        }
        
        request_size = len(json.dumps(payload))
        logger.debug(f"📤 OpenRouter request payload size: {request_size} bytes")
        
        try:
            async with aiohttp.ClientSession() as session:
                url = config.get('openrouter_base_url', 'https://openrouter.ai/api/v1/chat/completions')
                
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        log_api_call("OpenRouter", "chat/completions", request_size, 0, 0, "error")
                        raise MultimodalInferenceError(f"OpenRouter API error ({response.status}): {error_text}")
                    
                    result = await response.json()
                    response_size = len(json.dumps(result))
                    
                    log_api_call("OpenRouter", "chat/completions", request_size, response_size, 0)
                    
                    # Extract content from OpenRouter response
                    choices = result.get('choices', [])
                    if not choices:
                        logger.warning("❌ No choices in OpenRouter response")
                        return None
                    
                    content = choices[0].get('message', {}).get('content', '')
                    if not content:
                        logger.warning("❌ No content in OpenRouter response")
                        return None
                    
                    logger.info(f"✅ OpenRouter analysis completed: {len(content)} characters")
                    return content
                    
        except aiohttp.ClientError as e:
            raise MultimodalInferenceError(f"OpenRouter API connection error: {e}")
        except Exception as e:
            if not isinstance(e, MultimodalInferenceError):
                raise MultimodalInferenceError(f"OpenRouter API error: {e}")
            raise


def parse_and_validate_response(content: str) -> Optional[Dict[str, Any]]:
    """
    Parse and validate OpenRouter response content.
    
    @param content: Raw response content from OpenRouter
    @return: Parsed event data or None
    """
    logger = get_logger()
    
    with timing_context("Response Parsing and Validation"):
        logger.debug("🔍 Parsing OpenRouter response content")
        
        try:
            # Find JSON content in response
            json_start = content.find('{')
            json_end = content.rfind('}') + 1
            
            if json_start == -1 or json_end == 0:
                logger.warning("❌ No JSON found in OpenRouter response")
                logger.debug(f"Response content: {content[:200]}...")
                return None
            
            json_str = content[json_start:json_end]
            event_data = json.loads(json_str)
            
            # Validate the structure
            if not validate_event_data_structure(event_data):
                logger.warning("❌ Event data does not match expected structure")
                return None
            
            # Enhance and normalize the data
            enhanced_data = enhance_event_data(event_data)
            
            logger.info(f"✅ Successfully parsed event data")
            logger.debug(f"📄 Event name: {enhanced_data.get('eventName', 'N/A')}")
            
            return enhanced_data
            
        except json.JSONDecodeError as e:
            logger.error(f"❌ Failed to parse JSON from OpenRouter response: {e}")
            logger.debug(f"JSON content: {json_str[:300] if 'json_str' in locals() else 'N/A'}...")
            return None
        except Exception as e:
            logger.error(f"❌ Error parsing OpenRouter response: {e}")
            return None


def validate_event_data_structure(data: Dict[str, Any]) -> bool:
    """
    Validate that the extracted data has the expected structure.
    
    @param data: Extracted event data
    @return: True if structure is valid, False otherwise
    """
    logger = get_logger()
    
    try:
        # Check required top-level fields
        required_fields = ['eventName', 'artists', 'venue', 'date', 'time', 'fullExtractedText']
        
        for field in required_fields:
            if field not in data:
                logger.debug(f"Missing required field: {field}")
                return False
        
        # Check venue structure
        venue = data.get('venue', {})
        if not isinstance(venue, dict) or 'name' not in venue:
            logger.debug("Invalid venue structure")
            return False
        
        # Check date structure
        date_info = data.get('date', {})
        if not isinstance(date_info, dict) or 'rawText' not in date_info:
            logger.debug("Invalid date structure")
            return False
        
        # Check time structure
        time_info = data.get('time', {})
        if not isinstance(time_info, dict) or 'rawText' not in time_info:
            logger.debug("Invalid time structure")
            return False
        
        # Check arrays
        if not isinstance(data.get('artists', []), list):
            logger.debug("Artists field must be an array")
            return False
        
        # Sponsors is optional, but if present should be an array
        if 'sponsors' in data and not isinstance(data.get('sponsors', []), list):
            logger.debug("Sponsors field must be an array")
            return False
        
        return True
        
    except Exception as e:
        logger.error(f"Error validating event data structure: {e}")
        return False


def enhance_event_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Enhance and normalize the extracted event data.
    
    @param data: Raw extracted data
    @return: Enhanced and normalized data
    """
    try:
        enhanced = data.copy()
        
        # Clean and normalize text fields
        enhanced['eventName'] = normalize_text(enhanced.get('eventName'))
        enhanced['venue']['name'] = normalize_text(enhanced['venue'].get('name'))
        enhanced['venue']['address'] = normalize_text(enhanced['venue'].get('address'))
        enhanced['qrCodeURL'] = normalize_url(enhanced.get('qrCodeURL'))
        enhanced['fullExtractedText'] = normalize_text(enhanced.get('fullExtractedText'))
        
        # Clean arrays
        enhanced['artists'] = [normalize_text(artist) for artist in enhanced.get('artists', []) if normalize_text(artist)]
        enhanced['sponsors'] = [normalize_text(sponsor) for sponsor in enhanced.get('sponsors', []) if normalize_text(sponsor)]
        
        # Validate date format
        if enhanced['date'].get('iso_8601'):
            enhanced['date']['iso_8601'] = validate_date_format(enhanced['date']['iso_8601'])
        
        # Validate time format
        if enhanced['time'].get('iso_24h'):
            enhanced['time']['iso_24h'] = validate_time_format(enhanced['time']['iso_24h'])
        
        # Add confidence score based on data completeness
        enhanced['extractionConfidence'] = calculate_confidence_score(enhanced)
        
        return enhanced
        
    except Exception as e:
        logger = get_logger()
        logger.error(f"Error enhancing event data: {e}")
        return data


def normalize_text(text: Any) -> Optional[str]:
    """Normalize text fields."""
    if not text or not isinstance(text, str):
        return None
    text = text.strip()
    return text if text else None


def normalize_url(url: Any) -> Optional[str]:
    """Normalize URL format."""
    if not url or not isinstance(url, str):
        return None
    
    url = url.strip()
    if url.startswith(('http://', 'https://', 'www.')):
        return url
    return None


def validate_date_format(date_str: str) -> Optional[str]:
    """Validate and normalize date format."""
    import re
    if re.match(r'\d{4}-\d{2}-\d{2}', date_str.strip()):
        return date_str.strip()
    return None


def validate_time_format(time_str: str) -> Optional[str]:
    """Validate and normalize time format."""
    import re
    if re.match(r'\d{2}:\d{2}', time_str.strip()):
        return time_str.strip()
    return None


def calculate_confidence_score(data: Dict[str, Any]) -> float:
    """
    Calculate confidence score based on data completeness and quality.
    
    @param data: Event data
    @return: Confidence score between 0 and 1
    """
    try:
        score = 0.0
        max_score = 1.0
        
        # Event name (25%)
        if data.get('eventName'):
            score += 0.25
        
        # Artists (20%)
        if data.get('artists') and len(data['artists']) > 0:
            score += 0.20
        
        # Venue name (15%)
        if data.get('venue', {}).get('name'):
            score += 0.15
        
        # Date (20%)
        if data.get('date', {}).get('iso_8601'):
            score += 0.20
        elif data.get('date', {}).get('rawText'):
            score += 0.10
        
        # Time (10%)
        if data.get('time', {}).get('iso_24h'):
            score += 0.10
        elif data.get('time', {}).get('rawText'):
            score += 0.05
        
        # Full text extraction (10%)
        if data.get('fullExtractedText') and len(data['fullExtractedText']) > 20:
            score += 0.10
        
        return min(score, max_score)
        
    except Exception as e:
        logger = get_logger()
        logger.error(f"Error calculating confidence score: {e}")
        return 0.5


async def analyze_poster_complete(image: np.ndarray, config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Complete multimodal analysis pipeline for a single poster.
    
    @param image: Poster image as numpy array
    @param config: Configuration dictionary
    @return: Extracted and validated event data or None
    """
    logger = get_logger()
    start_time = time.perf_counter()
    
    try:
        # Convert image to base64
        image_base64 = image_to_base64(image)
        
        # Analyze with OpenRouter
        content = await analyze_poster_openrouter(image_base64, config)
        
        if not content:
            logger.warning("❌ No content returned from multimodal analysis")
            return None
        
        # Parse and validate response
        event_data = parse_and_validate_response(content)
        
        elapsed = time.perf_counter() - start_time
        
        if event_data:
            confidence = event_data.get('extractionConfidence', 0.0)
            logger.info(f"✅ Multimodal analysis completed: confidence {confidence:.3f} in {elapsed:.3f}s")
            return event_data
        else:
            logger.warning(f"❌ Failed to extract valid event data in {elapsed:.3f}s")
            return None
            
    except Exception as e:
        elapsed = time.perf_counter() - start_time
        logger.error(f"❌ Multimodal analysis failed after {elapsed:.3f}s: {e}")
        return None
