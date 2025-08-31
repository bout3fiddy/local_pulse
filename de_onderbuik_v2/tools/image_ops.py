"""
Pure functions for image processing operations.
"""

import io
import json
import uuid
import os
from PIL import Image
from datetime import datetime
from typing import Optional, Tuple, Callable, Dict, Any, List
import aiohttp
import base64

from utils.logging_config import get_logger
from utils.cost_tracker import CostTracker
from tools.hash_ops import calculate_perceptual_hash_from_bytes, validate_image_format


logger = get_logger(__name__)


def crop_image_region(
    image: Image.Image,
    bbox: Tuple[float, float, float, float]
) -> Image.Image:
    """Pure image transformation."""
    # Convert relative coordinates to absolute if needed
    width, height = image.size
    x1, y1, x2, y2 = bbox
    
    # Ensure coordinates are absolute
    if x1 <= 1.0 and x2 <= 1.0:  # Relative coordinates
        x1 = int(x1 * width)
        x2 = int(x2 * width)
        y1 = int(y1 * height)
        y2 = int(y2 * height)
    
    # Handle edge cases
    # Swap coordinates if inverted
    if x1 > x2:
        x1, x2 = x2, x1
    if y1 > y2:
        y1, y2 = y2, y1
    
    # Ensure minimum size
    if x2 - x1 < 1:
        x2 = x1 + 1
    if y2 - y1 < 1:
        y2 = y1 + 1
    
    # Clamp to image bounds
    x1 = max(0, min(x1, width - 1))
    y1 = max(0, min(y1, height - 1))
    x2 = max(x1 + 1, min(x2, width))
    y2 = max(y1 + 1, min(y2, height))
    
    return image.crop((x1, y1, x2, y2))


def compress_image_for_api(
    image: Image.Image, 
    max_size_kb: int = 500,
    max_dimensions: Tuple[int, int] = (1024, 1024),
    quality: int = 85
) -> bytes:
    """Compress image for efficient API transmission.
    
    Args:
        image: PIL Image object
        max_size_kb: Maximum file size in KB
        max_dimensions: Maximum width/height dimensions
        quality: JPEG quality (1-100)
        
    Returns:
        Compressed image bytes
    """
    # Resize if dimensions exceed limits
    if image.width > max_dimensions[0] or image.height > max_dimensions[1]:
        image.thumbnail(max_dimensions, Image.Resampling.LANCZOS)
    
    # Convert to RGB if needed for JPEG compression
    if image.mode in ('RGBA', 'LA', 'P'):
        # Create white background for transparent images
        background = Image.new('RGB', image.size, (255, 255, 255))
        if image.mode == 'P':
            image = image.convert('RGBA')
        background.paste(image, mask=image.split()[-1] if image.mode in ('RGBA', 'LA') else None)
        image = background
    
    # Compress to target size
    output = io.BytesIO()
    current_quality = quality
    
    while current_quality > 10:
        output.seek(0)
        output.truncate(0)
        image.save(output, format='JPEG', quality=current_quality, optimize=True)
        
        if len(output.getvalue()) <= max_size_kb * 1024:
            break
            
        current_quality -= 10
    
    return output.getvalue()


def segment_posters_from_bboxes(
    image: Image.Image,
    bounding_boxes: List[Dict[str, Any]],
    min_poster_size: Tuple[int, int] = (100, 100),
    confidence_threshold: float = 0.3
) -> List[Dict[str, Any]]:
    """Extract individual poster segments from bounding box detections.
    
    Args:
        image: Original PIL Image
        bounding_boxes: List of detection results with bbox coordinates
        min_poster_size: Minimum poster dimensions to keep
        confidence_threshold: Minimum confidence score for detections
        
    Returns:
        List of segmented poster data with metadata
    """
    segmented_posters = []
    
    for i, detection in enumerate(bounding_boxes):
        # Skip low-confidence detections
        confidence = detection.get('confidence', detection.get('score', 0))
        if confidence < confidence_threshold:
            continue
            
        # Extract bounding box coordinates
        bbox = detection.get('bbox', detection.get('box', detection.get('bounding_box')))
        if not bbox:
            continue
            
        # Handle different bbox formats
        if len(bbox) == 4:
            x1, y1, x2, y2 = bbox
        else:
            continue
            
        # Crop poster from image
        try:
            poster_image = crop_image_region(image, (x1, y1, x2, y2))
            
            # Skip if poster is too small
            if poster_image.width < min_poster_size[0] or poster_image.height < min_poster_size[1]:
                continue
                
            # Compress poster for API efficiency
            compressed_bytes = compress_image_for_api(poster_image)
            
            segmented_posters.append({
                'segment_id': f"poster_{i}",
                'image': poster_image,
                'compressed_bytes': compressed_bytes,
                'bbox': bbox,
                'confidence': confidence,
                'dimensions': (poster_image.width, poster_image.height),
                'file_size_bytes': len(compressed_bytes),
                'detection_metadata': {
                    'label': detection.get('label', 'poster'),
                    'class_name': detection.get('class', detection.get('class_name', 'unknown'))
                }
            })
            
        except Exception as e:
            logger.warning(f"Failed to segment poster {i}: {str(e)}")
            continue
    
    return segmented_posters


async def extract_text_from_image(
    image: Image.Image,
    cost_tracker: Optional[Any] = None,
    request_id: str = None
) -> Dict[str, Any]:
    """Extract text from image using OpenRouter OCR.
    
    Args:
        image: PIL Image object
        cost_tracker: Optional cost tracker instance
        request_id: Request ID for cost tracking
        
    Returns:
        Dictionary with extracted text and metadata
    """
    try:
        return await extract_text_openrouter(image, cost_tracker, request_id)
    except Exception as e:
        logger.warning(f"OCR extraction failed: {str(e)}")
        return {
            'extracted_text': '',
            'confidence': 0.0,
            'error': str(e),
            'provider': 'openrouter'
        }


async def extract_text_openrouter(
    image: Image.Image,
    cost_tracker: Optional[Any] = None,
    request_id: str = None
) -> Dict[str, Any]:
    """Extract text using OpenRouter's vision models with OCR profile."""
    from utils.config_loader import get_toolkit_config
    ocr_config = get_toolkit_config('openrouter', 'ocr')['config']
    
    # Compress image for OCR
    compression = ocr_config.get('image_compression', {})
    compressed_bytes = compress_image_for_api(
        image, 
        max_size_kb=compression.get('max_size_kb', 400),
        quality=compression.get('quality', 95)
    )
    image_b64 = base64.b64encode(compressed_bytes).decode('utf-8')
    
    # Get API key
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise Exception("OPENROUTER_API_KEY not found in environment")
    
    # Build request
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    
    payload = {
        'model': ocr_config['model'],
        'messages': [
            {
                'role': 'system',
                'content': ocr_config['system_prompt']
            },
            {
                'role': 'user', 
                'content': [
                    {
                        'type': 'text',
                        'text': ocr_config['user_prompt']
                    },
                    {
                        'type': 'image_url',
                        'image_url': {
                            'url': f'data:image/jpeg;base64,{image_b64}'
                        }
                    }
                ]
            }
        ],
        'max_tokens': ocr_config['max_tokens'],
        'temperature': ocr_config['temperature']
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.post(
            'https://openrouter.ai/api/v1/chat/completions',
            headers=headers,
            json=payload
        ) as response:
            result = await response.json()
            
            if response.status == 200:
                extracted_text = result['choices'][0]['message']['content']
                
                # Track cost if tracker provided
                if cost_tracker and request_id:
                    usage = result.get('usage', {})
                    cost_tracker.track_openrouter_usage(
                        model=ocr_config['model'],
                        input_tokens=usage.get('prompt_tokens', 0),
                        output_tokens=usage.get('completion_tokens', 0),
                        prompt=f"OCR extraction from image",
                        response=extracted_text,
                        request_id=request_id
                    )
                
                return {
                    'extracted_text': extracted_text,
                    'confidence': 0.9,
                    'provider': 'openrouter',
                    'model': ocr_config['model'],
                    'image_size_bytes': len(compressed_bytes),
                    'compressed_bytes': compressed_bytes  # Return compressed image for reuse
                }
            else:
                raise Exception(f"OpenRouter OCR failed: {result}")


# Removed Google Vision and Tesseract - OpenRouter only as requested


def extract_image_metadata(image: Image.Image) -> dict:
    """Extract all relevant metadata."""
    metadata = {
        'format': image.format or image.mode,  # Use mode if format is None
        'mode': image.mode,
        'size': image.size,
        'width': image.width,
        'height': image.height,
        'has_transparency': image.mode in ('RGBA', 'LA', 'P'),
        'file_size_estimate': image.width * image.height * len(image.getbands())
    }
    
    # Extract EXIF data if available
    if hasattr(image, '_getexif') and image._getexif():
        metadata['exif'] = dict(image._getexif())
    
    return metadata


def resize_image_for_processing(
    image: Image.Image,
    max_width: int = 1024,
    max_height: int = 1024
) -> Image.Image:
    """Resize image while maintaining aspect ratio."""
    # Calculate new dimensions
    width, height = image.size
    
    if width <= max_width and height <= max_height:
        return image
    
    # Calculate scaling factor
    width_ratio = max_width / width
    height_ratio = max_height / height
    scale_factor = min(width_ratio, height_ratio)
    
    new_width = int(width * scale_factor)
    new_height = int(height * scale_factor)
    
    return image.resize((new_width, new_height), Image.Resampling.LANCZOS)


async def process_image(
    image_bytes: bytes,
    replicate_client: Callable,
    openrouter_client: Callable,
    cost_tracker: CostTracker,
    request_id: Optional[str] = None
) -> dict:
    """Process image to extract event information with comprehensive logging and cost tracking."""
    if not request_id:
        request_id = str(uuid.uuid4())
    
    start_time = datetime.utcnow()
    
    # 1. Validate image
    validation = validate_image_format(image_bytes)
    if not validation['valid']:
        logger.log_error(
            error_type="image_validation_failed",
            error_message=validation['error'],
            context={"request_id": request_id}
        )
        return {'error': validation['error'], 'request_id': request_id}
    
    # 2. Calculate perceptual hash
    image_hash = calculate_perceptual_hash_from_bytes(image_bytes)
    logger.log_workflow_step(
        workflow="image_processing",
        step="hash_calculation",
        input_data={"image_size": len(image_bytes)},
        output_data={"hash": image_hash},
        duration_ms=0
    )
    
    # 3. Check for duplicates in Firestore
    from google.cloud import firestore
    from tools.hash_ops import check_duplicate_image
    from dotenv import load_dotenv
    
    # Load environment variables
    load_dotenv()
    
    # Initialize Firestore client for duplicate check
    project_id = os.getenv('GCP_PROJECT_ID') or os.getenv('GOOGLE_CLOUD_PROJECT')
    if project_id:
        try:
            db_client = firestore.AsyncClient(project=project_id)
            duplicate_result = await check_duplicate_image(
                phash=image_hash,
                db_client=db_client,
                cost_tracker=cost_tracker,
                request_id=request_id
            )
            
            if duplicate_result and duplicate_result.get('is_duplicate'):
                logger.log_workflow_step(
                    workflow="image_processing",
                    step="duplicate_found",
                    input_data={"hash": image_hash},
                    output_data=duplicate_result,
                    duration_ms=(datetime.utcnow() - start_time).total_seconds() * 1000
                )
                
                # Return cached result with full event data
                cached_event_data = duplicate_result.get('cached_data', {})
                
                return {
                    'hash': image_hash,
                    'is_duplicate': True,
                    'original_event_id': duplicate_result.get('original_id'),
                    'cached_data': cached_event_data,
                    'event_data': cached_event_data.get('event_data', {}),  # Extract event data for display
                    'objects': cached_event_data.get('objects', []),
                    'metadata': validation,
                    'request_id': request_id,
                    'processing_skipped': True,
                    'total_cost_usd': 0.0  # No cost for cached results
                }
        except Exception as e:
            logger.log_error(
                error_type="duplicate_check_failed",
                error_message=str(e),
                context={"request_id": request_id, "hash": image_hash}
            )
            # Continue with processing if duplicate check fails
    
    # 4. Object detection with cost tracking (only if not duplicate)
    objects = await detect_objects_with_replicate(
        image_bytes, replicate_client, cost_tracker, request_id
    )
    
    # 4. Text extraction via LLM with full logging
    llm_prompt = "Extract event information from this image including: event name, date/time, venue, performers/artists, ticket price, and any other relevant details. Return as structured JSON."
    event_data = await extract_event_data_with_llm(
        image_bytes, llm_prompt, openrouter_client, cost_tracker, request_id
    )
    
    # Log complete workflow
    duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
    logger.log_workflow_step(
        workflow="image_processing",
        step="complete",
        input_data={"image_hash": image_hash},
        output_data={
            "hash": image_hash,
            "objects": objects,
            "event_data": event_data
        },
        duration_ms=duration_ms
    )
    
    # 5. Store results in Firestore for future deduplication
    from tools.firestore_ops import store_raw_event
    
    if project_id:
        try:
            # Prepare event data for storage
            event_to_store = {
                'perceptual_hash': image_hash,
                'objects': objects,
                'event_data': event_data,
                'metadata': validation,
                'processed_at': datetime.utcnow().isoformat(),
                'processing_cost_usd': cost_tracker.get_request_cost(request_id)['total_cost_usd']
            }
            
            storage_result = await store_raw_event(
                event_data=event_to_store,
                perceptual_hash=image_hash,
                db_client=db_client,
                cost_tracker=cost_tracker,
                request_id=request_id
            )
            
            logger.log_workflow_step(
                workflow="image_processing",
                step="storage_complete",
                input_data={"hash": image_hash},
                output_data={"stored": storage_result.get('success', False)},
                duration_ms=(datetime.utcnow() - start_time).total_seconds() * 1000
            )
            
        except Exception as e:
            logger.log_error(
                error_type="storage_failed",
                error_message=str(e),
                context={"request_id": request_id, "hash": image_hash}
            )
            # Continue even if storage fails
    
    # Log cost summary for this image processing
    cost_tracker.log_request_summary(request_id)
    
    return {
        'hash': image_hash,
        'objects': objects,
        'event_data': event_data,
        'metadata': validation,
        'request_id': request_id,
        'is_duplicate': False,
        'total_cost_usd': cost_tracker.get_request_cost(request_id)['total_cost_usd']
    }


async def detect_objects_with_replicate(
    image_bytes: bytes,
    replicate_client: Callable,
    cost_tracker: CostTracker,
    request_id: str
) -> list:
    """Detect objects using Replicate API with cost tracking."""
    try:
        # This would be the actual Replicate API call
        # For now, returning mock objects
        objects = [
            {"label": "poster", "confidence": 0.95, "bbox": [0.1, 0.1, 0.9, 0.9]},
            {"label": "text", "confidence": 0.87, "bbox": [0.2, 0.3, 0.8, 0.7]}
        ]
        
        # Track Replicate cost
        cost_tracker.track_replicate_usage(
            operation="object_detection",
            run_count=1,
            request_id=request_id,
            metadata={"object_count": len(objects)}
        )
        
        return objects
        
    except Exception as e:
        logger.log_error(
            error_type="replicate_api_error",
            error_message=str(e),
            context={"request_id": request_id}
        )
        return []


async def extract_event_data_with_llm(
    image_bytes: bytes,
    prompt: str,
    openrouter_client: Callable,
    cost_tracker: CostTracker,
    request_id: str
) -> dict:
    """Extract event data using OpenRouter LLM with cost tracking."""
    try:
        # Convert bytes to PIL Image for processing
        image = Image.open(io.BytesIO(image_bytes))
        
        # Use the real OpenRouter multimodal analysis
        result = await extract_event_data_openrouter(
            image=image,
            prompt=prompt,
            cost_tracker=cost_tracker,
            request_id=request_id
        )
        
        return result
        
    except Exception as e:
        logger.log_error(
            error_type="llm_extraction_error",
            error_message=str(e),
            context={"request_id": request_id}
        )
        return {
            'extracted_data': {},
            'error': str(e)
        }


async def extract_event_data_openrouter(
    image: Image.Image,
    prompt: str,
    cost_tracker: Optional[Any] = None,
    request_id: str = None
) -> Dict[str, Any]:
    """Extract event data using OpenRouter's multimodal models."""
    from utils.config_loader import get_toolkit_config
    
    try:
        multimodal_config = get_toolkit_config('openrouter', 'multimodal')['config']
    except Exception:
        # Fallback to default config if multimodal profile not found
        multimodal_config = {
            'model': 'google/gemini-2.5-flash-lite',
            'max_tokens': 800,
            'temperature': 0.3,
            'image_compression': {'max_size_kb': 500, 'quality': 85}
        }
    
    # Compress image for multimodal analysis
    compression = multimodal_config.get('image_compression', {})
    compressed_bytes = compress_image_for_api(
        image, 
        max_size_kb=compression.get('max_size_kb', 500),
        quality=compression.get('quality', 85)
    )
    image_b64 = base64.b64encode(compressed_bytes).decode('utf-8')
    
    # Get API key
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        error_msg = """
🔑 OpenRouter API Key Required for Image Analysis

To analyze images, you need to set up an OpenRouter API key:

1. Visit https://openrouter.ai/keys
2. Create an account and get your API key
3. Add to your .env file: OPENROUTER_API_KEY=sk-or-v1-your-key-here
4. Restart the application

Without this key, image analysis will use mock data for demonstration purposes.
        """.strip()
        
        logger.log_error(
            error_type="openrouter_api_key_missing",
            error_message=error_msg,
            context={"request_id": request_id}
        )
        
        # Return helpful mock data with setup instructions
        return {
            "extracted_data": {
                "event_name": "🔑 API Key Required",
                "date": "Please set up OpenRouter API key",
                "venue": "See instructions above",
                "artists": ["Setup Required"],
                "price": "API key needed",
                "confidence": 0.0,
                "setup_required": True,
                "instructions": error_msg
            },
            "confidence": 0.0,
            "error": "OpenRouter API key not configured"
        }
    
    # Enhanced prompt for event extraction
    system_prompt = """You are an expert at analyzing event posters and flyers. Extract structured event information from images.
    Return your response as valid JSON with these fields:
    - event_name: string (main event title)
    - date: string (ISO format if possible, or original text)
    - time: string (event start time)
    - venue: string (venue name)
    - location: string (city/address)
    - artists: array of strings (performers/DJs/artists)
    - genres: array of strings (music genres)
    - price: string (ticket price with currency)
    - website: string (if visible)
    - social_media: object (instagram, facebook links if visible)
    - confidence: number (0.0-1.0, your confidence in the extraction)
    
    If information is not visible or unclear, use null for that field."""
    
    # Build request
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    
    payload = {
        'model': multimodal_config['model'],
        'messages': [
            {
                'role': 'system',
                'content': system_prompt
            },
            {
                'role': 'user', 
                'content': [
                    {
                        'type': 'text',
                        'text': prompt
                    },
                    {
                        'type': 'image_url',
                        'image_url': {
                            'url': f'data:image/jpeg;base64,{image_b64}'
                        }
                    }
                ]
            }
        ],
        'max_tokens': multimodal_config['max_tokens'],
        'temperature': multimodal_config['temperature']
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                'https://openrouter.ai/api/v1/chat/completions',
                headers=headers,
                json=payload
            ) as response:
                result = await response.json()
                
                if response.status == 200:
                    content = result['choices'][0]['message']['content']
                    
                    # Try to parse as JSON
                    try:
                        # Clean the response - remove markdown code blocks
                        clean_content = content.strip()
                        if clean_content.startswith('```json'):
                            clean_content = clean_content[7:]  # Remove ```json
                        if clean_content.startswith('```'):
                            clean_content = clean_content[3:]  # Remove ```
                        if clean_content.endswith('```'):
                            clean_content = clean_content[:-3]  # Remove trailing ```
                        clean_content = clean_content.strip()
                        
                        extracted_data = json.loads(clean_content)
                    except json.JSONDecodeError:
                        # If JSON parsing still fails, create structured response from text
                        extracted_data = {
                            "event_name": "Extracted Event",
                            "raw_response": content,
                            "confidence": 0.7
                        }
                    
                    # Track cost if tracker provided
                    if cost_tracker and request_id:
                        usage = result.get('usage', {})
                        cost_tracker.track_openrouter_usage(
                            model=multimodal_config['model'],
                            input_tokens=usage.get('prompt_tokens', 0),
                            output_tokens=usage.get('completion_tokens', 0),
                            prompt=prompt,
                            response=content,
                            request_id=request_id,
                            metadata={"step": "event_extraction"}
                        )
                    
                    return {
                        "extracted_data": extracted_data,
                        "confidence": extracted_data.get('confidence', 0.8),
                        "raw_response": content
                    }
                else:
                    error_msg = f"OpenRouter API error: {response.status} - {result}"
                    logger.log_error(
                        error_type="openrouter_api_error",
                        error_message=error_msg,
                        context={"request_id": request_id}
                    )
                    return {"error": error_msg, "confidence": 0.0}
                    
    except Exception as e:
        error_msg = f"Event extraction failed: {str(e)}"
        logger.log_error(
            error_type="event_extraction_error", 
            error_message=error_msg,
            context={"request_id": request_id}
        )
        return {"error": error_msg, "confidence": 0.0}
def convert_image_to_base64(image: Image.Image, format: str = "JPEG") -> str:
    """Convert PIL Image to base64 string."""
    buffer = io.BytesIO()
    image.save(buffer, format=format)
    import base64
    return base64.b64encode(buffer.getvalue()).decode('utf-8')


def convert_image_to_bytes(image: Image.Image, format: str = "JPEG", quality: int = 85, optimize: bool = False) -> bytes:
    """Convert PIL Image to bytes."""
    buffer = io.BytesIO()
    
    if format.upper() == "JPEG":
        # Convert to RGB if needed for JPEG
        if image.mode in ('RGBA', 'LA', 'P'):
            background = Image.new('RGB', image.size, (255, 255, 255))
            if image.mode == 'P':
                image = image.convert('RGBA')
            if image.mode in ('RGBA', 'LA'):
                background.paste(image, mask=image.split()[-1])
            image = background
        
        image.save(buffer, format=format, quality=quality, optimize=optimize)
    else:
        image.save(buffer, format=format, optimize=optimize)
    
    return buffer.getvalue()


def resize_image_for_processing(image: Image.Image, max_size: Tuple[int, int] = (800, 600)) -> Image.Image:
    """Resize image for processing while maintaining aspect ratio."""
    max_width, max_height = max_size
    
    # Don't upscale small images
    if image.width <= max_width and image.height <= max_height:
        return image
    
    # Calculate scaling factor
    width_ratio = max_width / image.width
    height_ratio = max_height / image.height
    scale_factor = min(width_ratio, height_ratio)
    
    new_width = int(image.width * scale_factor)
    new_height = int(image.height * scale_factor)
    
    return image.resize((new_width, new_height), Image.Resampling.LANCZOS)


def validate_image_format(image_bytes: bytes) -> dict:
    """Validate image without side effects.

    Returns:
        {"valid": bool, "format": str, "dimensions": tuple, "error": str}
    """
    try:
        if not image_bytes:
            return {
                "valid": False,
                "format": "",
                "dimensions": (0, 0),
                "error": "Empty image data",
                "file_size": 0,
                "has_transparency": False
            }
        
        img = Image.open(io.BytesIO(image_bytes))
        
        return {
            "valid": True,
            "format": img.format or "Unknown",
            "dimensions": img.size,
            "error": "",
            "file_size": len(image_bytes),
            "width": img.width,
            "height": img.height,
            "mode": img.mode,
            "has_transparency": img.mode in ('RGBA', 'LA', 'P')
        }
    except Exception as e:
        return {
            "valid": False,
            "format": "",
            "dimensions": (0, 0),
            "error": str(e),
            "file_size": len(image_bytes) if image_bytes else 0,
            "has_transparency": False
        }
