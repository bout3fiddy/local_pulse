"""
Hugging Face AI Provider Implementation

This module implements the abstract AI interfaces using Hugging Face's Inference API,
providing access to YOLO and other computer vision models for object detection.
"""

import json
import logging
import time
import base64
import asyncio
from typing import Dict, Any, Union, Optional
import requests

from ..core.ai_interfaces import (
    ObjectDetectionProvider,
    AIProviderFactory,
    AIResponse,
    AIUsageMetrics,
    encode_image_to_base64
)

logger = logging.getLogger(__name__)


class HuggingFaceObjectDetector(ObjectDetectionProvider):
    """Hugging Face implementation for object detection using YOLO models."""
    
    def __init__(self, api_token: str, model_config: Dict[str, Any]):
        """
        Initialize Hugging Face object detector.
        
        Args:
            api_token: Hugging Face API token
            model_config: Configuration for the detection model
        """
        self.api_token = api_token
        self.model_name = model_config.get("model", "hustvl/yolos-tiny")
        self.provider = model_config.get("provider", "huggingface")
        self.base_url = "https://api-inference.huggingface.co/models"
        
        # Set up headers for Hugging Face Inference API
        self.headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "image/png"  # Required for binary image data
        }
        
        logger.info(f"HuggingFaceObjectDetector initialized for model: {self.model_name}")
        
    async def detect_objects(
        self,
        image_data: Union[str, bytes],
        confidence_threshold: float = 0.7,
        max_detections: int = 10,
        **kwargs
    ) -> AIResponse:
        """Detect objects using Hugging Face's YOLO models."""
        start_time = time.time()
        
        try:
            # Convert image data to bytes for Hugging Face API
            if isinstance(image_data, str):
                # Assume it's base64 encoded
                image_bytes = base64.b64decode(image_data)
            else:
                image_bytes = image_data
            
            # Prepare the API request
            url = f"{self.base_url}/{self.model_name}"
            
            # For Hugging Face, we send raw image bytes
            # Run the synchronous request in an executor to make it async
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None,
                lambda: requests.post(
                    url,
                    headers=self.headers,
                    data=image_bytes,
                    timeout=30
                )
            )
            
            inference_time = time.time() - start_time
            
            if response.status_code == 200:
                # Parse the response
                detections = response.json()
                
                # Filter and format detections
                filtered_detections = []
                for detection in detections[:max_detections]:
                    if detection.get('score', 0) >= confidence_threshold:
                        # Convert to standardized format expected by PosterDetector
                        box = detection.get('box', {})
                        # PosterDetector expects bbox as [x1, y1, x2, y2] list
                        bbox = [
                            box.get('xmin', 0),
                            box.get('ymin', 0), 
                            box.get('xmax', 0),
                            box.get('ymax', 0)
                        ]
                        filtered_detections.append({
                            'class': detection.get('label', 'unknown'),
                            'confidence': detection.get('score', 0),
                            'bbox': bbox  # Changed from 'box' to 'bbox' and format to list
                        })
                
                # Create standardized response
                result_data = {
                    'detections': filtered_detections,
                    'model': self.model_name,
                    'provider': self.provider
                }
                
                # Extract usage metrics
                usage = AIUsageMetrics(
                    input_tokens=0,  # Image-based, no tokens
                    output_tokens=0,  # Object detection doesn't use tokens
                    total_tokens=0,
                    inference_time_seconds=inference_time,
                    model_name=self.model_name,
                    provider=self.provider,
                    cost_estimate=0.0001  # Estimated cost per inference
                )
                
                return AIResponse(
                    content=json.dumps(result_data),
                    usage=usage,
                    raw_response={"detections": detections, "status_code": response.status_code},
                    success=True
                )
            
            else:
                error_msg = f"Hugging Face API error: {response.status_code} - {response.text}"
                logger.error(error_msg)
                
                return AIResponse(
                    content="",
                    usage=AIUsageMetrics(
                        inference_time_seconds=inference_time,
                        model_name=self.model_name,
                        provider=self.provider
                    ),
                    raw_response={"error": response.text, "status_code": response.status_code},
                    success=False,
                    error_message=error_msg
                )
                
        except Exception as e:
            inference_time = time.time() - start_time
            error_msg = f"Hugging Face object detection failed: {str(e)}"
            logger.error(error_msg)
            
            return AIResponse(
                content="",
                usage=AIUsageMetrics(
                    inference_time_seconds=inference_time,
                    model_name=self.model_name,
                    provider=self.provider
                ),
                raw_response={"error": str(e)},
                success=False,
                error_message=error_msg
            )


class HuggingFaceProviderFactory(AIProviderFactory):
    """Factory for creating Hugging Face-based AI providers."""
    
    def __init__(self, api_key: str):
        """
        Initialize Hugging Face factory.
        
        Args:
            api_key: Hugging Face API token
        """
        self.api_key = api_key
        
    def create_object_detector(self, config: Dict[str, Any]) -> ObjectDetectionProvider:
        """Create Hugging Face object detector."""
        return HuggingFaceObjectDetector(self.api_key, config)
    
    def create_multimodal_analyzer(self, config: Dict[str, Any]):
        """Hugging Face doesn't provide multimodal analysis - use Portkey for this."""
        raise NotImplementedError(
            "Hugging Face provider is for object detection only. "
            "Use Portkey provider for multimodal analysis."
        )
