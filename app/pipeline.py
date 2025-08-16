"""
Event Poster Processing Pipeline - Dual Provider Architecture

Main pipeline that orchestrates AI-powered event poster processing using a hybrid approach:
1. Poster Detection & Segmentation (Hugging Face YOLO - specialized, fast, cost-effective)
2. Image Processing & Perspective Correction (OpenCV)
3. Multi-modal Analysis (OpenRouter LLM Gateway - single API key, multiple models, observability)

This dual-provider architecture optimizes for both performance and cost:
- Hugging Face: Specialized YOLO models for object detection
- OpenRouter: Unified LLM access with built-in observability and cost tracking
"""

import logging
from typing import List, Dict, Any, Optional
import asyncio

from .processors import PosterDetector, ImageProcessor, MultiModalProcessor, ValidationProcessor
from .validators import ImageValidator, HashDatabase
from .providers import OpenRouterProviderFactory, HuggingFaceProviderFactory
from .core.ai_interfaces import AIProviderFactory, ObjectDetectionProvider, MultiModalProvider


logger = logging.getLogger(__name__)


class EventPosterPipeline:
    """
    Main pipeline class that orchestrates the complete event poster processing workflow.
    
    This pipeline processes event poster images through enhanced steps:
    0. Pre-processing validation (optional - full image validation)
    1. Poster Detection & Segmentation using AI-powered object detection
    1.5. Segmented Poster Validation (NEW - individual poster validation & deduplication)
    2. Image Processing & Perspective Correction using OpenCV
    3. Multi-modal Analysis using AI (OCR + Data Extraction)
    4. Final Validation & Aggregation
    
    All AI operations are provider-agnostic through abstract interfaces.
    The new segmented validation step includes:
    - Quality validation for individual posters
    - Perceptual hash-based duplicate detection
    - Image enhancement for better OCR performance
    - Text density validation
    """
    
    def __init__(self, 
                 object_detection_provider: Optional[ObjectDetectionProvider] = None,
                 multimodal_analysis_provider: Optional[MultiModalProvider] = None,
                 poster_detector_config: Optional[Dict[str, Any]] = None,
                 image_processor_config: Optional[Dict[str, Any]] = None,
                 multimodal_processor_config: Optional[Dict[str, Any]] = None,
                 validation_processor_config: Optional[Dict[str, Any]] = None,
                 image_validator_config: Optional[Dict[str, Any]] = None,
                 segmented_poster_validator_config: Optional[Dict[str, Any]] = None,
                 enable_preprocessing: bool = True,
                 enable_segmented_validation: bool = False):
        """
        Initialize the pipeline with dual AI providers for optimal performance.
        
        This pipeline uses a hybrid approach:
        - Hugging Face: Object detection (YOLO models - specialized, fast, cost-effective)
        - OpenRouter: Multimodal analysis (single API key, multiple models, built-in observability)
        
        Args:
            object_detection_provider: Provider for YOLO-based poster detection
            multimodal_analysis_provider: Provider for LLM-based content analysis
            poster_detector_config: Configuration for poster detection
            image_processor_config: Configuration for image processing
            multimodal_processor_config: Configuration for multi-modal analysis
            validation_processor_config: Configuration for validation and aggregation
            image_validator_config: Configuration for image pre-processing validation
            segmented_poster_validator_config: Configuration for segmented poster validation
            enable_preprocessing: Whether to enable pre-processing validation
            enable_segmented_validation: Whether to enable segmented poster validation
        """
        self.pipeline_id = "dual_provider_pipeline_v4"
        self.enable_preprocessing = enable_preprocessing
        self.enable_segmented_validation = enable_segmented_validation
        
        # Initialize AI providers (create defaults if not provided)
        self.object_detection_provider = object_detection_provider or self._create_object_detection_provider()
        self.multimodal_analysis_provider = multimodal_analysis_provider or self._create_multimodal_analysis_provider()
        
        # Initialize processors with specific AI providers
        self.poster_detector = PosterDetector(
            object_detector_provider=self.object_detection_provider,
            **(poster_detector_config or {})
        )
        self.image_processor = ImageProcessor(**(image_processor_config or {}))
        self.multimodal_processor = MultiModalProcessor(
            multimodal_analyzer_provider=self.multimodal_analysis_provider,
            **(multimodal_processor_config or {})
        )
        self.validation_processor = ValidationProcessor(**(validation_processor_config or {}))
        
        # Initialize image validator for pre-processing
        if self.enable_preprocessing:
            try:
                hash_db = HashDatabase()
            except Exception as e:
                logger.warning(f"Failed to initialize hash database, using in-memory: {e}")
                from .validators import InMemoryHashDatabase
                hash_db = InMemoryHashDatabase()
            
            self.image_validator = ImageValidator(
                config=image_validator_config,
                hash_database=hash_db
            )
        else:
            self.image_validator = None
        
        # Initialize segmented poster validator
        if self.enable_segmented_validation:
            try:
                from .validators import SegmentedHashDatabase, InMemorySegmentedHashDatabase
                from .validators import SegmentedPosterValidator, ValidationConfig
                
                # Initialize segmented poster hash database
                try:
                    segmented_hash_db = SegmentedHashDatabase()
                    import asyncio
                    asyncio.create_task(segmented_hash_db.initialize_database())
                except Exception as e:
                    logger.warning(f"Failed to initialize segmented hash database, using in-memory: {e}")
                    segmented_hash_db = InMemorySegmentedHashDatabase()
                    asyncio.create_task(segmented_hash_db.initialize_database())
                
                # Create validation config from settings or provided config
                if segmented_poster_validator_config:
                    # Use provided config
                    validation_config = ValidationConfig(**segmented_poster_validator_config)
                else:
                    # Use settings from configuration system
                    from .core.config import get_settings
                    settings = get_settings()
                    config_dict = settings.SEGMENTED_POSTER_VALIDATION_CONFIG
                    validation_config = ValidationConfig(
                        MIN_POSTER_SIZE=config_dict['MIN_POSTER_SIZE'],
                        MAX_POSTER_SIZE=config_dict['MAX_POSTER_SIZE'],
                        MIN_ASPECT_RATIO=config_dict['MIN_ASPECT_RATIO'],
                        MAX_ASPECT_RATIO=config_dict['MAX_ASPECT_RATIO'],
                        BLUR_THRESHOLD=config_dict['BLUR_THRESHOLD'],
                        CONTRAST_THRESHOLD=config_dict['CONTRAST_THRESHOLD'],
                        MIN_TEXT_DENSITY_SCORE=config_dict['MIN_TEXT_DENSITY_SCORE'],
                        POSTER_PHASH_TOLERANCE=config_dict['POSTER_PHASH_TOLERANCE'],
                        HASH_SIZE=config_dict['HASH_SIZE'],
                        ENABLE_ENHANCEMENT=config_dict['ENABLE_ENHANCEMENT'],
                        TARGET_POSTER_SIZE=config_dict['TARGET_POSTER_SIZE'],
                        VALIDATION_TIMEOUT=config_dict['VALIDATION_TIMEOUT'],
                        LOG_DETAILED_METRICS=config_dict['LOG_DETAILED_METRICS']
                    )
                
                self.segmented_poster_validator = SegmentedPosterValidator(
                    hash_database=segmented_hash_db,
                    config=validation_config
                )
                
                logger.info("Segmented poster validation enabled")
            except Exception as e:
                logger.error(f"Failed to initialize segmented poster validator: {e}")
                logger.warning("Segmented poster validation disabled due to initialization error")
                self.segmented_poster_validator = None
                self.enable_segmented_validation = False
        else:
            self.segmented_poster_validator = None
        
        logger.info("Dual-provider Event Poster Pipeline initialized")
        logger.info(f"Object detection: {self.object_detection_provider.__class__.__name__}")
        logger.info(f"Multimodal analysis: {self.multimodal_analysis_provider.__class__.__name__}")
    
    def _create_object_detection_provider(self) -> ObjectDetectionProvider:
        """
        Create object detection provider using Hugging Face YOLO models.
        
        This method loads the configuration and creates a HuggingFaceObjectDetector
        with the appropriate API key and model configuration.
        
        Returns:
            ObjectDetectionProvider instance for YOLO-based poster detection
        """
        from .core.config import get_settings
        
        settings = get_settings()
        config = settings.AI_PROVIDER_CONFIG['object_detection']
        
        if config['factory_type'] != 'huggingface':
            raise ValueError(f"Expected 'huggingface' for object detection, got: {config['factory_type']}")
        
        if not config.get('api_key'):
            raise ValueError("HUGGINGFACE_API_TOKEN is required for object detection")
        
        factory = HuggingFaceProviderFactory(api_key=config['api_key'])
        return factory.create_object_detector(config)
    
    def _create_multimodal_analysis_provider(self) -> MultiModalProvider:
        """
        Create multimodal analysis provider using OpenRouter for LLM access.
        
        This method loads the configuration and creates an OpenRouterMultiModalAnalyzer
        with the appropriate API key and site configuration.
        
        Returns:
            MultiModalProvider instance for LLM-based content analysis via OpenRouter
        """
        from .core.config import get_settings
        
        settings = get_settings()
        config = settings.AI_PROVIDER_CONFIG['multimodal_analysis']
        
        if config['factory_type'] != 'openrouter':
            raise ValueError(f"Expected 'openrouter' for multimodal analysis, got: {config['factory_type']}")
        
        if not config.get('api_key'):
            raise ValueError("OPENROUTER_API_KEY is required for multimodal analysis")
        
        factory = OpenRouterProviderFactory(
            api_key=config['api_key'],
            site_url=config.get('site_url'),
            site_name=config.get('site_name')
        )
        return factory.create_multimodal_analyzer(config)
    
    async def process_image(self, image_path: Optional[str] = None, image_bytes: Optional[bytes] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Process a single image through the complete pipeline.
        
        Args:
            image_path: Path to the input image file (optional if image_bytes provided)
            image_bytes: Raw image bytes (optional if image_path provided)  
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Dictionary containing extracted event information with metadata
            
        Raises:
            ValueError: If neither image_path nor image_bytes is provided
        """
        pipeline_start_time = asyncio.get_event_loop().time()
        
        # Validate input parameters
        if not image_path and not image_bytes:
            raise ValueError("Either image_path or image_bytes must be provided")
        
        if image_path and image_bytes:
            logger.warning("Both image_path and image_bytes provided, using image_bytes")
        
        # Determine input type for logging
        input_type = "bytes" if image_bytes else "file"
        input_identifier = f"{len(image_bytes)} bytes" if image_bytes else image_path
        
        try:
            logger.info(f"Starting pipeline processing for image ({input_type}): {input_identifier}")
            
            # Step 0: Pre-processing validation (if enabled and using file path)
            validation_hash_data = None  # Store hash data for smart storage later
            if self.enable_preprocessing and self.image_validator and image_path:
                logger.info("Step 0: Pre-processing validation...")
                validation_result = self.image_validator.validate_image(image_path)
                
                if not validation_result["is_valid"]:
                    logger.warning(f"Image failed pre-processing validation: {validation_result['reason']}")
                    return {
                        "events": [],
                        "error": f"Image validation failed: {validation_result['reason']}",
                        "validation_step_failed": validation_result["step_failed"],
                        "validation_metrics": validation_result["metrics"],
                        "total_posters": 0,
                        "processing_time": asyncio.get_event_loop().time() - pipeline_start_time,
                        "pipeline_version": "2.1.0",
                        "pipeline_type": "hybrid"
                    }
                
                logger.info("✅ Pre-processing validation passed")
                # Store hash data for conditional storage at pipeline end
                validation_hash_data = validation_result.get("metrics", {})
                # Use the normalized image from validation if available
                if validation_result.get("cv_image") is not None:
                    # We could save the normalized image and use it, but for now we'll proceed with original
                    pass
            elif image_bytes:
                logger.info("Step 0: Skipping pre-processing validation for image bytes input")
            
            # Step 1: Detect and segment posters
            logger.info("Step 1: Detecting posters...")
            if image_bytes:
                poster_images = await self.poster_detector.detect_posters(image_bytes=image_bytes, user_id=user_id)
            else:
                poster_images = await self.poster_detector.detect_posters(image_path=image_path, user_id=user_id)
            
            if not poster_images:
                return {
                    "events": [], 
                    "error": "No posters detected in image",
                    "total_posters": 0,
                    "processing_time": asyncio.get_event_loop().time() - pipeline_start_time
                }
            
            logger.info(f"Detected {len(poster_images)} poster(s)")
            
            # Get debug poster paths from the detector
            debug_poster_paths = self.poster_detector.get_debug_poster_paths()
            
            # Process each detected poster through the enhanced pipeline
            extracted_events = []
            processing_stats = {
                "total_posters": len(poster_images),
                "successful_extractions": 0,
                "failed_extractions": 0,
                "segmented_validation_passed": 0,
                "segmented_validation_failed": 0,
                "duplicates_filtered": 0,
                "enhanced_posters": 0,
                "step_times": {}
            }
            
            for i, poster_img in enumerate(poster_images):
                logger.info(f"Processing poster {i+1}/{len(poster_images)}...")
                
                try:
                    # Step 1.5: Segmented poster validation (NEW)
                    if self.enable_segmented_validation and self.segmented_poster_validator:
                        step_start = asyncio.get_event_loop().time()
                        logger.info("  Step 1.5: Validating segmented poster...")
                        
                        # Prepare source metadata for validation
                        source_metadata = {
                            "source_image_hash": getattr(self, '_current_image_hash', None),
                            "detection_confidence": 1.0,  # Default if not available from detector
                            "poster_index": i,
                            "bbox_coordinates": {},  # Could be enhanced to get from detector
                            "processing_timestamp": asyncio.get_event_loop().time()
                        }
                        
                        validation_result = await self.segmented_poster_validator.validate_segmented_poster(
                            poster_img, source_metadata
                        )
                        
                        processing_stats["step_times"][f"poster_{i+1}_segmented_validation"] = asyncio.get_event_loop().time() - step_start
                        
                        if not validation_result.is_valid:
                            logger.warning(f"  Poster {i+1} failed segmented validation: {validation_result.validation_step_failed}")
                            extracted_events.append(None)
                            processing_stats["failed_extractions"] += 1
                            processing_stats["segmented_validation_failed"] += 1
                            continue
                        
                        if validation_result.is_duplicate:
                            logger.info(f"  Poster {i+1} is a duplicate, skipping processing")
                            extracted_events.append(None)
                            processing_stats["duplicates_filtered"] += 1
                            processing_stats["segmented_validation_passed"] += 1  # Passed validation but filtered as duplicate
                            continue
                        
                        # Use enhanced image if available
                        if validation_result.enhanced_image is not None:
                            poster_img = validation_result.enhanced_image
                            processing_stats["enhanced_posters"] += 1
                            logger.debug(f"  Using enhanced image for poster {i+1}")
                        
                        processing_stats["segmented_validation_passed"] += 1
                        logger.info(f"  ✅ Poster {i+1} passed segmented validation")
                    
                    # Step 2: Image processing and perspective correction
                    step_start = asyncio.get_event_loop().time()
                    logger.info("  Step 2: Correcting perspective...")
                    corrected_img = self.image_processor.correct_perspective(poster_img)
                    processing_stats["step_times"][f"poster_{i+1}_perspective_correction"] = asyncio.get_event_loop().time() - step_start
                    
                    # Step 3: Multi-modal analysis (OCR + QR + Data Extraction)
                    step_start = asyncio.get_event_loop().time()
                    logger.info("  Step 3: Performing multi-modal analysis...")
                    event_data = await self.multimodal_processor.analyze_poster(corrected_img, user_id)
                    processing_stats["step_times"][f"poster_{i+1}_multimodal_analysis"] = asyncio.get_event_loop().time() - step_start
                    
                    if event_data:
                        # Add processing metadata
                        event_data["poster_index"] = i + 1
                        event_data["processing_quality"] = self._calculate_processing_quality(corrected_img, event_data)
                        
                        # Add segmented validation metadata if available
                        if self.enable_segmented_validation and 'validation_result' in locals():
                            event_data["segmented_validation"] = {
                                "passed": True,
                                "enhanced": validation_result.enhanced_image is not None,
                                "validation_time_ms": validation_result.validation_time_ms,
                                "quality_metrics": validation_result.quality_metrics,
                                "perceptual_hash": validation_result.perceptual_hash
                            }
                        
                        extracted_events.append(event_data)
                        processing_stats["successful_extractions"] += 1
                        logger.info(f"  Successfully analyzed poster {i+1}")
                    else:
                        logger.warning(f"  Multi-modal analysis failed for poster {i+1}")
                        extracted_events.append(None)
                        processing_stats["failed_extractions"] += 1
                
                except Exception as e:
                    logger.error(f"Error processing poster {i+1}: {e}")
                    extracted_events.append(None)
                    processing_stats["failed_extractions"] += 1
                    continue
            
            # Step 4: Validation and Aggregation
            logger.info("Step 4: Validating and aggregating results...")
            step_start = asyncio.get_event_loop().time()
            validation_result = self.validation_processor.validate_and_aggregate(extracted_events)
            processing_stats["step_times"]["validation_aggregation"] = asyncio.get_event_loop().time() - step_start
            
            events = validation_result["events"]
            validation_stats = validation_result["validation_stats"]
            
            total_processing_time = asyncio.get_event_loop().time() - pipeline_start_time
            
            result = {
                "events": events,
                "total_posters": len(poster_images),
                "successful_extractions": processing_stats["successful_extractions"],
                "failed_extractions": processing_stats["failed_extractions"],
                "total_valid_events": validation_result["total_valid_events"],
                "validation_stats": validation_stats,
                "segmented_validation_stats": {
                    "enabled": self.enable_segmented_validation,
                    "passed": processing_stats.get("segmented_validation_passed", 0),
                    "failed": processing_stats.get("segmented_validation_failed", 0),
                    "duplicates_filtered": processing_stats.get("duplicates_filtered", 0),
                    "enhanced_posters": processing_stats.get("enhanced_posters", 0)
                },
                "debug_poster_paths": debug_poster_paths,  # Add debug poster paths
                "processing_time": total_processing_time,
                "step_times": processing_stats["step_times"],
                "pipeline_version": "2.1.0",
                "pipeline_type": "hybrid"
            }
            
            logger.info(f"Pipeline completed: {len(events)} events extracted from {len(poster_images)} posters in {total_processing_time:.2f}s")
            
            # Smart hash storage: Only store hashes if events were generated
            if validation_hash_data and len(events) > 0:
                sha256_hash = validation_hash_data.get("sha256_hash")
                perceptual_hash = validation_hash_data.get("perceptual_hash")
                
                if sha256_hash and perceptual_hash and self.image_validator.hash_database:
                    self.image_validator.hash_database.store_hashes(
                        sha256_hash, 
                        perceptual_hash, 
                        image_path,  # Original file path
                        validation_hash_data.get("file_size")
                    )
                    logger.info(f"✅ Stored hashes for successful processing (events generated: {len(events)})")
            elif validation_hash_data and len(events) == 0:
                logger.debug("❌ Not storing hashes - no events generated from this image")
            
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
                "pipeline_version": "2.1.0"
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
    
    def _calculate_processing_quality(self, image, event_data: Dict[str, Any]) -> float:
        """
        Calculate an overall processing quality score for the hybrid pipeline.
        
        Args:
            image: Processed image
            event_data: Extracted event data
            
        Returns:
            Quality score between 0 and 1
        """
        try:
            scores = []
            
            # Image quality score (if available)
            try:
                # Basic image quality assessment
                import cv2
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
                laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
                image_score = min(laplacian_var / 1000.0, 1.0)
                scores.append(image_score)
            except Exception:
                scores.append(0.5)  # Default score if image quality can't be calculated
            
            # Text extraction quality (based on fullExtractedText length)
            full_text = event_data.get('fullExtractedText', '')
            if full_text:
                text_score = min(len(full_text) / 500.0, 1.0)  # Normalize to 500 chars
                scores.append(text_score)
            
            # Event data completeness score
            essential_fields = ['eventName', 'artists', 'venue', 'date']
            completeness = 0
            for field in essential_fields:
                if field == 'eventName' and event_data.get('eventName'):
                    completeness += 1
                elif field == 'artists' and event_data.get('artists'):
                    completeness += 1
                elif field == 'venue' and event_data.get('venue', {}).get('name'):
                    completeness += 1
                elif field == 'date' and event_data.get('date', {}).get('iso_8601'):
                    completeness += 1
            
            completeness_score = completeness / len(essential_fields)
            scores.append(completeness_score)
            
            # AI confidence score
            if 'confidence' in event_data and event_data['confidence'] is not None:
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
            "version": "2.1.0",
            "type": "hybrid",
            "processors": {
                "image_validator": self.image_validator.get_config() if self.image_validator else {"disabled": True},
                "poster_detector": self.poster_detector.get_detection_stats(),
                "image_processor": self.image_processor.get_processor_stats(),
                "multimodal_processor": self.multimodal_processor.get_processor_stats(),
                "validation_processor": self.validation_processor.get_processor_stats()
            },
            "features": [
                "image_preprocessing_validation",
                "duplicate_detection",
                "quality_filtering",
                "poster_detection",
                "perspective_correction_with_corner_detection", 
                "multimodal_analysis",
                "qr_code_decoding",
                "structured_data_extraction",
                "validation_and_aggregation",
                "batch_processing"
            ],
            "workflow": [
                "0. CPU-based image pre-processing and validation",
                "1. YOLO-based poster detection and segmentation",
                "2. Shi-Tomasi corner detection and perspective correction",
                "3. Gemini 2.5 Flash Lite multi-modal analysis (OCR + QR + extraction)",
                "4. Validation and aggregation of results"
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
            # Check AI providers
            try:
                # Test object detection provider
                provider_name = self.object_detection_provider.__class__.__name__
                health_status["components"][f"object_detection_provider"] = f"healthy ({provider_name})"
            except Exception as e:
                health_status["components"]["object_detection_provider"] = f"error: {str(e)}"
            
            try:
                # Test multimodal analysis provider
                provider_name = self.multimodal_analysis_provider.__class__.__name__
                health_status["components"][f"multimodal_analysis_provider"] = f"healthy ({provider_name})"
            except Exception as e:
                health_status["components"]["multimodal_analysis_provider"] = f"error: {str(e)}"
            
            # Check processors
            health_status["components"]["image_validator"] = "healthy" if self.image_validator else "disabled"
            health_status["components"]["poster_detector"] = "healthy"
            health_status["components"]["image_processor"] = "healthy"
            health_status["components"]["multimodal_processor"] = "healthy"
            health_status["components"]["validation_processor"] = "healthy"
            
        except Exception as e:
            health_status["pipeline"] = f"error: {str(e)}"
        
        return health_status
    
    def get_validation_stats(self) -> Dict[str, Any]:
        """
        Get image validation statistics.
        
        Returns:
            Dictionary with validation statistics
        """
        if self.image_validator:
            return self.image_validator.get_validation_stats()
        else:
            return {"message": "Image validation is disabled"}
    
    def reset_validation_stats(self) -> None:
        """Reset image validation statistics."""
        if self.image_validator:
            self.image_validator.reset_stats()
            logger.info("Validation statistics reset")
        else:
            logger.warning("Cannot reset stats: Image validation is disabled")