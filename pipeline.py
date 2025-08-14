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
import google.generativeai as genai
from dotenv import load_dotenv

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
        
        # Initialize Google Gemini
        if self.google_api_key:
            genai.configure(api_key=self.google_api_key)
            self.gemini_model = genai.GenerativeModel('gemini-2.0-flash-exp')
        
        # Model endpoints (can be configured for different hosting platforms)
        self.yolo_endpoint = "https://api.replicate.com/v1/predictions"
        self.trocr_endpoint = "https://api.replicate.com/v1/predictions"
        
        # YOLO model configuration
        self.yolo_model_id = "ultralytics/yolov9:6b31e1b9b25d29ebc1cc0d51f5d41131c0d26148e3e03b423d73f664b0e665003"
        
        # TrOCR model configuration
        self.trocr_model_id = "microsoft/trocr-base-handwritten:1c93a3e3bdc1a15b433d8340c0f3b0d6f2d0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0"
    
    def process_image(self, image_path: str) -> Dict[str, Any]:
        """
        Process a single image through the complete pipeline.
        
        Args:
            image_path: Path to the input image file
            
        Returns:
            Dictionary containing extracted event information
        """
        try:
            # Step 1: Detect and segment posters
            print("Step 1: Detecting posters...")
            poster_images = self._detect_posters(image_path)
            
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
                text = self._extract_text(corrected_img)
                
                if not text.strip():
                    print(f"  No text extracted from poster {i+1}")
                    continue
                
                # Step 4: Language identification and data extraction
                print("  Step 4: Extracting event data...")
                event_data = self._extract_event_data(text)
                
                if event_data:
                    events.append(event_data)
            
            return {"events": events, "total_posters": len(poster_images)}
            
        except Exception as e:
            return {"events": [], "error": str(e)}
    
    def _detect_posters(self, image_path: str) -> List[np.ndarray]:
        """
        Step 1: Detect and segment individual posters using YOLO.
        
        Args:
            image_path: Path to the input image
            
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
            
            # Call YOLO API for poster detection
            payload = {
                "version": self.yolo_model_id,
                "input": {
                    "image": f"data:image/jpeg;base64,{image_base64}",
                    "conf": 0.25,  # Confidence threshold
                    "iou": 0.45,   # NMS IoU threshold
                    "classes": None  # Detect all classes
                }
            }
            
            headers = {
                "Authorization": f"Token {self.replicate_token}",
                "Content-Type": "application/json"
            }
            
            # Make prediction request
            response = requests.post(self.yolo_endpoint, json=payload, headers=headers)
            response.raise_for_status()
            
            prediction = response.json()
            
            # Poll for results
            while prediction['status'] != 'succeeded':
                if prediction['status'] == 'failed':
                    raise Exception("YOLO prediction failed")
                
                import time
                time.sleep(1)
                
                response = requests.get(prediction['urls']['get'], headers=headers)
                prediction = response.json()
            
            # Extract bounding boxes and crop posters
            poster_images = []
            results = prediction['output']
            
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
    
    def _extract_text(self, image: np.ndarray) -> str:
        """
        Step 3: Extract text from image using TrOCR.
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Extracted text string
        """
        try:
            # Convert numpy array to base64
            _, buffer = cv2.imencode('.jpg', image)
            image_base64 = base64.b64encode(buffer).decode('utf-8')
            
            # Call TrOCR API
            payload = {
                "version": self.trocr_model_id,
                "input": {
                    "image": f"data:image/jpeg;base64,{image_base64}"
                }
            }
            
            headers = {
                "Authorization": f"Token {self.replicate_token}",
                "Content-Type": "application/json"
            }
            
            # Make prediction request
            response = requests.post(self.trocr_endpoint, json=payload, headers=headers)
            response.raise_for_status()
            
            prediction = response.json()
            
            # Poll for results
            while prediction['status'] != 'succeeded':
                if prediction['status'] == 'failed':
                    raise Exception("TrOCR prediction failed")
                
                import time
                time.sleep(1)
                
                response = requests.get(prediction['urls']['get'], headers=headers)
                prediction = response.json()
            
            # Extract text from results
            text = prediction['output']
            return text if text else ""
            
        except Exception as e:
            print(f"Error in text extraction: {e}")
            return ""
    
    def _extract_event_data(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Step 4: Identify language and extract structured event data.
        
        Args:
            text: Raw text extracted from poster
            
        Returns:
            Dictionary containing structured event data
        """
        try:
            # Language identification
            try:
                language = detect(text)
            except:
                language = "en"  # Default to English
            
            # Prepare prompt for Gemini
            prompt = f"""
            Analyze the following event poster text and extract structured information.
            Language: {language}
            
            Text: {text}
            
            Please return a JSON object with the following structure:
            {{
                "title": "Event title",
                "artists": ["Artist 1", "Artist 2"],
                "venue": "Venue name",
                "date": "YYYY-MM-DD",
                "time": "HH:MM",
                "language": "{language}",
                "confidence": 0.95
            }}
            
            If any field cannot be determined, use null. For dates, use ISO format (YYYY-MM-DD).
            For times, use 24-hour format (HH:MM).
            """
            
            # Call Gemini API
            if not self.google_api_key:
                raise Exception("Google API key not configured")
            
            response = self.gemini_model.generate_content(prompt)
            
            # Parse JSON response
            try:
                # Extract JSON from response
                response_text = response.text
                json_start = response_text.find('{')
                json_end = response_text.rfind('}') + 1
                
                if json_start != -1 and json_end != 0:
                    json_str = response_text[json_start:json_end]
                    event_data = json.loads(json_str)
                    
                    # Validate required fields
                    if event_data.get('title') or event_data.get('artists') or event_data.get('venue'):
                        return event_data
                
            except json.JSONDecodeError:
                print("Failed to parse JSON response from Gemini")
            
            return None
            
        except Exception as e:
            print(f"Error in event data extraction: {e}")
            return None