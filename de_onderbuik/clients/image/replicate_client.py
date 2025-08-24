"""
Replicate API client for object detection services.

This module provides a dedicated client for interacting with Replicate's
object detection models, specifically for poster detection in images.
"""

import asyncio
import logging
import os
from typing import Dict, Any, List, Optional
from concurrent.futures import ThreadPoolExecutor

try:
    import replicate
    import aiofiles
except ImportError:
    replicate = None
    aiofiles = None

from PIL import Image
from .parsers import ParserFactory

logger = logging.getLogger(__name__)


class ReplicateClient:
    """
    Client for Replicate object detection API.
    
    Handles poster detection using Grounding DINO or other object detection models
    available on the Replicate platform.
    """
    
    def __init__(self, api_key: str, model: str = "grounding-dino", executor: Optional[ThreadPoolExecutor] = None):
        """
        Initialize the Replicate client.
        
        Args:
            api_key: Replicate API key
            model: Model identifier to use for detection
            executor: Optional ThreadPoolExecutor for blocking operations
        """
        if replicate is None:
            raise ImportError("replicate package is required for ReplicateClient")
        if aiofiles is None:
            raise ImportError("aiofiles package is required for async file operations")
        
        self.api_key = api_key
        self.model = model
        self.executor = executor or ThreadPoolExecutor(max_workers=4)
        
        # Model configurations
        self.model_configs = {
            'grounding-dino': {
                'model_id': 'idea-research/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589d7c9d1e7e4b0c8f3e4b7',
                'prompt': 'poster, event poster, concert poster, flyer',
                'box_threshold': 0.3,
                'text_threshold': 0.25
            }
        }
    
    async def detect_posters(self, image_path: str, max_retries: int = 3) -> List[Dict[str, Any]]:
        """
        Detect posters in an image using Replicate API.
        
        Args:
            image_path: Path to the image file
            max_retries: Maximum number of retry attempts
            
        Returns:
            List of detected poster regions with bounding boxes and confidence scores
        """
        if not self.api_key:
            logger.warning("No Replicate API key configured, using fallback detection")
            return self._fallback_detection(image_path)
        
        config = self.model_configs.get(self.model)
        if not config:
            logger.error(f"Unknown model: {self.model}")
            return self._fallback_detection(image_path)
        
        for attempt in range(max_retries):
            try:
                logger.info(f"🔍 Calling Replicate {self.model} (attempt {attempt + 1}/{max_retries})")
                
                # Use async file I/O and run blocking replicate call in executor
                async with aiofiles.open(image_path, 'rb') as image_file:
                    image_data = await image_file.read()
                    
                    # Run the blocking replicate.run call in a thread pool
                    loop = asyncio.get_event_loop()
                    output = await loop.run_in_executor(
                        self.executor,
                        lambda: replicate.run(
                            config['model_id'],
                            input={
                                "image": image_data,
                                "prompt": config['prompt'],
                                "box_threshold": config['box_threshold'],
                                "text_threshold": config['text_threshold']
                            }
                        )
                    )
                
                # Parse detection results using appropriate parser
                try:
                    parser = ParserFactory.get_parser(self.model)
                    regions = parser.parse(output, self.model)
                except ValueError as e:
                    logger.error(f"No parser available for model {self.model}: {e}")
                    return self._fallback_detection(image_path)
                
                # If no posters detected, use full image
                if not regions:
                    logger.info("No posters detected, using full image")
                    regions = self._fallback_detection(image_path)
                
                logger.info(f"✅ Detected {len(regions)} poster regions")
                return regions
                
            except Exception as e:
                logger.warning(f"Detection API attempt {attempt + 1} failed: {e}")
                if attempt == max_retries - 1:
                    logger.error("All detection attempts failed, using fallback")
                    return self._fallback_detection(image_path)
                
                # Wait before retry with exponential backoff
                await asyncio.sleep(2 ** attempt)
        
        return self._fallback_detection(image_path)
    

    
    def _fallback_detection(self, image_path: str) -> List[Dict[str, Any]]:
        """
        Fallback detection that returns the full image as a single region.
        
        Args:
            image_path: Path to the image file
            
        Returns:
            List with single region covering the full image
        """
        try:
            image = Image.open(image_path)
            width, height = image.size
            
            return [{
                'bbox': [0, 0, width, height],
                'confidence': 1.0,
                'label': 'full_image',
                'fallback': True
            }]
            
        except Exception as e:
            logger.error(f"Error in fallback detection: {e}")
            # Return a default region if we can't even open the image
            return [{
                'bbox': [0, 0, 800, 600],
                'confidence': 1.0,
                'label': 'default',
                'fallback': True,
                'error': str(e)
            }]
    
    def get_supported_models(self) -> List[str]:
        """
        Get list of supported detection models.
        
        Returns:
            List of model identifiers
        """
        # Return intersection of configured models and available parsers
        configured_models = set(self.model_configs.keys())
        parser_models = set(ParserFactory.get_supported_models())
        return list(configured_models.intersection(parser_models))
    
    def set_model(self, model: str) -> bool:
        """
        Set the detection model to use.
        
        Args:
            model: Model identifier
            
        Returns:
            True if model is supported, False otherwise
        """
        if model in self.model_configs:
            self.model = model
            logger.info(f"✅ Set detection model to: {model}")
            return True
        else:
            logger.error(f"❌ Unsupported model: {model}")
            return False
