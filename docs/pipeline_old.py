import os
import cv2
import numpy as np
import requests
import json
import base64
from typing import List, Dict, Any, Optional
from PIL import Image
import io
from langdetect import detect
import asyncio
from dotenv import load_dotenv

# Import monitoring and client modules
from core.monitoring import log_api_call
from services.replicate_client import initialize_replicate_client, get_replicate_client
from services.gemini_client import initialize_gemini_client, get_gemini_client

load_dotenv()

class EventPosterPipeline:
    """
    End-to-end AI pipeline for processing event posters from photographs.
    
    Steps:
    1. Poster Detection & Segmentation (YOLO)
    2. Perspective Correction (OpenCV)
    3. Text Recognition (TrOCR)
    4. Language Identification & Data Extraction (Gemini + langdetect)
    """
    
    def __init__(self):
        """Initialize the pipeline with API keys and model configurations."""
        self.google_api_key = os.getenv('GOOGLE_API_KEY')
        self.replicate_token = os.getenv('REPLICATE_API_TOKEN')
        self.huggingface_token = os.getenv('HUGGINGFACE_API_TOKEN')
        
        # Initialize API clients with monitoring
        if self.replicate_token:
            initialize_replicate_client(self.replicate_token)
        
        if self.google_api_key:
            initialize_gemini_client(self.google_api_key)
        
        # Model endpoints (can be configured for different hosting platforms)
        self.yolo_endpoint = "https://api.replicate.com/v1/predictions"
        self.trocr_endpoint = "https://api.replicate.com/v1/predictions"
        
        # YOLO model configuration
        self.yolo_model_id = "ultralytics/yolov9:6b31e1b9b25d29ebc1cc0d51f5d41131c0d26148e3e03b423d73f664b0e665003"
        
        # TrOCR model configuration
        self.trocr_model_id = "microsoft/trocr-base-handwritten:1c93a3e3bdc1a15b433d8340c0f3b0d6f2d0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0"
    
    async def process_image(self, image_path: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Process a single image through the complete pipeline.
        
        Args:
            image_path: Path to the input image file
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Dictionary containing extracted event information
        """
        try:
            # Step 1: Detect and segment posters
            print("Step 1: Detecting posters...")
            poster_images = await self._detect_posters(image_path, user_id)
            
            if not poster_images:
                return {"events": [], "error": "No posters detected in image"}
            
            events = []
            
            # Process each detected poster
            for i, poster_img in enumerate(poster_images):
                print(f"Processing poster {i+1}/{len(poster_images)}...")
                
                # Step 2: Perspective correction
                print("  Step 2: Correcting perspective...")
                corrected_img = self._correct_perspective(poster_img)
                
                # Step 3: OCR text extraction
                print("  Step 3: Extracting text...")
                text = await self._extract_text(corrected_img, user_id)
                
                if not text.strip():
                    print(f"  No text extracted from poster {i+1}")
                    continue
                
                # Step 4: Language identification and data extraction
                print("  Step 4: Extracting event data...")
                event_data = await self._extract_event_data(text, user_id)
                
                if event_data:
                    events.append(event_data)
            
            return {"events": events, "total_posters": len(poster_images)}
            
        except Exception as e:
            return {"events": [], "error": str(e)}
    
    async def _detect_posters(self, image_path: str, user_id: Optional[str] = None) -> List[np.ndarray]:
        """
        Step 1: Detect and segment individual posters using YOLO.
        
        Args:
            image_path: Path to the input image
            user_id: Optional user identifier for cost tracking
            
        Returns:
            List of cropped poster images as numpy arrays
        """
        try:
            # Read the image
            image = cv2.imread(image_path)
            if image is None:
                raise ValueError("Could not read image file")
            
            # Convert to base64 for API
            _, buffer = cv2.imencode('.jpg', image)
            image_base64 = base64.b64encode(buffer).decode('utf-8')
            
            # Use Replicate client with monitoring
            replicate_client = get_replicate_client()
            result = await replicate_client.predict_yolo(image_base64, user_id)
            
            if result['status'] != 'succeeded':
                raise Exception(f"YOLO prediction failed: {result['status']}")
            
            # Extract bounding boxes and crop posters
            poster_images = []
            results = result['output']
            
            for detection in results:
                if detection['class'] == 'poster' or detection['confidence'] > 0.5:
                    x1, y1, x2, y2 = detection['bbox']
                    x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
                    
                    # Ensure coordinates are within image bounds
                    x1 = max(0, x1)
                    y1 = max(0, y1)
                    x2 = min(image.shape[1], x2)
                    y2 = min(image.shape[0], y2)
                    
                    if x2 > x1 and y2 > y1:
                        poster_crop = image[y1:y2, x1:x2]
                        poster_images.append(poster_crop)
            
            return poster_images
            
        except Exception as e:
            print(f"Error in poster detection: {e}")
            # Fallback: return the entire image as a single poster
            image = cv2.imread(image_path)
            return [image] if image is not None else []
    
    def _correct_perspective(self, image: np.ndarray) -> np.ndarray:
        """
        Step 2: Correct perspective distortion using OpenCV.
        
        Args:
            image: Input poster image as numpy array
            
        Returns:
            Perspective-corrected image
        """
        try:
            # Convert to grayscale for edge detection
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Apply Gaussian blur to reduce noise
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            
            # Edge detection
            edges = cv2.Canny(blurred, 50, 150, apertureSize=3)
            
            # Find contours
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Find the largest contour (assumed to be the poster)
            if contours:
                largest_contour = max(contours, key=cv2.contourArea)
                
                # Approximate the contour to a polygon
                epsilon = 0.02 * cv2.arcLength(largest_contour, True)
                approx = cv2.approxPolyDP(largest_contour, epsilon, True)
                
                # If we have 4 points, we can do perspective correction
                if len(approx) == 4:
                    # Sort points to get consistent order
                    pts = approx.reshape(4, 2)
                    rect = np.zeros((4, 2), dtype="float32")
                    
                    # Top-left point will have the smallest sum
                    s = pts.sum(axis=1)
                    rect[0] = pts[np.argmin(s)]
                    rect[2] = pts[np.argmax(s)]
                    
                    # Top-right point will have the smallest difference
                    diff = np.diff(pts, axis=1)
                    rect[1] = pts[np.argmin(diff)]
                    rect[3] = pts[np.argmax(diff)]
                    
                    # Calculate width and height of the new image
                    widthA = np.sqrt(((rect[2][0] - rect[3][0]) ** 2) + ((rect[2][1] - rect[3][1]) ** 2))
                    widthB = np.sqrt(((rect[1][0] - rect[0][0]) ** 2) + ((rect[1][1] - rect[0][1]) ** 2))
                    maxWidth = max(int(widthA), int(widthB))
                    
                    heightA = np.sqrt(((rect[1][0] - rect[2][0]) ** 2) + ((rect[1][1] - rect[2][1]) ** 2))
                    heightB = np.sqrt(((rect[0][0] - rect[3][0]) ** 2) + ((rect[0][1] - rect[3][1]) ** 2))
                    maxHeight = max(int(heightA), int(heightB))
                    
                    # Define destination points
                    dst = np.array([
                        [0, 0],
                        [maxWidth - 1, 0],
                        [maxWidth - 1, maxHeight - 1],
                        [0, maxHeight - 1]
                    ], dtype="float32")
                    
                    # Calculate perspective transform matrix
                    M = cv2.getPerspectiveTransform(rect, dst)
                    
                    # Apply perspective transform
                    warped = cv2.warpPerspective(image, M, (maxWidth, maxHeight))
                    
                    return warped
            
            # If perspective correction fails, return original image
            return image
            
        except Exception as e:
            print(f"Error in perspective correction: {e}")
            return image
    
    async def _extract_text(self, image: np.ndarray, user_id: Optional[str] = None) -> str:
        """
        Step 3: Extract text from image using TrOCR.
        
        Args:
            image: Input image as numpy array
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Extracted text string
        """
        try:
            # Convert numpy array to base64
            _, buffer = cv2.imencode('.jpg', image)
            image_base64 = base64.b64encode(buffer).decode('utf-8')
            
            # Use Replicate client with monitoring
            replicate_client = get_replicate_client()
            result = await replicate_client.predict_trocr(image_base64, user_id)
            
            if result['status'] != 'succeeded':
                raise Exception(f"TrOCR prediction failed: {result['status']}")
            
            # Extract text from results
            text = result['output']
            return text if text else ""
            
        except Exception as e:
            print(f"Error in text extraction: {e}")
            return ""
    
    async def _extract_event_data(self, text: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Step 4: Identify language and extract structured event data.
        
        Args:
            text: Raw text extracted from poster
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Dictionary containing structured event data
        """
        try:
            # Language identification
            try:
                language = detect(text)
            except:
                language = "en"  # Default to English
            
            # Use Gemini client with monitoring
            gemini_client = get_gemini_client()
            event_data = await gemini_client.extract_event_data(text, language, user_id)
            
            return event_data
            
        except Exception as e:
            print(f"Error in event data extraction: {e}")
            return None