"""
Replicate API client for object detection services.

This module provides a dedicated client for interacting with Replicate's
object detection models, specifically for poster detection in images.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
import traceback
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Any, List, Optional, Generator
from concurrent.futures import ThreadPoolExecutor

try:
    import replicate
    import aiofiles
except ImportError:
    replicate = None
    aiofiles = None

from PIL import Image
from .parsers import ParserFactory
from de_onderbuik.utils.cost_tracker import cost_tracker

logger = get_logger(__name__)


# Configuration constants
DEFAULT_MAX_WORKERS = 4
FALLBACK_WIDTH = 800
FALLBACK_HEIGHT = 600
DEFAULT_MAX_RETRIES = 3


@contextmanager
def replicate_api_context(api_key: str) -> Generator[None, None, None]:
    """Context manager for safely setting/restoring Replicate API token."""
    old_token = os.environ.get('REPLICATE_API_TOKEN')
    os.environ['REPLICATE_API_TOKEN'] = api_key
    try:
        yield
    finally:
        if old_token is None:
            os.environ.pop('REPLICATE_API_TOKEN', None)
        else:
            os.environ['REPLICATE_API_TOKEN'] = old_token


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

        Raises:
            ImportError: If required packages are not installed
            ValueError: If api_key is empty or model is unsupported
        """
        if replicate is None:
            raise ImportError("replicate package is required for ReplicateClient")
        if aiofiles is None:
            raise ImportError("aiofiles package is required for async file operations")

        # Input validation
        if not api_key or not api_key.strip():
            raise ValueError("API key cannot be empty")

        self.api_key = api_key.strip()
        self.executor = executor or ThreadPoolExecutor(max_workers=DEFAULT_MAX_WORKERS)

        # Model configurations
        self.model_configs = {
            'grounding-dino': {
                'model_id': 'adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa',
                'query': 'page',  # Use 'query' as per API spec
                'box_threshold': 0.4,
                'text_threshold': 0.25
            }
        }

        # Validate and set model
        if model not in self.model_configs:
            raise ValueError(f"Unsupported model: {model}. Supported models: {list(self.model_configs.keys())}")
        self.model = model

    async def detect_posters(self, image_path: str, max_retries: int = DEFAULT_MAX_RETRIES) -> List[Dict[str, Any]]:
        """
        Detect posters in an image using Replicate API.

        Args:
            image_path: Path to the image file
            max_retries: Maximum number of retry attempts

        Returns:
            List of detected poster regions with bounding boxes and confidence scores

        Raises:
            FileNotFoundError: If image file doesn't exist
            ValueError: If image path is invalid
        """
        # Input validation
        if not image_path or not image_path.strip():
            raise ValueError("Image path cannot be empty")

        image_file_path = Path(image_path).resolve()
        if not image_file_path.exists():
            raise FileNotFoundError(f"Image file not found: {image_file_path}")
        if not image_file_path.is_file():
            raise ValueError(f"Path is not a file: {image_file_path}")

        # Convert back to string for backward compatibility
        validated_image_path = str(image_file_path)
        if not self.api_key:
            logger.warning("No Replicate API key configured, using fallback detection")
            return self._fallback_detection(validated_image_path)

        config = self.model_configs.get(self.model)
        if not config:
            logger.error(f"Unknown model: {self.model}")
            return self._fallback_detection(validated_image_path)

        for attempt in range(max_retries):
            try:
                logger.info(f"🔍 Calling Replicate {self.model} (attempt {attempt + 1}/{max_retries})")

                # Use context manager to safely handle API token and file resources
                loop = asyncio.get_event_loop()

                # Read and convert image to base64 data URI
                async with aiofiles.open(validated_image_path, 'rb') as image_file:
                    image_data = await image_file.read()
                
                import base64
                
                # Get the image format for the data URI  
                image_path = Path(validated_image_path)
                image_extension = image_path.suffix.lower()
                mime_type = {
                    '.jpg': 'image/jpeg',
                    '.jpeg': 'image/jpeg', 
                    '.png': 'image/png',
                    '.gif': 'image/gif',
                    '.webp': 'image/webp'
                }.get(image_extension, 'image/jpeg')
                
                # Create base64 data URI
                base64_data = base64.b64encode(image_data).decode('utf-8')
                data_uri = f"data:{mime_type};base64,{base64_data}"
                
                with replicate_api_context(self.api_key):
                    logger.debug(f"🔧 Making Replicate API call with config: {config}")
                    logger.debug(f"🔧 Image data URI length: {len(data_uri)} characters")
                    
                    # Pass base64 data URI to Replicate
                    output = await loop.run_in_executor(
                        self.executor,
                        lambda: replicate.run(
                            config['model_id'],
                            input={
                                "image": data_uri,  # Pass base64 data URI
                                "query": config['query'],  # Use 'query' as per API spec
                                "box_threshold": config['box_threshold'],
                                "text_threshold": config['text_threshold']
                            }
                        )
                    )
                    logger.debug(f"🔧 Replicate raw output type: {type(output)}")
                    logger.debug(f"🔧 Replicate raw output preview: {str(output)[:200]}...")

                # Parse detection results using appropriate parser
                try:
                    logger.debug(f"🔧 Getting parser for model: {self.model}")
                    parser = ParserFactory.get_parser(self.model)
                    logger.debug(f"🔧 Parsing output with parser: {parser}")
                    regions = parser.parse(output, self.model)
                    logger.debug(f"🔧 Parsed regions: {regions}")
                except ValueError as e:
                    logger.error(f"No parser available for model {self.model}: {e}")
                    return self._fallback_detection(validated_image_path)
                except Exception as e:
                    logger.error(f"Error parsing Replicate output: {e}")
                    logger.debug(f"🔧 Full traceback: {traceback.format_exc()}")
                    return self._fallback_detection(validated_image_path)

                # If no posters detected, use full image
                if not regions:
                    logger.info("No posters detected, using full image")
                    regions = self._fallback_detection(validated_image_path)

                # Track cost for this API call
                cost_tracker.track_replicate_usage(
                    operation='grounding_dino',
                    run_count=1,
                    metadata={
                        'model': self.model,
                        'image_path': str(Path(validated_image_path).name),
                        'regions_detected': len(regions),
                        'attempt': attempt + 1
                    }
                )
                
                logger.info(f"✅ Detected {len(regions)} poster regions")
                return regions

            except (FileNotFoundError, OSError) as e:
                logger.error(f"File access error on attempt {attempt + 1}: {e}")
                return self._fallback_detection(validated_image_path)
            except (ImportError, AttributeError) as e:
                logger.error(f"Replicate API error on attempt {attempt + 1}: {e}")
                if attempt == max_retries - 1:
                    logger.error("All detection attempts failed, using fallback")
                    return self._fallback_detection(validated_image_path)
                await asyncio.sleep(2 ** attempt)
            except Exception as e:
                logger.warning(f"Unexpected error on attempt {attempt + 1}: {e}")
                # Log more details about the error
                if "JSON serializable" in str(e):
                    logger.debug(f"JSON serialization error - this suggests the API call was made but response handling failed")
                logger.error(f"Full traceback: {traceback.format_exc()}")
                
                if attempt == max_retries - 1:
                    logger.error("All detection attempts failed, using fallback")
                    return self._fallback_detection(validated_image_path)

                # Wait before retry with exponential backoff
                await asyncio.sleep(2 ** attempt)

        return self._fallback_detection(validated_image_path)

    def _fallback_detection(self, image_path: str) -> List[Dict[str, Any]]:
        """
        Fallback detection that returns the full image as a single region.

        Args:
            image_path: Path to the image file

        Returns:
            List with single region covering the full image
        """
        try:
            with Image.open(image_path) as image:
                width, height = image.size

                return [{
                    'bbox': [0, 0, width, height],
                    'confidence': 1.0,
                    'label': 'full_image',
                    'fallback': True
                }]

        except (FileNotFoundError, OSError) as e:
            logger.error(f"File access error in fallback detection: {e}")
            # Return a default region if we can't access the image file
            return [{
                'bbox': [0, 0, FALLBACK_WIDTH, FALLBACK_HEIGHT],
                'confidence': 1.0,
                'label': 'default',
                'fallback': True,
                'error': str(e)
            }]
        except Exception as e:
            logger.error(f"Unexpected error in fallback detection: {e}")
            # Return a default region for any other errors
            return [{
                'bbox': [0, 0, FALLBACK_WIDTH, FALLBACK_HEIGHT],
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
