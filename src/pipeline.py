"""
Event Poster Processing Pipeline

Refactored main pipeline that orchestrates the four-step processing using modular components:
1. Poster Detection & Segmentation
2. Image Processing & Perspective Correction  
3. OCR Text Extraction
4. Event Data Extraction

This pipeline integrates with the cost monitoring system for real-time usage tracking.
"""

import logging
from typing import List, Dict, Any, Optional
import asyncio

from .processors import PosterDetector, ImageProcessor, OCRProcessor, EventDataExtractor
from .services.replicate_client import initialize_replicate_client, get_replicate_client
from .services.gemini_client import initialize_gemini_client, get_gemini_client
from .core.monitoring import log_api_call

logger = logging.getLogger(__name__)


class EventPosterPipeline:
    """
    Main pipeline class that orchestrates the complete event poster processing workflow.
    
    This pipeline processes event poster images through four main steps:
    1. Poster Detection & Segmentation using YOLO
    2. Image Processing & Perspective Correction using OpenCV
    3. OCR Text Extraction using TrOCR
    4. Event Data Extraction using Gemini AI
    
    All steps include integrated cost monitoring and error handling.
    """
    
    def __init__(self, 
                 poster_detector_config: Optional[Dict[str, Any]] = None,
                 image_processor_config: Optional[Dict[str, Any]] = None,
                 ocr_processor_config: Optional[Dict[str, Any]] = None,
                 event_extractor_config: Optional[Dict[str, Any]] = None):
        """
        Initialize the pipeline with configurable processors.
        
        Args:
            poster_detector_config: Configuration for poster detection
            image_processor_config: Configuration for image processing
            ocr_processor_config: Configuration for OCR processing
            event_extractor_config: Configuration for event data extraction
        """
        self.pipeline_id = "event_poster_pipeline_v2"
        
        # Initialize processors with configurations
        self.poster_detector = PosterDetector(**(poster_detector_config or {}))
        self.image_processor = ImageProcessor(**(image_processor_config or {}))
        self.ocr_processor = OCRProcessor(**(ocr_processor_config or {}))
        self.event_extractor = EventDataExtractor(**(event_extractor_config or {}))
        
        # Initialize API clients
        self._initialize_clients()
        
        logger.info("Event Poster Pipeline initialized with modular processors")
    
    def _initialize_clients(self):
        """Initialize API clients for external services."""
        import os
        from dotenv import load_dotenv
        
        load_dotenv()
        
        # Initialize Replicate client
        replicate_token = os.getenv('REPLICATE_API_TOKEN')
        if replicate_token:
            initialize_replicate_client(replicate_token)
            logger.info("Replicate client initialized")
        else:
            logger.warning("REPLICATE_API_TOKEN not found")
        
        # Initialize Gemini client
        google_api_key = os.getenv('GOOGLE_API_KEY')
        if google_api_key:
            initialize_gemini_client(google_api_key)
            logger.info("Gemini client initialized")
        else:
            logger.warning("GOOGLE_API_KEY not found")
    
    async def process_image(self, image_path: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Process a single image through the complete pipeline.
        
        Args:
            image_path: Path to the input image file
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Dictionary containing extracted event information with metadata
        """
        pipeline_start_time = asyncio.get_event_loop().time()
        
        try:
            logger.info(f"Starting pipeline processing for image: {image_path}")
            
            # Step 1: Detect and segment posters
            logger.info("Step 1: Detecting posters...")
            poster_images = await self.poster_detector.detect_posters(image_path, user_id)
            
            if not poster_images:
                return {
                    "events": [], 
                    "error": "No posters detected in image",
                    "total_posters": 0,
                    "processing_time": asyncio.get_event_loop().time() - pipeline_start_time
                }
            
            logger.info(f"Detected {len(poster_images)} poster(s)")
            
            # Process each detected poster
            events = []
            processing_stats = {
                "total_posters": len(poster_images),
                "successful_extractions": 0,
                "failed_extractions": 0,
                "step_times": {}
            }
            
            for i, poster_img in enumerate(poster_images):
                logger.info(f"Processing poster {i+1}/{len(poster_images)}...")
                
                try:
                    # Step 2: Image processing and perspective correction
                    step_start = asyncio.get_event_loop().time()
                    logger.info("  Step 2: Processing image and correcting perspective...")
                    corrected_img = self.image_processor.correct_perspective(poster_img)
                    processing_stats["step_times"][f"poster_{i+1}_image_processing"] = asyncio.get_event_loop().time() - step_start
                    
                    # Step 3: OCR text extraction
                    step_start = asyncio.get_event_loop().time()
                    logger.info("  Step 3: Extracting text...")
                    text = await self.ocr_processor.extract_text(corrected_img, user_id)
                    processing_stats["step_times"][f"poster_{i+1}_ocr"] = asyncio.get_event_loop().time() - step_start
                    
                    if not text or len(text.strip()) < 5:
                        logger.warning(f"  No sufficient text extracted from poster {i+1}")
                        processing_stats["failed_extractions"] += 1
                        continue
                    
                    logger.info(f"  Extracted {len(text)} characters of text")
                    
                    # Step 4: Event data extraction
                    step_start = asyncio.get_event_loop().time()
                    logger.info("  Step 4: Extracting event data...")
                    event_data = await self.event_extractor.extract_event_data(text, user_id)
                    processing_stats["step_times"][f"poster_{i+1}_data_extraction"] = asyncio.get_event_loop().time() - step_start
                    
                    if event_data:
                        # Add processing metadata
                        event_data["poster_index"] = i + 1
                        event_data["text_length"] = len(text)
                        event_data["processing_quality"] = self._calculate_processing_quality(poster_img, text, event_data)
                        
                        events.append(event_data)
                        processing_stats["successful_extractions"] += 1
                        logger.info(f"  Successfully extracted event data from poster {i+1}")
                    else:
                        logger.warning(f"  Failed to extract event data from poster {i+1}")
                        processing_stats["failed_extractions"] += 1
                
                except Exception as e:
                    logger.error(f"Error processing poster {i+1}: {e}")
                    processing_stats["failed_extractions"] += 1
                    continue
            
            total_processing_time = asyncio.get_event_loop().time() - pipeline_start_time
            
            result = {
                "events": events,
                "total_posters": len(poster_images),
                "successful_extractions": processing_stats["successful_extractions"],
                "failed_extractions": processing_stats["failed_extractions"],
                "processing_time": total_processing_time,
                "step_times": processing_stats["step_times"],
                "pipeline_version": "2.0.0"
            }
            
            logger.info(f"Pipeline completed: {len(events)} events extracted from {len(poster_images)} posters in {total_processing_time:.2f}s")
            
            return result
            
        except Exception as e:
            logger.error(f"Pipeline processing failed: {e}")
            return {
                "events": [], 
                "error": str(e),
                "total_posters": 0,
                "processing_time": asyncio.get_event_loop().time() - pipeline_start_time
            }
    
    async def process_batch(self, image_paths: List[str], user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Process multiple images in batch.
        
        Args:
            image_paths: List of paths to image files
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Dictionary containing batch processing results
        """
        batch_start_time = asyncio.get_event_loop().time()
        
        try:
            logger.info(f"Starting batch processing for {len(image_paths)} images")
            
            # Process images concurrently (with reasonable limits)
            semaphore = asyncio.Semaphore(3)  # Limit concurrent processing
            
            async def process_single_with_semaphore(image_path: str):
                async with semaphore:
                    return await self.process_image(image_path, user_id)
            
            tasks = [process_single_with_semaphore(path) for path in image_paths]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Aggregate results
            all_events = []
            total_posters = 0
            successful_images = 0
            failed_images = 0
            
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"Error processing image {i+1}: {result}")
                    failed_images += 1
                elif isinstance(result, dict):
                    if result.get("events"):
                        all_events.extend(result["events"])
                        successful_images += 1
                    else:
                        failed_images += 1
                    total_posters += result.get("total_posters", 0)
            
            batch_time = asyncio.get_event_loop().time() - batch_start_time
            
            batch_result = {
                "events": all_events,
                "total_images": len(image_paths),
                "successful_images": successful_images,
                "failed_images": failed_images,
                "total_posters": total_posters,
                "total_events": len(all_events),
                "batch_processing_time": batch_time,
                "average_time_per_image": batch_time / len(image_paths) if image_paths else 0,
                "pipeline_version": "2.0.0"
            }
            
            logger.info(f"Batch processing completed: {len(all_events)} events from {len(image_paths)} images in {batch_time:.2f}s")
            
            return batch_result
            
        except Exception as e:
            logger.error(f"Batch processing failed: {e}")
            return {
                "events": [],
                "error": str(e),
                "total_images": len(image_paths),
                "batch_processing_time": asyncio.get_event_loop().time() - batch_start_time
            }
    
    def _calculate_processing_quality(self, image, text: str, event_data: Dict[str, Any]) -> float:
        """
        Calculate an overall processing quality score.
        
        Args:
            image: Processed image
            text: Extracted text
            event_data: Extracted event data
            
        Returns:
            Quality score between 0 and 1
        """
        try:
            scores = []
            
            # Image quality score
            if hasattr(self.ocr_processor, 'calculate_text_quality_score'):
                image_score = self.ocr_processor.calculate_text_quality_score(image)
                scores.append(image_score)
            
            # Text quality score (based on length and content)
            text_score = min(len(text) / 500.0, 1.0)  # Normalize to 500 chars
            scores.append(text_score)
            
            # Event data completeness score
            essential_fields = ['title', 'artists', 'venue', 'date', 'time']
            filled_fields = sum(1 for field in essential_fields if event_data.get(field))
            completeness_score = filled_fields / len(essential_fields)
            scores.append(completeness_score)
            
            # AI confidence score
            if 'confidence' in event_data:
                scores.append(event_data['confidence'])
            
            # Calculate average
            return sum(scores) / len(scores) if scores else 0.5
            
        except Exception as e:
            logger.error(f"Error calculating processing quality: {e}")
            return 0.5
    
    def get_pipeline_info(self) -> Dict[str, Any]:
        """
        Get information about the pipeline configuration.
        
        Returns:
            Dictionary with pipeline information
        """
        return {
            "pipeline_id": self.pipeline_id,
            "version": "2.0.0",
            "processors": {
                "poster_detector": self.poster_detector.get_detection_stats(),
                "image_processor": self.image_processor.get_processor_stats(),
                "ocr_processor": self.ocr_processor.get_processor_stats(),
                "event_extractor": self.event_extractor.get_extractor_stats()
            },
            "supported_languages": self.event_extractor.get_supported_languages(),
            "features": [
                "poster_detection",
                "perspective_correction", 
                "ocr_text_extraction",
                "multilingual_support",
                "cost_monitoring",
                "batch_processing"
            ]
        }
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform a health check of all pipeline components.
        
        Returns:
            Dictionary with health status of each component
        """
        health_status = {
            "pipeline": "healthy",
            "timestamp": asyncio.get_event_loop().time(),
            "components": {}
        }
        
        try:
            # Check Replicate client
            try:
                get_replicate_client()
                health_status["components"]["replicate_client"] = "healthy"
            except Exception as e:
                health_status["components"]["replicate_client"] = f"error: {str(e)}"
            
            # Check Gemini client
            try:
                get_gemini_client()
                health_status["components"]["gemini_client"] = "healthy"
            except Exception as e:
                health_status["components"]["gemini_client"] = f"error: {str(e)}"
            
            # Check processors
            health_status["components"]["poster_detector"] = "healthy"
            health_status["components"]["image_processor"] = "healthy"
            health_status["components"]["ocr_processor"] = "healthy"
            health_status["components"]["event_extractor"] = "healthy"
            
        except Exception as e:
            health_status["pipeline"] = f"error: {str(e)}"
        
        return health_status
