"""
Centralized LLM client for OpenRouter API calls.

This module provides a reusable client for making LLM API calls,
handling configuration, error handling, and retry logic in one place.
"""

import json
import logging
from typing import Optional, Dict, Any, List
import aiohttp
from tenacity import retry, stop_after_attempt, wait_exponential

from ...app.core.config import settings
from ...utils.logger import get_logger
from ..utils import extract_json_from_string

logger = get_logger()


class LLMClient:
    """Centralized client for LLM API interactions."""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: str = "https://openrouter.ai/api/v1"
    ):
        """
        Initialize the LLM client.
        
        Args:
            api_key: OpenRouter API key (defaults to settings)
            model: Default model to use (can be overridden per call)
            base_url: API base URL
        """
        self.api_key = api_key or settings.OPENROUTER_API_KEY
        if not self.api_key:
            raise ValueError("OpenRouter API key is required")
        
        self.default_model = model or settings.get("LLM_DEFAULT_MODEL", "google/gemini-2.5-flash-lite")
        self.base_url = base_url
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        """Async context manager entry."""
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.close()
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    async def complete(
        self,
        prompt: str,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 500,
        json_mode: bool = False,
        system_prompt: Optional[str] = None
    ) -> Optional[str]:
        """
        Make a completion request to the LLM.
        
        Args:
            prompt: User prompt
            model: Model to use (overrides default)
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            json_mode: Whether to enforce JSON output
            system_prompt: Optional system prompt
            
        Returns:
            Generated text or None if failed
        """
        if not self.session:
            # Create session if not using context manager
            self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": model or self.default_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        
        try:
            async with self.session.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    content = result["choices"][0]["message"]["content"]
                    logger.debug(f"LLM response received: {len(content)} chars")
                    return content.strip()
                else:
                    error_text = await response.text()
                    logger.error(f"LLM API error ({response.status}): {error_text}")
                    return None
                    
        except Exception as e:
            logger.error(f"Error calling LLM API: {e}")
            return None
    
    async def complete_json(
        self,
        prompt: str,
        model: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 1000
    ) -> Optional[Dict[str, Any]]:
        """
        Make a completion request expecting JSON output.
        
        Args:
            prompt: User prompt (should request JSON output)
            model: Model to use (overrides default)
            temperature: Sampling temperature (lower for consistency)
            max_tokens: Maximum tokens to generate
            
        Returns:
            Parsed JSON dictionary or None if failed
        """
        response = await self.complete(
            prompt=prompt,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True
        )
        
        if response:
            return extract_json_from_string(response)
        return None
    
    async def batch_complete(
        self,
        prompts: List[str],
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 500
    ) -> List[Optional[str]]:
        """
        Make multiple completion requests in parallel.
        
        Args:
            prompts: List of prompts to process
            model: Model to use for all requests
            temperature: Sampling temperature
            max_tokens: Maximum tokens per response
            
        Returns:
            List of responses (None for failed requests)
        """
        import asyncio
        
        tasks = [
            self.complete(prompt, model, temperature, max_tokens)
            for prompt in prompts
        ]
        
        return await asyncio.gather(*tasks, return_exceptions=True)
    
    async def close(self):
        """Close the HTTP session."""
        if self.session:
            await self.session.close()
            self.session = None


# Global client instance
_global_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """
    Get or create the global LLM client instance.
    
    Returns:
        LLMClient instance
    """
    global _global_client
    if _global_client is None:
        _global_client = LLMClient()
    return _global_client


async def quick_complete(
    prompt: str,
    model: Optional[str] = None,
    temperature: float = 0.3,
    json_mode: bool = False
) -> Optional[str]:
    """
    Quick helper for one-off LLM completions.
    
    Args:
        prompt: User prompt
        model: Optional model override
        temperature: Sampling temperature
        json_mode: Whether to enforce JSON output
        
    Returns:
        Generated text or None
    """
    async with LLMClient() as client:
        return await client.complete(
            prompt=prompt,
            model=model,
            temperature=temperature,
            json_mode=json_mode
        )
