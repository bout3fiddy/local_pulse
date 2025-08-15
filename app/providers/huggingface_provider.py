"""
Hugging Face AI Provider Implementation

This module implements the abstract AI interfaces using Hugging Face's Inference API,
providing access to YOLO and other computer vision models for object detection.
"""

import json
import logging
import time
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
        
        # Set up headers
        self.headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json"
        }
        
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
            # Convert image to base64 if needed
            if isinstance(image_data, bytes):
                image_b64 = encode_image_to_base64(image_data)
            else:
                image_b64 = image_data
            
            # Prepare the API request
            url = f"{self.base_url}/{self.model_name}"
            
            # For Hugging Face, we send the image as base64 in the inputs
            payload = {
                "inputs": image_b64,
                "parameters": {
                    "threshold": confidence_threshold
                }
            }
            
            # Make the API call
            response = requests.post(
                url,
                headers=self.headers,
                json=payload,
                timeout=30
            )
            
            inference_time = time.time() - start_time
            
            if response.status_code == 200:
                # Parse the response
                detections = response.json()
                
                # Filter and format detections
                filtered_detections = []
                for detection in detections[:max_detections]:
                    if detection.get('score', 0) >= confidence_threshold:
                        # Convert to standardized format
                        box = detection.get('box', {})
                        filtered_detections.append({
                            'class': detection.get('label', 'unknown'),
                            'confidence': detection.get('score', 0),
                            'bbox': [
                                box.get('xmin', 0),
                                box.get('ymin', 0),
                                box.get('xmax', 0) - box.get('xmin', 0),  # width
                                box.get('ymax', 0) - box.get('ymin', 0)   # height
                            ]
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
                    output_tokens=len(json.dumps(result_data)) // 4,  # Rough estimate
                    total_tokens=len(json.dumps(result_data)) // 4,
                    inference_time_seconds=inference_time,
                    model_name=self.model_name,
                    provider=self.provider,
                    cost_estimate=0.0001  # Estimated cost per inference
                )
                
                return AIResponse(
                    content=json.dumps(result_data),
                    usage=usage,
                    raw_response=response.json(),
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
                raw_response={},
                success=False,
                error_message=error_msg
            )


class HuggingFaceProviderFactory(AIProviderFactory):
    """Factory for creating Hugging Face-based AI providers."""
    
    def __init__(self, api_token: str):
        """
        Initialize Hugging Face factory.
        
        Args:
            api_token: Hugging Face API token
        """
        self.api_token = api_token
        
    def create_object_detector(self, config: Dict[str, Any]) -> ObjectDetectionProvider:
        """Create Hugging Face object detector."""
        return HuggingFaceObjectDetector(self.api_token, config)
    
    def create_multimodal_analyzer(self, config: Dict[str, Any]):
        """Hugging Face doesn't provide multimodal analysis - use Portkey for this."""
        raise NotImplementedError(
            "Hugging Face provider is for object detection only. "
            "Use Portkey provider for multimodal analysis."
        )
