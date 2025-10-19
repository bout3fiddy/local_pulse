"""
QR Code Decoder - Primary QReader with LLM Fallback

Purpose:
    Robust QR code decoding using QReader (fast, free, accurate) 
    with LLM vision fallback for edge cases.
    
Design:
    1. Try QReader first (YOLOv8 + pyzbar) - fast and accurate
    2. Fall back to LLM vision if QReader fails
    3. Return decoded URL or None
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# Set library path for pyzbar to find libzbar
os.environ['DYLD_FALLBACK_LIBRARY_PATH'] = '/opt/homebrew/lib'


def decode_qr_with_qreader(image_path: str) -> Optional[str]:
    """
    Decode QR code using QReader (YOLOv8 + pyzbar).
    
    @param image_path: Path to image file
    @type image_path: str
    @return: Decoded URL or None
    @rtype: Optional[str]
    """
    try:
        from qreader import QReader
        import cv2
        
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            logger.warning(f"Could not load image: {image_path}")
            return None
        
        # Decode QR code
        qreader = QReader()
        result = qreader.detect_and_decode(image=image)
        
        if result and result[0]:
            url = result[0]
            logger.info(f"✅ QReader decoded QR: {url}")
            return url
        
        logger.debug("QReader found no QR codes")
        return None
        
    except ImportError as e:
        logger.warning(f"QReader not available: {e}")
        return None
    except Exception as e:
        logger.warning(f"QReader failed: {e}")
        return None


async def decode_qr_with_llm(
    image_path: str,
    api_key: str,
    model: str = None
) -> Optional[str]:
    """
    Decode QR code using LLM vision (fallback method).
    Uses the same vision model as configured in MULTIMODAL_MODEL env var.
    
    @param image_path: Path to image file
    @type image_path: str
    @param api_key: OpenRouter API key
    @type api_key: str
    @param model: Vision model to use (defaults to MULTIMODAL_MODEL env var)
    @type model: Optional[str]
    @return: Decoded URL or None
    @rtype: Optional[str]
    """
    # Use configured vision model if not specified
    if model is None:
        model = os.getenv('MULTIMODAL_MODEL', 'google/gemini-2.5-flash-lite-preview-09-2025')
    try:
        import base64
        import aiohttp
        import re
        
        # Read and encode image
        with open(image_path, 'rb') as f:
            image_data = base64.b64encode(f.read()).decode('utf-8')
        
        prompt = """Look at this image carefully and find the QR code. 
Decode the QR code and extract the exact URL it contains.

IMPORTANT: Read the QR code pattern to decode the URL accurately.
Return ONLY the URL, nothing else."""

        logger.info(f"🔍 Attempting QR decode with LLM: {model}")
        
        # Make async API call
        async with aiohttp.ClientSession() as session:
            headers = {
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json'
            }
            
            payload = {
                'model': model,
                'messages': [{
                    'role': 'user',
                    'content': [
                        {'type': 'text', 'text': prompt},
                        {
                            'type': 'image_url',
                            'image_url': {'url': f'data:image/jpeg;base64,{image_data}'}
                        }
                    ]
                }],
                'max_tokens': 100,
                'temperature': 0.1
            }
            
            async with session.post(
                'https://openrouter.ai/api/v1/chat/completions',
                headers=headers,
                json=payload
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    content = data['choices'][0]['message']['content'].strip()
                    
                    # Extract URL
                    if content and ('http://' in content or 'https://' in content):
                        url_match = re.search(r'https?://[^\s]+', content)
                        if url_match:
                            url = url_match.group(0).rstrip('.,;:)')
                            logger.info(f"✅ LLM decoded QR: {url}")
                            return url
        
        logger.warning(f"⚠️ LLM could not decode QR code")
        return None
        
    except Exception as e:
        logger.warning(f"LLM QR decode failed: {e}")
        return None


async def decode_qr_code(
    image_path: str,
    api_key: Optional[str] = None,
    vision_model: Optional[str] = None
) -> Optional[str]:
    """
    Decode QR code using best available method.
    
    Strategy:
    1. Try QReader first (fast, free, accurate)
    2. Fall back to LLM vision if QReader fails (uses configured MULTIMODAL_MODEL)
    
    @param image_path: Path to image file
    @type image_path: str
    @param api_key: OpenRouter API key for LLM fallback
    @type api_key: Optional[str]
    @param vision_model: Vision model for fallback (uses MULTIMODAL_MODEL env var if None)
    @type vision_model: Optional[str]
    @return: Decoded URL or None
    @rtype: Optional[str]
    """
    # Try QReader first
    logger.info("🔍 Attempting QR decode with QReader...")
    url = decode_qr_with_qreader(image_path)
    
    if url:
        return url
    
    # Fall back to LLM if QReader failed and API key available
    if api_key:
        logger.info("🔄 QReader failed, falling back to LLM vision...")
        url = await decode_qr_with_llm(image_path, api_key, vision_model)
        return url
    
    logger.warning("⚠️ No QR code could be decoded")
    return None

