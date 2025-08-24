"""
Poster analysis tools for the Local Pulse agent.

This module provides computer vision and multimodal AI capabilities for
detecting posters in images and extracting structured event information.
"""

import base64
import json
import time
import asyncio
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

import cv2
import numpy as np
import aiohttp
import replicate
from langchain_core.tools import tool
from langchain_core.pydantic_v1 import BaseModel, Field

from ...utils.logger import get_logger
from ...config import get_config
from ..utils import extract_json_from_string

logger = get_logger()


class PosterAnalysisInput(BaseModel):
    """Input schema for poster analysis tool."""
    image_path: str = Field(description="Path to the poster image file")
    config: Optional[Dict[str, Any]] = Field(
        default=None, 
        description="Optional configuration for analysis (model, temperature, etc.)"
    )


def get_master_prompt(current_year: Optional[int] = None) -> str:
    """Get the formatted master prompt template for poster analysis."""
    if current_year is None:
        current_year = datetime.now().year
    
    return f"""
Current year: {current_year}.

Analyze this event poster image and extract structured event information.
Extract all visible text, dates, locations, prices, and event details.
An image may contain multiple posters; process each event separately.

Return ONLY valid JSON with this exact schema:

{{
  "eventName": "string or null",
  "artists": ["string"],
  "venue": {{
    "name": "string or null", 
    "address": "string or null",
    "locationDetails": "string or null"
  }},
  "date": {{
    "rawText": "string or null",
    "startDate_iso_8601": "YYYY-MM-DD or null",
    "endDate_iso_8601": "YYYY-MM-DD or null"
  }},
  "time": {{
    "rawText": "string or null", 
    "startTime_24h": "HH:MM or null",
    "endTime_24h": "HH:MM or null"
  }},
  "price": {{
    "rawText": "string or null",
    "priceDescription": "string or null",
    "priceRange": ["float or null", "float or null"],
    "currency": "string (ISO 4217) or null",
    "isFree": "boolean"
  }},
  "contactInfo": {{
    "website": "string or null",
    "email": "string or null",
    "phone": "string or null",
    "socialMedia": [
      {{
        "platform": "string or null",
        "handle": "string or null"
      }}
    ]
  }},
  "sponsors": ["string"],
  "qrCodeURL": "string or null",
  "fullExtractedText": "string",
  "detectedLanguage": "string (ISO 639-1) or null",
  "extractionConfidence": "float (0.0 to 1.0)"
}}

Important Rules:
1. Do not deviate from the schema. Use null for any missing information.
2. Focus on accuracy. Extract exactly what you see.
3. Infer the Year: Use {current_year} to resolve dates where year is not specified.
4. Handle Ranges properly for dates, times, and prices.
5. Clean the Data: Remove decorative characters from extracted data.
6. Differentiate Locations: Use venue.address for street addresses, venue.locationDetails for descriptive text.
7. Describe Complex Prices accurately.
8. Extract Currency and convert to ISO 4217 codes.
9. Handle Social Media/URL extraction properly.
"""


class PosterDetector:
    """Handles poster detection using Grounding DINO via Replicate."""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize the poster detector."""
        self.config = config
        api_key = config.get('replicate_api_key')
        if api_key:
            self.client = replicate.Client(api_token=api_key)
        else:
            self.client = None
            logger.warning("No Replicate API key configured for poster detection")
    
    async def detect_posters(self, image_base64: str) -> List[Dict[str, Any]]:
        """Detect posters in image using Grounding DINO."""
        if not self.client:
            logger.warning("Skipping poster detection - no API key")
            return []
        
        logger.info("🤖 Starting poster detection with Grounding DINO")
        
        input_data = {
            "image": f"data:image/png;base64,{image_base64}",
            "query": self.config.get('prompt', 'page'),
            "box_threshold": self.config.get('box_threshold', 0.4),
            "text_threshold": self.config.get('text_threshold', 0.2),
            "show_visualisation": False
        }
        
        try:
            model_version = self.config.get(
                'replicate_model', 
                'adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa'
            )
            
            # Run model synchronously in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            output = await loop.run_in_executor(
                None,
                self.client.run,
                model_version,
                input_data
            )
            
            # Extract detections
            if isinstance(output, dict):
                detections = output.get('detections', [])
            elif isinstance(output, list):
                detections = output
            else:
                detections = []
            
            logger.info(f"✅ Poster detection found {len(detections)} detections")
            return detections
            
        except Exception as e:
            logger.error(f"❌ Poster detection error: {e}")
            return []
    
    def extract_crops(self, image: np.ndarray, detections: List[Dict[str, Any]]) -> List[np.ndarray]:
        """Extract cropped poster images from detection results."""
        logger.info(f"✂️ Extracting poster crops from {len(detections)} detections")
        
        poster_images = []
        min_size = self.config.get('min_poster_size', 50)
        box_threshold = self.config.get('box_threshold', 0.4)
        
        h, w = image.shape[:2]
        
        for i, detection in enumerate(detections):
            bbox = detection.get('bbox', [])
            confidence = detection.get('confidence', 0.0)
            
            if len(bbox) != 4 or confidence < box_threshold:
                continue
            
            # DINO returns pixel coordinates
            x1, y1, x2, y2 = [int(coord) for coord in bbox]
            
            # Ensure within bounds
            x1 = max(0, min(x1, w))
            y1 = max(0, min(y1, h))
            x2 = max(0, min(x2, w))
            y2 = max(0, min(y2, h))
            
            # Check size
            if (x2 - x1) < min_size or (y2 - y1) < min_size:
                continue
            
            # Extract crop
            crop = image[y1:y2, x1:x2]
            poster_images.append(crop)
            logger.info(f"✅ Extracted poster {len(poster_images)}: {x2-x1}x{y2-y1} at ({x1},{y1})")
        
        # Fallback to full image if no posters detected
        if not poster_images and self.config.get('graceful_fallback', True):
            logger.warning("⚠️ No posters detected, using full image")
            poster_images = [image]
        
        return poster_images


class MultimodalAnalyzer:
    """Handles multimodal analysis of poster images using LLMs."""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize the multimodal analyzer."""
        self.config = config
        self.openrouter_api_key = config.get('openrouter_api_key')
        if not self.openrouter_api_key:
            raise ValueError("OpenRouter API key is required for multimodal analysis")
    
    async def analyze(self, image: np.ndarray) -> Optional[Dict[str, Any]]:
        """Analyze poster image and extract structured event data."""
        logger.info("🧠 Starting multimodal analysis")
        
        # Convert image to base64
        image_base64 = self._image_to_base64(image)
        
        # Create analysis prompt
        prompt = get_master_prompt(self.config.get('current_year', 2025))
        
        # Call OpenRouter API
        result = await self._call_openrouter(prompt, image_base64)
        
        if result:
            # Parse and validate response
            event_data = self._parse_and_validate_response(result)
            if event_data:
                # Add confidence score
                event_data['extractionConfidence'] = self._calculate_confidence(event_data)
                logger.info(f"✅ Analysis complete: {event_data.get('eventName', 'Unknown')}")
                return event_data
        
        logger.warning("❌ Failed to extract valid event data")
        return None
    
    def _image_to_base64(self, image: np.ndarray) -> str:
        """Convert numpy array image to base64 string."""
        if len(image.shape) == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        
        _, buffer = cv2.imencode('.png', image, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        base64_str = base64.b64encode(buffer).decode('utf-8')
        return base64_str
    
    async def _call_openrouter(self, prompt: str, image_base64: str) -> Optional[str]:
        """Call OpenRouter API for analysis."""
        headers = {
            "Authorization": f"Bearer {self.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.config.get('openrouter_site_url', 'https://local-pulse.ai'),
            "X-Title": self.config.get('openrouter_site_name', 'Local Pulse')
        }
        
        payload = {
            "model": self.config.get('openrouter_model', 'google/gemini-2.5-flash-lite'),
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_base64}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": self.config.get('max_tokens', 3000),
            "temperature": self.config.get('temperature', 0.1)
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                url = 'https://openrouter.ai/api/v1/chat/completions'
                
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"OpenRouter API error ({response.status}): {error_text}")
                        return None
                    
                    result = await response.json()
                    choices = result.get('choices', [])
                    if choices:
                        content = choices[0].get('message', {}).get('content', '')
                        return content
                    
                    return None
                    
        except Exception as e:
            logger.error(f"OpenRouter API error: {e}")
            return None
    
    def _parse_and_validate_response(self, content: str) -> Optional[Dict[str, Any]]:
        """Parse and validate OpenRouter response using robust JSON extraction."""
        try:
            # Use robust JSON extraction utility
            event_data = extract_json_from_string(content)
            
            if not event_data:
                logger.error("No valid JSON found in response")
                return None
            
            # Validate structure
            if self._validate_structure(event_data):
                return self._enhance_data(event_data)
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to parse response: {e}")
            return None
    
    def _validate_structure(self, data: Dict[str, Any]) -> bool:
        """Validate event data structure."""
        required_fields = ['eventName', 'artists', 'venue', 'date', 'time', 'fullExtractedText']
        
        for field in required_fields:
            if field not in data:
                logger.error(f"Missing required field: {field}")
                return False
        
        # Check venue structure
        venue = data.get('venue', {})
        if not isinstance(venue, dict) or 'name' not in venue:
            return False
        
        # Check date structure
        date_info = data.get('date', {})
        if not isinstance(date_info, dict) or 'rawText' not in date_info:
            return False
        
        # Check time structure
        time_info = data.get('time', {})
        if time_info is not None and not isinstance(time_info, dict):
            return False
        
        return True
    
    def _enhance_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Enhance and normalize extracted data."""
        enhanced = data.copy()
        
        # Clean text fields
        enhanced['eventName'] = self._normalize_text(enhanced.get('eventName'))
        if enhanced.get('venue') and isinstance(enhanced['venue'], dict):
            enhanced['venue']['name'] = self._normalize_text(enhanced['venue'].get('name'))
            enhanced['venue']['address'] = self._normalize_text(enhanced['venue'].get('address'))
        
        # Clean arrays
        enhanced['artists'] = [
            self._normalize_text(artist) 
            for artist in enhanced.get('artists', []) 
            if self._normalize_text(artist)
        ]
        
        return enhanced
    
    def _normalize_text(self, text: Any) -> Optional[str]:
        """Normalize text fields."""
        if not text or not isinstance(text, str):
            return None
        text = text.strip()
        return text if text else None
    
    def _calculate_confidence(self, data: Dict[str, Any]) -> float:
        """Calculate confidence score based on data completeness."""
        score = 0.0
        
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
        date_info = data.get('date')
        if date_info and isinstance(date_info, dict):
            if date_info.get('startDate_iso_8601'):
                score += 0.20
            elif date_info.get('rawText'):
                score += 0.10
        
        # Time (10%)
        time_info = data.get('time')
        if time_info and isinstance(time_info, dict):
            if time_info.get('startTime_24h'):
                score += 0.10
            elif time_info.get('rawText'):
                score += 0.05
        
        # Full text (10%)
        if data.get('fullExtractedText') and len(data['fullExtractedText']) > 20:
            score += 0.10
        
        return min(score, 1.0)


@tool("analyze_poster", args_schema=PosterAnalysisInput)
async def analyze_poster_tool(image_path: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """LangChain tool wrapper for poster analysis."""
    return await _analyze_poster_impl(image_path, config)


async def _analyze_poster_impl(image_path: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Analyze an event poster image to extract structured event information.
    
    This tool combines computer vision and multimodal AI to:
    1. Detect poster regions in complex images using Grounding DINO
    2. Extract structured event data using multimodal LLMs
    3. Return comprehensive event information with confidence scores
    
    The tool handles multiple posters in a single image and falls back
    to full image analysis if no specific posters are detected.
    
    Args:
        image_path: Path to the poster image file
        config: Optional configuration dictionary with:
            - openrouter_api_key: API key for OpenRouter (required)
            - replicate_api_key: API key for Replicate (optional, for detection)
            - model: LLM model to use (default: gemini-2.5-flash-lite)
            - temperature: LLM temperature (default: 0.1)
            - box_threshold: Detection confidence threshold (default: 0.4)
            - min_poster_size: Minimum poster size in pixels (default: 50)
        
    Returns:
        Dictionary containing:
            - success: Whether analysis succeeded
            - events: List of extracted event data
            - poster_count: Number of posters detected
            - confidence: Overall extraction confidence
    """
    try:
        logger.info(f"TOOL: Analyzing poster from {image_path}")
        
        # Load image
        if not Path(image_path).exists():
            return {
                "success": False,
                "error": f"Image file not found: {image_path}",
                "events": []
            }
        
        image = cv2.imread(str(image_path))
        if image is None:
            return {
                "success": False,
                "error": f"Failed to load image: {image_path}",
                "events": []
            }
        
        # Get configuration with defaults
        try:
            app_config = get_config()
            
            # Build final config with defaults from app config
            final_config = {
                # API Keys
                'openrouter_api_key': app_config.get('OPENROUTER_API_KEY'),
                'replicate_api_key': app_config.get('REPLICATE_API_KEY'),
                
                # Analysis settings (from app config or defaults)
                'confidence_threshold': app_config.get('ANALYSIS_CONFIDENCE_THRESHOLD', 0.5),
                'max_tokens': app_config.get('ANALYSIS_MAX_TOKENS', 3000),
                'temperature': app_config.get('ANALYSIS_TEMPERATURE', 0.1),
                'current_year': datetime.now().year,
                
                # Poster detection settings
                'min_poster_size': app_config.get('POSTER_MIN_SIZE', 50),
                'box_threshold': app_config.get('POSTER_BOX_THRESHOLD', 0.4),
                'text_threshold': app_config.get('POSTER_TEXT_THRESHOLD', 0.2),
                'prompt': app_config.get('POSTER_DETECTION_PROMPT', 'page'),
                'show_visualisation': False,
                'graceful_fallback': app_config.get('POSTER_GRACEFUL_FALLBACK', True),
                
                # Model settings
                'openrouter_model': app_config.get('ANALYSIS_PRIMARY_MODEL', 'google/gemini-2.5-flash-lite'),
                'openrouter_site_url': app_config.get('OPENROUTER_SITE_URL', 'https://local-pulse.ai'),
                'openrouter_site_name': app_config.get('OPENROUTER_SITE_NAME', 'Local Pulse'),
                'replicate_model': app_config.get('POSTER_DETECTION_MODEL', 
                    'adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa')
            }
            
            # Override with any provided config
            if config:
                final_config.update(config)
                
        except Exception as config_error:
            logger.error(f"Error getting config: {config_error}, using defaults")
            # Minimal fallback config
            final_config = {
                'openrouter_api_key': config.get('openrouter_api_key') if config else None,
                'replicate_api_key': config.get('replicate_api_key') if config else None,
                'openrouter_model': 'google/gemini-2.5-flash-lite',
                'graceful_fallback': True
            }
        
        events = []
        
        # Detect posters if Replicate API is available
        if final_config.get('replicate_api_key'):
            detector = PosterDetector(final_config)
            
            # Convert to base64 for detection
            _, buffer = cv2.imencode('.png', image)
            image_base64 = base64.b64encode(buffer).decode('utf-8')
            
            # Detect posters
            detections = await detector.detect_posters(image_base64)
            
            # Extract crops
            poster_crops = detector.extract_crops(image, detections)
            
            logger.info(f"Processing {len(poster_crops)} poster(s)")
        else:
            # No detection, use full image
            poster_crops = [image]
            logger.info("Using full image (no poster detection)")
        
        # Analyze each poster
        analyzer = MultimodalAnalyzer(final_config)
        
        for i, poster_image in enumerate(poster_crops):
            logger.info(f"Analyzing poster {i+1}/{len(poster_crops)}")
            event_data = await analyzer.analyze(poster_image)
            
            if event_data:
                events.append(event_data)
        
        # Calculate overall confidence
        if events:
            avg_confidence = sum(e.get('extractionConfidence', 0) for e in events) / len(events)
        else:
            avg_confidence = 0.0
        
        return {
            "success": len(events) > 0,
            "events": events,
            "poster_count": len(poster_crops),
            "confidence": avg_confidence,
            "image_path": image_path
        }
        
    except Exception as e:
        import traceback
        logger.error(f"Error in analyze_poster_tool: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        return {
            "success": False,
            "error": str(e),
            "events": []
        }
