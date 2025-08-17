"""
OpenRouter AI Provider Implementation

This module implements the MultiModalProvider interface using OpenRouter's unified API,
providing access to Google Gemini 2.5 Flash Lite through a single, simple interface.

OpenRouter provides:
- Single API key access to multiple models
- Built-in observability and usage tracking
- No need for individual provider API keys
- Cost optimization through unified billing
"""

import json
import logging
import time
import asyncio
from typing import Dict, Any, Union, Optional

import aiohttp
from ..core.ai_interfaces import (
    MultiModalProvider,
    AIProviderFactory,
    AIResponse,
    AIUsageMetrics,
    encode_image_to_base64
)

logger = logging.getLogger(__name__)


class OpenRouterMultiModalAnalyzer(MultiModalProvider):
    """OpenRouter implementation for multi-modal analysis using Gemini 2.5 Flash Lite."""
    
    def __init__(self, api_key: str, model_config: Dict[str, Any]):
        """
        Initialize OpenRouter multi-modal analyzer.
        
        Args:
            api_key: OpenRouter API key
            model_config: Configuration for the analysis model
        """
        self.api_key = api_key
        self.model_name = model_config.get("model", "google/gemini-2.5-flash-lite")
        self.provider = "openrouter"
        self.base_url = "https://openrouter.ai/api/v1/chat/completions"
        
        # Optional site info for OpenRouter rankings
        self.site_url = model_config.get("site_url", "")
        self.site_name = model_config.get("site_name", "Local Pulse Event Processor")
        
        logger.info(f"OpenRouterMultiModalAnalyzer initialized for model: {self.model_name}")
        
    async def analyze_image_with_prompt(
        self,
        image_data: Union[str, bytes],
        prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 4000,
        **kwargs
    ) -> AIResponse:
        """
        Analyze image with prompt using OpenRouter's unified interface.
        
        Args:
            image_data: Image data as bytes or base64 string
            prompt: Text prompt for analysis
            temperature: Sampling temperature (0.0 to 1.0)
            max_tokens: Maximum tokens in response
            **kwargs: Additional parameters
            
        Returns:
            AIResponse with analysis results and usage metrics
        """
        start_time = time.time()
        
        try:
            # Convert image to base64 if needed
            image_b64 = encode_image_to_base64(image_data)
            
            # Prepare headers
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            # Add optional site info for OpenRouter rankings
            if self.site_url:
                headers["HTTP-Referer"] = self.site_url
            if self.site_name:
                headers["X-Title"] = self.site_name
            
            # Prepare request payload
            payload = {
                "model": self.model_name,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}
                            }
                        ]
                    }
                ],
                "temperature": temperature,
                "max_tokens": max_tokens
            }
            
            # Add response format for JSON requests
            if "json" in prompt.lower():
                payload["response_format"] = {"type": "json_object"}
            
            logger.debug(f"Making OpenRouter API request to {self.model_name}")
            
            # Make async request to OpenRouter
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.base_url,
                    headers=headers,
                    data=json.dumps(payload),
                    timeout=aiohttp.ClientTimeout(total=120)  # 2 minute timeout
                ) as response:
                    # Log response details for debugging
                    logger.debug(f"OpenRouter response: status={response.status}, content_type={response.content_type}")
                    
                    if not response.ok:
                        # Handle non-JSON error responses (like 503 HTML errors)
                        response_text = await response.text()
                        logger.error(f"OpenRouter API error: {response.status}, content_type={response.content_type}")
                        logger.error(f"Response body: {response_text[:500]}...")
                        raise Exception(f"OpenRouter API error: {response.status} - {response_text[:200]}")
                    
                    response_data = await response.json()
            
            inference_time = time.time() - start_time
            
            # Extract usage metrics
            usage = self._extract_usage_metrics(response_data, inference_time)
            
            # Get response content
            content = response_data["choices"][0]["message"]["content"]
            
            logger.debug(f"OpenRouter analysis completed in {inference_time:.2f}s")
            
            return AIResponse(
                content=content,
                usage=usage,
                raw_response=response_data,
                success=True
            )
            
        except Exception as e:
            inference_time = time.time() - start_time
            logger.error(f"OpenRouter multi-modal analysis failed: {e}")
            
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
    
    def _extract_usage_metrics(self, response_data: dict, inference_time: float) -> AIUsageMetrics:
        """
        Extract usage metrics from OpenRouter response.
        
        Args:
            response_data: Raw response from OpenRouter API
            inference_time: Request processing time in seconds
            
        Returns:
            AIUsageMetrics with token usage and cost information
        """
        usage_data = response_data.get("usage", {})
        
        # OpenRouter provides detailed usage metrics
        input_tokens = usage_data.get("prompt_tokens", 0)
        output_tokens = usage_data.get("completion_tokens", 0)
        total_tokens = usage_data.get("total_tokens", input_tokens + output_tokens)
        
        # Estimate cost for Gemini 2.5 Flash Lite (very approximate)
        # OpenRouter typically provides cost in response, but we'll estimate
        cost_per_1k_input = 0.000075  # $0.075 per 1M tokens
        cost_per_1k_output = 0.0003    # $0.30 per 1M tokens
        
        estimated_cost = (
            (input_tokens / 1000) * cost_per_1k_input +
            (output_tokens / 1000) * cost_per_1k_output
        )
        
        return AIUsageMetrics(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            inference_time_seconds=inference_time,
            model_name=self.model_name,
            provider=self.provider,
            cost_estimate=estimated_cost
        )


class OpenRouterProviderFactory(AIProviderFactory):
    """Factory for creating OpenRouter-based AI providers."""
    
    def __init__(self, api_key: str, site_url: Optional[str] = None, site_name: Optional[str] = None):
        """
        Initialize OpenRouter factory.
        
        Args:
            api_key: OpenRouter API key
            site_url: Optional site URL for OpenRouter rankings
            site_name: Optional site name for OpenRouter rankings
        """
        self.api_key = api_key
        self.site_url = site_url
        self.site_name = site_name
        
        logger.info("OpenRouterProviderFactory initialized")
        
    def create_object_detector(self, config: Dict[str, Any]):
        """
        OpenRouter is not used for object detection.
        
        We use HuggingFace for object detection as it's more specialized
        and cost-effective for this specific task.
        """
        raise NotImplementedError(
            "Object detection via OpenRouter is not implemented. "
            "Use HuggingFaceProviderFactory for object detection."
        )
    
    def create_multimodal_analyzer(self, config: Dict[str, Any]) -> MultiModalProvider:
        """
        Create OpenRouter multi-modal analyzer.
        
        Args:
            config: Model configuration dictionary
            
        Returns:
            OpenRouterMultiModalAnalyzer instance
        """
        # Add site info to config
        enhanced_config = {
            **config,
            "site_url": self.site_url,
            "site_name": self.site_name
        }
        
        return OpenRouterMultiModalAnalyzer(self.api_key, enhanced_config)
