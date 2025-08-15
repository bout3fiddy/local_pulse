"""
Multi-modal Analysis Processor - Portkey LLM Gateway Integration

This module handles comprehensive poster analysis using advanced LLM capabilities
through Portkey's unified AI gateway for optimal flexibility and reliability:

- Access to multiple LLM providers (Gemini, GPT-4, Claude) through single API
- Built-in observability, cost monitoring, and performance analytics
- Automatic failover and intelligent routing between providers
- Optimized for structured data extraction from complex visual content

Key Capabilities:
- OCR text extraction with high accuracy across multiple languages
- QR code detection and URL decoding
- Structured event data extraction with confidence scoring
- Advanced prompt engineering with modular prompt system v3.0
- Real-time cost monitoring and usage analytics
- Automatic retry logic and error handling

This processor replaces separate OCR and event data extraction steps with a single,
more powerful analysis pipeline using dynamic prompt construction and LLM reasoning.
"""

import cv2
import numpy as np
import base64
import json
import sys
import os
from typing import Optional, Dict, Any
import logging

from ..core.ai_interfaces import MultiModalProvider, encode_image_to_base64
from ..core.prompt_manager import PromptManager

logger = logging.getLogger(__name__)


class MultiModalProcessor:
    """
    Handles multi-modal analysis of poster images using AI providers.
    
    This processor combines:
    1. OCR text extraction
    2. QR code detection and decoding
    3. Structured event data extraction
    4. Language detection
    5. Data validation and formatting
    
    Uses the modular prompt system for dynamic context-aware analysis.
    """
    
    def __init__(self, 
                 multimodal_analyzer_provider: MultiModalProvider,
                 confidence_threshold: float = 0.7,
                 current_year: int = 2025,
                 prompts_dir: str = "prompts"):
        """
        Initialize the multi-modal processor with a specific provider.
        
        This processor uses Portkey for LLM-based multimodal analysis:
        - Access to multiple LLM providers (Gemini, GPT-4, Claude)
        - Built-in observability and cost monitoring
        - Automatic failover and routing capabilities
        - Optimized for structured data extraction from images
        
        Args:
            multimodal_analyzer_provider: Pre-configured multimodal analysis provider (e.g., PortkeyMultiModalAnalyzer)
            confidence_threshold: Minimum confidence for extracted data (default: 0.7)
            current_year: Current year for date validation
            prompts_dir: Directory containing prompt files
        """
        self.analyzer = multimodal_analyzer_provider
        self.confidence_threshold = confidence_threshold
        self.current_year = current_year
        
        # Initialize the prompt manager
        self.prompt_manager = PromptManager(prompts_dir)
        
        # Log initialization
        prompt_stats = self.prompt_manager.get_prompt_stats()
        logger.info(f"MultiModalProcessor initialized with {multimodal_analyzer_provider.__class__.__name__}")
        logger.info(f"Analysis parameters: confidence_threshold={confidence_threshold}, current_year={current_year}")
        logger.info(f"Prompt system: {prompt_stats}")
        
    async def analyze_poster(self, image: np.ndarray, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Perform comprehensive multi-modal analysis of a poster image.
        
        Args:
            image: Input poster image as numpy array
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Structured event data dictionary or None if analysis failed
        """
        try:
            logger.info("Starting multi-modal poster analysis")
            
            # Convert image to base64 for API
            image_base64 = self._image_to_base64(image)
            
            # Create comprehensive analysis prompt
            prompt = self._create_analysis_prompt()
            
            # Perform multi-modal analysis using Gemini
            result = await self._perform_multimodal_analysis(image_base64, prompt, user_id)
            
            if not result:
                logger.warning("Multi-modal analysis returned no result")
                return None
            
            # Parse and validate the structured response
            event_data = self._parse_and_validate_response(result)
            
            if event_data:
                logger.info("Successfully completed multi-modal analysis")
                return event_data
            else:
                logger.warning("Failed to extract valid event data from analysis")
                return None
            
        except Exception as e:
            logger.error(f"Error in multi-modal analysis: {e}")
            return None
    
    def _image_to_base64(self, image: np.ndarray) -> str:
        """
        Convert numpy array image to base64 string.
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Base64 encoded image string
        """
        try:
            # Ensure image is in the right format for encoding
            if len(image.shape) == 2:
                # Convert grayscale to BGR for consistent encoding
                image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            
            # Encode image with high quality
            _, buffer = cv2.imencode('.png', image, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            return base64.b64encode(buffer).decode('utf-8')
            
        except Exception as e:
            logger.error(f"Error converting image to base64: {e}")
            raise
    
    def _create_analysis_prompt(self) -> str:
        """
        Create the comprehensive analysis prompt using the modular prompt system.
        
        Returns:
            Formatted prompt string constructed from external prompt files
        """
        try:
            # Use the modular prompt system v3.0
            prompt = self.prompt_manager.get_full_prompt()
            
            if not prompt:
                logger.error("Failed to construct prompt from prompt manager, using fallback")
                return self._get_fallback_prompt()
            
            logger.debug(f"Constructed modular prompt ({len(prompt)} characters)")
            return prompt
            
        except Exception as e:
            logger.error(f"Error constructing modular prompt: {e}, using fallback")
            return self._get_fallback_prompt()
    
    def _get_fallback_prompt(self) -> str:
        """
        Fallback prompt in case the modular system fails.
        
        Returns:
            Basic fallback prompt string
        """
        return f"""Analyze the provided event poster image. Extract structured event data as a JSON object.

Current year: {self.current_year}

Return only valid JSON with this comprehensive v3.0 schema:
{{
  "eventName": "string | null",
  "categories": ["string"],
  "artists": ["string"],
  "venue": {{ "name": "string | null", "address": "string | null" }},
  "date": {{ 
    "rawText": "string | null", 
    "iso_startDate": "YYYY-MM-DD | null",
    "iso_endDate": "YYYY-MM-DD | null",
    "recurrenceRule": "string | null"
  }},
  "time": {{ "rawText": "string | null", "iso_24h": "HH:MM | null" }},
  "price": {{
    "rawText": "string | null",
    "amount": "float | null",
    "currency": "string (ISO 4217) | null",
    "isFree": "boolean"
  }},
  "ticketing": {{ "platform": "string | null", "url": "string | null" }},
  "contactInfo": {{
    "website": "string | null",
    "email": "string | null",
    "socialMedia": [{{"platform": "string", "handle": "string"}}]
  }},
  "sponsors": ["string"],
  "qrCodeURL": "string | null",
  "fullExtractedText": "string",
  "detectedLanguage": "string (ISO 639-1 code) | null",
  "extractionConfidence": "float (0.0 to 1.0)"
}}"""
    
    async def _perform_multimodal_analysis(self, image_base64: str, prompt: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Perform the actual multi-modal analysis using AI provider.
        
        Args:
            image_base64: Base64 encoded image
            prompt: Analysis prompt
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Analysis result or None if failed
        """
        try:
            from ..core.monitoring import log_api_call
            
            # Call AI provider for multi-modal analysis
            response = await self.analyzer.analyze_image_with_prompt(
                image_data=image_base64,
                prompt=prompt,
                temperature=0.1,
                max_tokens=4000
            )
            
            # Log API usage for monitoring
            if response.success:
                await log_api_call(
                    api_name="ai_multimodal_analysis",
                    model_name=response.usage.model_name,
                    input_data={"image_size": len(image_base64), "prompt_length": len(prompt)},
                    response_data={"response_length": len(response.content)},
                    usage_metrics=response.usage.__dict__,
                    user_id=user_id
                )
            
            if not response.success:
                logger.error(f"AI multi-modal analysis failed: {response.error_message}")
                return None
            
            if not response.content:
                logger.error("No content in AI analysis response")
                return None
            
            # Return result in expected format
            return {"text": response.content}
            
        except Exception as e:
            logger.error(f"Error in AI multi-modal analysis: {e}")
            return None
    
    def _parse_and_validate_response(self, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Parse and validate the Gemini response.
        
        Args:
            result: Raw result from Gemini API
            
        Returns:
            Parsed and validated event data or None
        """
        try:
            response_text = result.get('text', '')
            
            # Extract JSON from response
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start == -1 or json_end == 0:
                logger.error("No JSON found in Gemini response")
                return None
            
            json_str = response_text[json_start:json_end]
            event_data = json.loads(json_str)
            
            # Validate the structure
            if not self._validate_event_data_structure(event_data):
                logger.error("Event data does not match expected structure")
                return None
            
            # Enhance and normalize the data
            enhanced_data = self._enhance_event_data(event_data)
            
            return enhanced_data
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from Gemini response: {e}")
            return None
        except Exception as e:
            logger.error(f"Error parsing Gemini response: {e}")
            return None
    
    def _validate_event_data_structure(self, data: Dict[str, Any]) -> bool:
        """
        Validate that the extracted data has the expected structure.
        
        Args:
            data: Extracted event data
            
        Returns:
            True if structure is valid, False otherwise
        """
        try:
            # Check required top-level fields
            required_fields = ['eventName', 'artists', 'venue', 'date', 'time', 'sponsors', 'qrCodeURL', 'fullExtractedText']
            
            for field in required_fields:
                if field not in data:
                    logger.error(f"Missing required field: {field}")
                    return False
            
            # Check venue structure
            venue = data.get('venue', {})
            if not isinstance(venue, dict) or 'name' not in venue or 'address' not in venue:
                logger.error("Invalid venue structure")
                return False
            
            # Check date structure
            date_info = data.get('date', {})
            if not isinstance(date_info, dict) or 'rawText' not in date_info or 'iso_8601' not in date_info:
                logger.error("Invalid date structure")
                return False
            
            # Check time structure
            time_info = data.get('time', {})
            if not isinstance(time_info, dict) or 'rawText' not in time_info or 'iso_24h' not in time_info:
                logger.error("Invalid time structure")
                return False
            
            # Check arrays
            if not isinstance(data.get('artists', []), list):
                logger.error("Artists field must be an array")
                return False
            
            if not isinstance(data.get('sponsors', []), list):
                logger.error("Sponsors field must be an array")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error validating event data structure: {e}")
            return False
    
    def _enhance_event_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enhance and normalize the extracted event data.
        
        Args:
            data: Raw extracted data
            
        Returns:
            Enhanced and normalized data
        """
        try:
            enhanced = data.copy()
            
            # Clean and normalize text fields
            enhanced['eventName'] = self._normalize_text(enhanced.get('eventName'))
            enhanced['venue']['name'] = self._normalize_text(enhanced['venue'].get('name'))
            enhanced['venue']['address'] = self._normalize_text(enhanced['venue'].get('address'))
            enhanced['qrCodeURL'] = self._normalize_url(enhanced.get('qrCodeURL'))
            enhanced['fullExtractedText'] = self._normalize_text(enhanced.get('fullExtractedText'))
            
            # Clean arrays
            enhanced['artists'] = [self._normalize_text(artist) for artist in enhanced.get('artists', []) if self._normalize_text(artist)]
            enhanced['sponsors'] = [self._normalize_text(sponsor) for sponsor in enhanced.get('sponsors', []) if self._normalize_text(sponsor)]
            
            # Validate date format
            if enhanced['date'].get('iso_8601'):
                enhanced['date']['iso_8601'] = self._validate_date_format(enhanced['date']['iso_8601'])
            
            # Validate time format
            if enhanced['time'].get('iso_24h'):
                enhanced['time']['iso_24h'] = self._validate_time_format(enhanced['time']['iso_24h'])
            
            # Add confidence score based on data completeness
            enhanced['confidence'] = self._calculate_confidence_score(enhanced)
            
            return enhanced
            
        except Exception as e:
            logger.error(f"Error enhancing event data: {e}")
            return data
    
    def _normalize_text(self, text: Any) -> Optional[str]:
        """Normalize text fields."""
        if not text or not isinstance(text, str):
            return None
        text = text.strip()
        return text if text else None
    
    def _normalize_url(self, url: Any) -> Optional[str]:
        """Normalize URL format."""
        if not url or not isinstance(url, str):
            return None
        
        url = url.strip()
        if url.startswith(('http://', 'https://', 'www.')):
            return url
        return None
    
    def _validate_date_format(self, date_str: str) -> Optional[str]:
        """Validate and normalize date format."""
        import re
        if re.match(r'\d{4}-\d{2}-\d{2}', date_str.strip()):
            return date_str.strip()
        return None
    
    def _validate_time_format(self, time_str: str) -> Optional[str]:
        """Validate and normalize time format."""
        import re
        if re.match(r'\d{2}:\d{2}', time_str.strip()):
            return time_str.strip()
        return None
    
    def _calculate_confidence_score(self, data: Dict[str, Any]) -> float:
        """
        Calculate confidence score based on data completeness and quality.
        
        Args:
            data: Event data
            
        Returns:
            Confidence score between 0 and 1
        """
        try:
            score = 0.0
            max_score = 0.0
            
            # Event name (high importance)
            if data.get('eventName'):
                score += 0.25
            max_score += 0.25
            
            # Artists (high importance)
            if data.get('artists') and len(data['artists']) > 0:
                score += 0.2
            max_score += 0.2
            
            # Venue name (medium importance)
            if data.get('venue', {}).get('name'):
                score += 0.15
            max_score += 0.15
            
            # Date (high importance)
            if data.get('date', {}).get('iso_8601'):
                score += 0.2
            max_score += 0.2
            
            # Time (medium importance)
            if data.get('time', {}).get('iso_24h'):
                score += 0.1
            max_score += 0.1
            
            # Full text extraction (low importance but indicates OCR success)
            if data.get('fullExtractedText') and len(data['fullExtractedText']) > 20:
                score += 0.1
            max_score += 0.1
            
            return score / max_score if max_score > 0 else 0.0
            
        except Exception as e:
            logger.error(f"Error calculating confidence score: {e}")
            return 0.5
    
    def get_processor_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the processor configuration.
        
        Returns:
            Dictionary with processor statistics
        """
        return {
            "model_name": getattr(self.analyzer, 'model_name', 'unknown'),
            "model_provider": getattr(self.analyzer, 'provider', 'unknown'),
            "confidence_threshold": self.confidence_threshold,
            "current_year": self.current_year,
            "capabilities": [
                "ocr_text_extraction",
                "qr_code_decoding", 
                "structured_data_extraction",
                "multi_language_support",
                "confidence_scoring"
            ],
            "analyzer_class": self.analyzer.__class__.__name__,
            "model_type": "multimodal"
        }
