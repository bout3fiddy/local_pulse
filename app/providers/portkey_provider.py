"""
Portkey AI Provider Implementation

This module implements the abstract AI interfaces using Portkey's unified API,
providing seamless access to multiple AI providers through a single interface.
"""

import json
import logging
import time
from typing import Dict, Any, Union, Optional

from portkey_ai import Portkey
from ..core.ai_interfaces import (
    ObjectDetectionProvider,
    MultiModalProvider,
    AIProviderFactory,
    AIResponse,
    AIUsageMetrics,
    encode_image_to_base64
)

# Portkey provides built-in observability - no additional tracing needed

logger = logging.getLogger(__name__)


class PortkeyObjectDetector(ObjectDetectionProvider):
    """Portkey implementation for object detection."""
    
    def __init__(self, portkey_client: Portkey, model_config: Dict[str, Any]):
        """
        Initialize Portkey object detector.
        
        Args:
            portkey_client: Configured Portkey client instance
            model_config: Configuration for the detection model
        """
        self.client = portkey_client
        self.model_name = model_config.get("model", "yolo-world")
        self.provider = model_config.get("provider", "replicate")
        
    async def detect_objects(
        self,
        image_data: Union[str, bytes],
        confidence_threshold: float = 0.7,
        max_detections: int = 10,
        **kwargs
    ) -> AIResponse:
        """Detect objects using Portkey's unified interface."""
        start_time = time.time()
        
        try:
            # Convert image to base64 if needed
            image_b64 = encode_image_to_base64(image_data)
            
            # Construct prompt for object detection
            detection_prompt = f"""
            Analyze this image and detect all poster-like objects. Return a JSON response with:
            {{
                "detections": [
                    {{
                        "class": "poster",
                        "confidence": 0.95,
                        "bbox": [x, y, width, height]
                    }}
                ],
                "image_dimensions": [width, height]
            }}
            
            Only include detections with confidence >= {confidence_threshold}.
            Maximum {max_detections} detections.
            """
            
            # Call Portkey API
            response = await self.client.chat.completions.acreate(
                model=self.model_name,
                messages=[
                    {
                        "role": "user", 
                        "content": [
                            {"type": "text", "text": detection_prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}}
                        ]
                    }
                ],
                temperature=0.1,
                max_tokens=2000
            )
            
            inference_time = time.time() - start_time
            
            # Extract usage metrics
            usage = self._extract_usage_metrics(response, inference_time)
            
            # Parse response content
            content = response.choices[0].message.content
            
            return AIResponse(
                content=content,
                usage=usage,
                raw_response=response.model_dump(),
                success=True
            )
            
        except Exception as e:
            logger.error(f"Object detection failed: {e}")
            inference_time = time.time() - start_time
            
            return AIResponse(
                content="",
                usage=AIUsageMetrics(
                    inference_time_seconds=inference_time,
                    model_name=self.model_name,
                    provider=self.provider
                ),
                raw_response={},
                success=False,
                error_message=str(e)
            )
    
    def _extract_usage_metrics(self, response, inference_time: float) -> AIUsageMetrics:
        """Extract usage metrics from Portkey response."""
        usage_data = getattr(response, 'usage', {})
        
        return AIUsageMetrics(
            input_tokens=getattr(usage_data, 'prompt_tokens', 0),
            output_tokens=getattr(usage_data, 'completion_tokens', 0),
            total_tokens=getattr(usage_data, 'total_tokens', 0),
            inference_time_seconds=inference_time,
            model_name=self.model_name,
            provider=self.provider,
            cost_estimate=0.0  # Portkey provides cost tracking
        )


class PortkeyMultiModalAnalyzer(MultiModalProvider):
    """Portkey implementation for multi-modal analysis."""
    
    def __init__(self, portkey_client: Portkey, model_config: Dict[str, Any]):
        """
        Initialize Portkey multi-modal analyzer.
        
        Args:
            portkey_client: Configured Portkey client instance
            model_config: Configuration for the analysis model
        """
        self.client = portkey_client
        self.model_name = model_config.get("model", "gemini-2.5-flash")
        self.provider = model_config.get("provider", "google")
        
    async def analyze_image_with_prompt(
        self,
        image_data: Union[str, bytes],
        prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 4000,
        **kwargs
    ) -> AIResponse:
        """Analyze image with prompt using Portkey's unified interface."""
        start_time = time.time()
        
        try:
            # Convert image to base64 if needed
            image_b64 = encode_image_to_base64(image_data)
            
            # Call Portkey API
            response = await self.client.chat.completions.acreate(
                model=self.model_name,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}}
                        ]
                    }
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"} if "json" in prompt.lower() else None
            )
            
            inference_time = time.time() - start_time
            
            # Extract usage metrics
            usage = self._extract_usage_metrics(response, inference_time)
            
            # Get response content
            content = response.choices[0].message.content
            
            return AIResponse(
                content=content,
                usage=usage,
                raw_response=response.model_dump(),
                success=True
            )
            
        except Exception as e:
            logger.error(f"Multi-modal analysis failed: {e}")
            inference_time = time.time() - start_time
            
            return AIResponse(
                content="",
                usage=AIUsageMetrics(
                    inference_time_seconds=inference_time,
                    model_name=self.model_name,
                    provider=self.provider
                ),
                raw_response={},
                success=False,
                error_message=str(e)
            )
    
    def _extract_usage_metrics(self, response, inference_time: float) -> AIUsageMetrics:
        """Extract usage metrics from Portkey response."""
        usage_data = getattr(response, 'usage', {})
        
        return AIUsageMetrics(
            input_tokens=getattr(usage_data, 'prompt_tokens', 0),
            output_tokens=getattr(usage_data, 'completion_tokens', 0),
            total_tokens=getattr(usage_data, 'total_tokens', 0),
            inference_time_seconds=inference_time,
            model_name=self.model_name,
            provider=self.provider,
            cost_estimate=0.0  # Portkey provides cost tracking
        )


class PortkeyProviderFactory(AIProviderFactory):
    """Factory for creating Portkey-based AI providers."""
    
    def __init__(self, api_key: str, config_id: Optional[str] = None, base_url: Optional[str] = None):
        """
        Initialize Portkey factory.
        
        Args:
            api_key: Portkey API key
            config_id: Optional Portkey config ID for routing/fallbacks
            base_url: Optional custom base URL
        """
        self.client = Portkey(
            api_key=api_key,
            config=config_id,
            base_url=base_url
        )
        
    def create_object_detector(self, config: Dict[str, Any]) -> ObjectDetectionProvider:
        """Create Portkey object detector."""
        return PortkeyObjectDetector(self.client, config)
    
    def create_multimodal_analyzer(self, config: Dict[str, Any]) -> MultiModalProvider:
        """Create Portkey multi-modal analyzer."""
        return PortkeyMultiModalAnalyzer(self.client, config)
