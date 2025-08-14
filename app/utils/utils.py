import cv2
import numpy as np
from PIL import Image
import io
import base64
from typing import Tuple, Optional, List
import os
from config import Config

def validate_image_file(file_path: str) -> bool:
    """
    Validate if the file is a supported image format.
    
    Args:
        file_path: Path to the image file
        
    Returns:
        True if valid, False otherwise
    """
    try:
        # Check file extension
        _, ext = os.path.splitext(file_path.lower())
        if ext not in Config.SUPPORTED_FORMATS:
            return False
        
        # Check if file exists and is readable
        if not os.path.exists(file_path):
            return False
        
        # Try to open with PIL to validate image format
        with Image.open(file_path) as img:
            img.verify()
        
        return True
        
    except Exception:
        return False

def resize_image_if_needed(image: np.ndarray, max_size: int = None) -> np.ndarray:
    """
    Resize image if it exceeds maximum dimensions.
    
    Args:
        image: Input image as numpy array
        max_size: Maximum dimension size
        
    Returns:
        Resized image if needed, original otherwise
    """
    if max_size is None:
        max_size = Config.MAX_IMAGE_SIZE
    
    height, width = image.shape[:2]
    
    if max(height, width) <= max_size:
        return image
    
    # Calculate new dimensions
    if height > width:
        new_height = max_size
        new_width = int(width * max_size / height)
    else:
        new_width = max_size
        new_height = int(height * max_size / width)
    
    # Resize image
    resized = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
    return resized

def image_to_base64(image: np.ndarray, format: str = 'JPEG') -> str:
    """
    Convert numpy array image to base64 string.
    
    Args:
        image: Input image as numpy array
        format: Image format (JPEG, PNG, etc.)
        
    Returns:
        Base64 encoded image string
    """
    # Convert BGR to RGB if needed
    if len(image.shape) == 3 and image.shape[2] == 3:
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    else:
        image_rgb = image
    
    # Convert to PIL Image
    pil_image = Image.fromarray(image_rgb)
    
    # Convert to base64
    buffer = io.BytesIO()
    pil_image.save(buffer, format=format)
    img_str = base64.b64encode(buffer.getvalue()).decode('utf-8')
    
    return f"data:image/{format.lower()};base64,{img_str}"

def base64_to_image(base64_str: str) -> np.ndarray:
    """
    Convert base64 string to numpy array image.
    
    Args:
        base64_str: Base64 encoded image string
        
    Returns:
        Image as numpy array
    """
    # Remove data URL prefix if present
    if base64_str.startswith('data:image/'):
        base64_str = base64_str.split(',')[1]
    
    # Decode base64
    img_data = base64.b64decode(base64_str)
    
    # Convert to numpy array
    nparr = np.frombuffer(img_data, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    
    return image

def enhance_image_for_ocr(image: np.ndarray) -> np.ndarray:
    """
    Apply image enhancement techniques to improve OCR accuracy.
    
    Args:
        image: Input image as numpy array
        
    Returns:
        Enhanced image
    """
    # Convert to grayscale
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()
    
    # Apply Gaussian blur to reduce noise
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    
    # Apply adaptive thresholding
    thresh = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )
    
    # Apply morphological operations to clean up text
    kernel = np.ones((1, 1), np.uint8)
    cleaned = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
    
    return cleaned

def find_poster_contours(image: np.ndarray) -> List[np.ndarray]:
    """
    Find potential poster contours in the image.
    
    Args:
        image: Input image as numpy array
        
    Returns:
        List of contour arrays
    """
    # Convert to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    
    # Apply Gaussian blur
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    
    # Edge detection
    edges = cv2.Canny(blurred, 50, 150, apertureSize=3)
    
    # Find contours
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # Filter contours by area and aspect ratio
    filtered_contours = []
    min_area = 1000  # Minimum contour area
    
    for contour in contours:
        area = cv2.contourArea(contour)
        if area > min_area:
            # Get bounding rectangle
            x, y, w, h = cv2.boundingRect(contour)
            aspect_ratio = w / h if h > 0 else 0
            
            # Filter by aspect ratio (posters are typically rectangular)
            if 0.5 <= aspect_ratio <= 2.0:
                filtered_contours.append(contour)
    
    return filtered_contours

def calculate_image_quality_score(image: np.ndarray) -> float:
    """
    Calculate a quality score for the image (0-1).
    
    Args:
        image: Input image as numpy array
        
    Returns:
        Quality score between 0 and 1
    """
    try:
        # Convert to grayscale if needed
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image
        
        # Calculate Laplacian variance (sharpness)
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        
        # Normalize to 0-1 range (typical values are 0-1000)
        sharpness_score = min(laplacian_var / 1000.0, 1.0)
        
        # Calculate contrast
        contrast = gray.std()
        contrast_score = min(contrast / 100.0, 1.0)
        
        # Calculate brightness
        brightness = gray.mean()
        brightness_score = 1.0 - abs(brightness - 128) / 128.0
        
        # Combined score
        quality_score = (sharpness_score + contrast_score + brightness_score) / 3.0
        
        return max(0.0, min(1.0, quality_score))
        
    except Exception:
        return 0.5  # Default score

def extract_text_regions(image: np.ndarray) -> List[Tuple[int, int, int, int]]:
    """
    Extract potential text regions from the image.
    
    Args:
        image: Input image as numpy array
        
    Returns:
        List of (x, y, width, height) tuples for text regions
    """
    # Convert to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    
    # Apply MSER (Maximally Stable Extremal Regions)
    mser = cv2.MSER_create()
    regions, _ = mser.detectRegions(gray)
    
    # Convert regions to bounding boxes
    text_regions = []
    for region in regions:
        x, y, w, h = cv2.boundingRect(region)
        
        # Filter by size (text regions should be reasonable size)
        if 20 <= w <= 500 and 10 <= h <= 100:
            text_regions.append((x, y, w, h))
    
    return text_regions

def create_debug_image(image: np.ndarray, detections: List[Dict] = None) -> np.ndarray:
    """
    Create a debug image with detection overlays.
    
    Args:
        image: Original image
        detections: List of detection dictionaries with bbox coordinates
        
    Returns:
        Debug image with overlays
    """
    debug_img = image.copy()
    
    if detections:
        for detection in detections:
            if 'bbox' in detection:
                x1, y1, x2, y2 = detection['bbox']
                x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
                
                # Draw bounding box
                cv2.rectangle(debug_img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                
                # Add confidence score
                if 'confidence' in detection:
                    conf = detection['confidence']
                    cv2.putText(debug_img, f"{conf:.2f}", (x1, y1-10),
                              cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
    
    return debug_img