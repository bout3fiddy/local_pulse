"""
Abstract AI Provider Interfaces

This module defines the abstract interfaces for AI providers to ensure
complete provider independence. All AI operations go through these interfaces.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Union
import base64
from dataclasses import dataclass


@dataclass
class AIUsageMetrics:
    """Standardized usage metrics from AI providers."""
    
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    inference_time_seconds: float = 0.0
    model_name: str = ""
    provider: str = ""
    cost_estimate: float = 0.0


@dataclass
class AIResponse:
    """Standardized response from AI providers."""
    
    content: str
    usage: AIUsageMetrics
    raw_response: Dict[str, Any]
    success: bool = True
    error_message: Optional[str] = None


class ObjectDetectionProvider(ABC):
    """Abstract interface for object detection services."""
    
    @abstractmethod
    async def detect_objects(
        self,
        image_data: Union[str, bytes],
        confidence_threshold: float = 0.7,
        max_detections: int = 10,
        **kwargs
    ) -> AIResponse:
        """
        Detect objects in an image.
        
        Args:
            image_data: Base64 encoded image string or raw bytes
            confidence_threshold: Minimum confidence for detections
            max_detections: Maximum number of detections to return
            **kwargs: Provider-specific parameters
            
        Returns:
            AIResponse with detection results in standardized format
        """
        pass


class MultiModalProvider(ABC):
    """Abstract interface for multi-modal AI services (vision + text)."""
    
    @abstractmethod
    async def analyze_image_with_prompt(
        self,
        image_data: Union[str, bytes],
        prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 4000,
        **kwargs
    ) -> AIResponse:
        """
        Analyze image with text prompt for structured data extraction.
        
        Args:
            image_data: Base64 encoded image string or raw bytes
            prompt: Text prompt for analysis
            temperature: Sampling temperature
            max_tokens: Maximum tokens in response
            **kwargs: Provider-specific parameters
            
        Returns:
            AIResponse with analysis results
        """
        pass


class AIProviderFactory(ABC):
    """Factory interface for creating AI provider instances."""
    
    @abstractmethod
    def create_object_detector(self, config: Dict[str, Any]) -> ObjectDetectionProvider:
        """Create an object detection provider instance."""
        pass
    
    @abstractmethod
    def create_multimodal_analyzer(self, config: Dict[str, Any]) -> MultiModalProvider:
        """Create a multi-modal analyzer provider instance."""
        pass


def encode_image_to_base64(image_data: Union[str, bytes]) -> str:
    """
    Convert image data to base64 string.
    
    Args:
        image_data: Image as bytes or already base64 encoded string
        
    Returns:
        Base64 encoded image string
    """
    if isinstance(image_data, str):
        # Assume it's already base64 encoded
        return image_data
    elif isinstance(image_data, bytes):
        return base64.b64encode(image_data).decode('utf-8')
    else:
        raise ValueError(f"Unsupported image data type: {type(image_data)}")
