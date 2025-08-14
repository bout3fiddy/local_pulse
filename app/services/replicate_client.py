"""
Replicate API Client with Integrated Cost Monitoring and LangSmith Observability

This module provides a client for Replicate API calls with automatic
cost tracking, usage metrics extraction, and comprehensive tracing via LangSmith.
"""

import requests
import json
import time
import uuid
import asyncio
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

class ReplicateClient:
    """Client for Replicate API with cost monitoring."""
    
    def __init__(self, api_token: str):
        """Initialize the Replicate client."""
        self.api_token = api_token
        self.base_url = "https://api.replicate.com/v1"
        self.headers = {
            "Authorization": f"Token {api_token}",
            "Content-Type": "application/json"
        }
    
    def _extract_usage_metrics(self, response_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract usage metrics from Replicate API response.
        
        Args:
            response_data: Response data from Replicate API
            
        Returns:
            Dictionary containing usage metrics
        """
        metrics = {
            'inference_time_seconds': 0.0,
            'model_version': None,
            'prediction_id': None
        }
        
        try:
            # Extract prediction ID
            if 'id' in response_data:
                metrics['prediction_id'] = response_data['id']
            
            # Extract model version
            if 'version' in response_data:
                metrics['model_version'] = response_data['version']
            
            # Calculate inference time if available
            if 'started_at' in response_data and 'completed_at' in response_data:
                start_time = response_data['started_at']
                end_time = response_data['completed_at']
                
                if start_time and end_time:
                    # Parse timestamps and calculate difference
                    import datetime
                    start_dt = datetime.datetime.fromisoformat(start_time.replace('Z', '+00:00'))
                    end_dt = datetime.datetime.fromisoformat(end_time.replace('Z', '+00:00'))
                    inference_time = (end_dt - start_dt).total_seconds()
                    metrics['inference_time_seconds'] = inference_time
            
            # If no timing data, estimate based on model type
            elif 'model' in response_data:
                model = response_data['model']
                if 'yolo' in model.lower():
                    metrics['inference_time_seconds'] = 2.0  # Estimated for YOLO
                elif 'trocr' in model.lower() or 'ocr' in model.lower():
                    metrics['inference_time_seconds'] = 3.0  # Estimated for TrOCR
                else:
                    metrics['inference_time_seconds'] = 1.0  # Default estimate
            
        except Exception as e:
            logger.error(f"Error extracting usage metrics: {e}")
        
        return metrics
    
    @traceable(name="Replicate_Model_Prediction")
    async def predict(self, model_version: str, input_data: Dict[str, Any], 
                     user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Make a prediction using Replicate API with cost monitoring.
        
        Args:
            model_version: Model version identifier
            input_data: Input data for the model
            user_id: Optional user identifier for tracking
            
        Returns:
            Prediction results with metadata
        """
        request_id = str(uuid.uuid4())
        start_time = time.time()
        
        try:
            # Prepare request payload
            payload = {
                "version": model_version,
                "input": input_data
            }
            
            # Make API call
            response = requests.post(
                f"{self.base_url}/predictions",
                headers=self.headers,
                json=payload,
                timeout=300  # 5 minute timeout
            )
            response.raise_for_status()
            
            prediction_data = response.json()
            
            # Poll for results if prediction is not complete
            while prediction_data.get('status') not in ['succeeded', 'failed', 'canceled']:
                await asyncio.sleep(1)
                
                response = requests.get(
                    prediction_data['urls']['get'],
                    headers=self.headers,
                    timeout=30
                )
                response.raise_for_status()
                prediction_data = response.json()
            
            # Extract usage metrics
            usage_metrics = self._extract_usage_metrics(prediction_data)
            
            # Log the API call for cost monitoring
            log_api_call(
                api_name="replicate",
                usage_metrics=usage_metrics,
                user_id=user_id,
                request_id=request_id,
                status=prediction_data.get('status', 'unknown')
            )
            
            # Calculate total request time
            total_time = time.time() - start_time
            logger.info(f"Replicate prediction completed in {total_time:.2f}s - Cost: ${usage_metrics.get('inference_time_seconds', 0) * 0.0001:.6f}")
            
            return {
                'status': prediction_data.get('status'),
                'output': prediction_data.get('output'),
                'usage_metrics': usage_metrics,
                'request_id': request_id
            }
            
        except requests.exceptions.RequestException as e:
            # Log failed API call
            log_api_call(
                api_name="replicate",
                usage_metrics={'inference_time_seconds': 0.0},
                user_id=user_id,
                request_id=request_id,
                status="error",
                error_message=str(e)
            )
            raise
    
    @traceable(name="YOLO_Poster_Detection")
    async def predict_yolo(self, image_base64: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Make a YOLO prediction for object detection.
        
        Args:
            image_base64: Base64 encoded image
            user_id: Optional user identifier
            
        Returns:
            YOLO detection results
        """
        model_version = "ultralytics/yolov9:6b31e1b9b25d29ebc1cc0d51f5d41131c0d26148e3e03b423d73f664b0e665003"
        
        input_data = {
            "image": image_base64,
            "conf": 0.25,
            "iou": 0.45,
            "classes": None
        }
        
        return await self.predict(model_version, input_data, user_id)
    
    async def predict_trocr(self, image_base64: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Make a TrOCR prediction for text recognition.
        
        Args:
            image_base64: Base64 encoded image
            user_id: Optional user identifier
            
        Returns:
            TrOCR text recognition results
        """
        model_version = "microsoft/trocr-base-handwritten:1c93a3e3bdc1a15b433d8340c0f3b0d6f2d0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0"
        
        input_data = {
            "image": image_base64
        }
        
        return await self.predict(model_version, input_data, user_id)
    
    def get_model_info(self, model_version: str) -> Dict[str, Any]:
        """
        Get information about a specific model version.
        
        Args:
            model_version: Model version identifier
            
        Returns:
            Model information
        """
        try:
            response = requests.get(
                f"{self.base_url}/models/{model_version}",
                headers=self.headers,
                timeout=30
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Error getting model info: {e}")
            return {}

# Global client instance
replicate_client = None

def initialize_replicate_client(api_token: str):
    """Initialize the global Replicate client."""
    global replicate_client
    replicate_client = ReplicateClient(api_token)

def get_replicate_client() -> ReplicateClient:
    """Get the global Replicate client instance."""
    if replicate_client is None:
        raise RuntimeError("Replicate client not initialized. Call initialize_replicate_client() first.")
    return replicate_client
