"""
Google Gemini API Client with Integrated Cost Monitoring and LangSmith Observability

This module provides a client for Google Gemini API calls with automatic
cost tracking, usage metrics extraction, and comprehensive tracing via LangSmith.
"""

import google.generativeai as genai
import time
import uuid
from typing import Dict, Any, Optional, List
import logging
from ..core.monitoring import log_api_call

# LangSmith observability - graceful import
try:
    from langsmith import traceable
    LANGSMITH_AVAILABLE = True
except ImportError:
    # Create a no-op decorator if LangSmith is not available
    def traceable(name: str = None, **kwargs):
        def decorator(func):
            return func
        return decorator
    LANGSMITH_AVAILABLE = False

logger = logging.getLogger(__name__)

class GeminiClient:
    """Client for Google Gemini API with cost monitoring."""
    
    def __init__(self, api_key: str):
        """Initialize the Gemini client."""
        self.api_key = api_key
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-2.5-flash')
    
    def _extract_usage_metrics(self, response) -> Dict[str, Any]:
        """
        Extract usage metrics from Gemini API response.
        
        Args:
            response: Response from Gemini API
            
        Returns:
            Dictionary containing usage metrics
        """
        metrics = {
            'promptTokenCount': 0,
            'candidatesTokenCount': 0,
            'totalTokenCount': 0
        }
        
        try:
            # Extract usage metadata if available
            if hasattr(response, 'usage_metadata'):
                usage = response.usage_metadata
                metrics['promptTokenCount'] = getattr(usage, 'prompt_token_count', 0)
                metrics['candidatesTokenCount'] = getattr(usage, 'candidates_token_count', 0)
                metrics['totalTokenCount'] = getattr(usage, 'total_token_count', 0)
            
            # If no usage metadata, estimate based on text length
            else:
                # Estimate tokens (rough approximation: 1 token ≈ 4 characters)
                if hasattr(response, 'text'):
                    text_length = len(response.text)
                    metrics['candidatesTokenCount'] = max(1, text_length // 4)
                
                # Estimate prompt tokens if available
                if hasattr(response, 'prompt_feedback'):
                    # This is a rough estimate
                    metrics['promptTokenCount'] = 100  # Default estimate
            
        except Exception as e:
            logger.error(f"Error extracting usage metrics: {e}")
        
        return metrics
    
    @traceable(name="Gemini_Content_Generation")
    async def generate_content(self, prompt: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate content using Gemini API with cost monitoring.
        
        Args:
            prompt: Input prompt for the model
            user_id: Optional user identifier for tracking
            
        Returns:
            Generated content with metadata
        """
        request_id = str(uuid.uuid4())
        start_time = time.time()
        
        try:
            # Make API call
            response = self.model.generate_content(prompt)
            
            # Extract usage metrics
            usage_metrics = self._extract_usage_metrics(response)
            
            # Calculate total request time
            total_time = time.time() - start_time
            
            # Log the API call for cost monitoring
            log_api_call(
                api_name="gemini",
                usage_metrics=usage_metrics,
                user_id=user_id,
                request_id=request_id,
                status="success"
            )
            
            # Calculate estimated cost
            input_cost = usage_metrics['promptTokenCount'] * 0.000001
            output_cost = usage_metrics['candidatesTokenCount'] * 0.000002
            total_cost = input_cost + output_cost
            
            logger.info(f"Gemini generation completed in {total_time:.2f}s - Cost: ${total_cost:.6f}")
            
            return {
                'text': response.text,
                'usage_metrics': usage_metrics,
                'request_id': request_id,
                'total_time': total_time
            }
            
        except Exception as e:
            # Log failed API call
            log_api_call(
                api_name="gemini",
                usage_metrics={'promptTokenCount': 0, 'candidatesTokenCount': 0},
                user_id=user_id,
                request_id=request_id,
                status="error",
                error_message=str(e)
            )
            raise
    
    @traceable(name="Gemini_Multimodal_Analysis")
    async def analyze_image_with_text(self, image_base64: str, prompt: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Analyze an image with text prompt using Gemini's multi-modal capabilities.
        
        Args:
            image_base64: Base64 encoded image
            prompt: Text prompt for analysis
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Dictionary containing response and usage metrics
        """
        request_id = str(uuid.uuid4())
        start_time = time.time()
        
        try:
            import base64
            from PIL import Image
            import io
            
            # Decode base64 image
            image_data = base64.b64decode(image_base64)
            image = Image.open(io.BytesIO(image_data))
            
            # Generate content with image and text
            response = self.model.generate_content([prompt, image])
            
            # Extract usage metrics
            usage_metrics = self._extract_usage_metrics(response)
            
            # Calculate total request time
            total_time = time.time() - start_time
            usage_metrics["image_size_bytes"] = len(image_data)
            
            # Log API call for cost monitoring
            log_api_call(
                api_name="gemini_multimodal",
                usage_metrics=usage_metrics,
                user_id=user_id,
                request_id=request_id,
                status="success"
            )
            
            # Calculate estimated cost (higher for multimodal)
            input_cost = usage_metrics['promptTokenCount'] * 0.000001
            output_cost = usage_metrics['candidatesTokenCount'] * 0.000002
            image_cost = len(image_data) * 0.000000001  # Rough estimate for image processing
            total_cost = input_cost + output_cost + image_cost
            
            logger.info(f"Gemini multimodal analysis completed in {total_time:.2f}s - Cost: ${total_cost:.6f}")
            
            return {
                "text": response.text,
                "usage_metrics": usage_metrics,
                "request_id": request_id,
                "total_time": total_time
            }
            
        except Exception as e:
            # Log failed API call
            log_api_call(
                api_name="gemini_multimodal",
                usage_metrics={
                    "promptTokenCount": 0,
                    "candidatesTokenCount": 0,
                    "image_size_bytes": len(base64.b64decode(image_base64)) if image_base64 else 0
                },
                user_id=user_id,
                request_id=request_id,
                status="error",
                error_message=str(e)
            )
            raise
    
    async def extract_event_data(self, text: str, language: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Extract structured event data from text using Gemini.
        
        Args:
            text: Raw text extracted from poster
            language: Detected language
            user_id: Optional user identifier
            
        Returns:
            Structured event data or None
        """
        try:
            # Prepare prompt for event data extraction
            prompt = f"""
            Analyze the following event poster text and extract structured information.
            Language: {language}
            
            Text: {text}
            
            Please return a JSON object with the following structure:
            {{
                "title": "Event title",
                "artists": ["Artist 1", "Artist 2"],
                "venue": "Venue name",
                "date": "YYYY-MM-DD",
                "time": "HH:MM",
                "language": "{language}",
                "confidence": 0.95
            }}
            
            If any field cannot be determined, use null. For dates, use ISO format (YYYY-MM-DD).
            For times, use 24-hour format (HH:MM).
            """
            
            # Generate content
            result = await self.generate_content(prompt, user_id)
            
            # Parse JSON response
            try:
                import json
                response_text = result['text']
                json_start = response_text.find('{')
                json_end = response_text.rfind('}') + 1
                
                if json_start != -1 and json_end != 0:
                    json_str = response_text[json_start:json_end]
                    event_data = json.loads(json_str)
                    
                    # Validate required fields
                    if event_data.get('title') or event_data.get('artists') or event_data.get('venue'):
                        return event_data
                
            except json.JSONDecodeError:
                logger.error("Failed to parse JSON response from Gemini")
            
            return None
            
        except Exception as e:
            logger.error(f"Error extracting event data: {e}")
            return None
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the Gemini model.
        
        Returns:
            Model information
        """
        try:
            return {
                'model_name': 'gemini-2.0-flash-exp',
                'provider': 'google',
                'capabilities': ['text-generation', 'structured-data-extraction']
            }
        except Exception as e:
            logger.error(f"Error getting model info: {e}")
            return {}

# Global client instance
gemini_client = None

def initialize_gemini_client(api_key: str):
    """Initialize the global Gemini client."""
    global gemini_client
    gemini_client = GeminiClient(api_key)

def get_gemini_client() -> GeminiClient:
    """Get the global Gemini client instance."""
    if gemini_client is None:
        raise RuntimeError("Gemini client not initialized. Call initialize_gemini_client() first.")
    return gemini_client
