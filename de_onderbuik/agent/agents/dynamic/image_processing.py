"""
ImageProcessingAgent implementation for complete image-to-raw-event pipeline.

This agent handles validation, poster detection, multimodal analysis, and storage
with perceptual hash-based duplicate detection to prevent reprocessing and reduce API costs.
"""

import asyncio
import hashlib
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
import time
from datetime import datetime
from io import BytesIO
from typing import Dict, Any, List, Optional, Union, Tuple, TypedDict

try:
    from google.cloud import firestore
    from google.cloud.exceptions import GoogleCloudError
except ImportError:
    # Allow imports to work without Google Cloud SDK for testing
    firestore = None
    GoogleCloudError = Exception

try:
    import imagehash
    from PIL import Image
except ImportError:
    # Allow imports to work without image processing libraries for testing
    imagehash = None
    Image = None


from langgraph.graph import StateGraph, END

from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus, BaseAgentState
from de_onderbuik.utils.cache_manager import CacheManager, PerceptualHashManager
from de_onderbuik.utils.hash_manager import UnifiedHashManager
from de_onderbuik.clients import ReplicateClient, OpenRouterClient
from de_onderbuik.config_manager import get_config

logger = get_logger(__name__)


class ImageProcessingState(TypedDict, total=False):
    """Represents the data passed between workflow steps."""
    # Core task information
    task: AgentTask
    error: Optional[str]
    error_type: Optional[str]
    
    # Workflow-specific data
    image_path: str
    image_metadata: Dict[str, Any]
    perceptual_hash: str
    is_duplicate: bool
    original_event_id: Optional[str]
    
    # Detection results
    poster_regions: List[Dict[str, Any]]
    detection_source: str  # 'api', 'cache', 'duplicate'
    
    # Analysis results
    extracted_events: List[Dict[str, Any]]
    unique_segments_processed: int
    segment_phashes: List[str]
    
    # Storage results
    raw_event_id: Optional[str]


class ImageProcessingAgent(BaseAgent):
    """
    Agent for processing event posters and storing raw extracted data.
    
    Implements a multi-step workflow using LangGraph with perceptual hash-based
    duplicate detection to prevent reprocessing and reduce API costs.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None, project_id: Optional[str] = None):
        """Initialize the ImageProcessingAgent with caching and model configuration."""
        super().__init__()
        
        if firestore is None:
            raise ImportError("google-cloud-firestore is required for ImageProcessingAgent")
        
        if imagehash is None or Image is None:
            raise ImportError("imagehash and PIL are required for ImageProcessingAgent")
        
        # Initialize Firestore client
        self.db = firestore.Client(project=project_id) if project_id else firestore.Client()
        
        # Cache for expensive API results with appropriate TTLs
        self.poster_cache = CacheManager(collection_name='cached_poster_detections', ttl_days=7)
        self.analysis_cache = CacheManager(collection_name='cached_multimodal_analysis', ttl_days=3)
        
        # Perceptual hash manager for duplicate detection
        self.phash_manager = PerceptualHashManager()
        
        # Unified hash manager for consolidated storage
        self.hash_manager = UnifiedHashManager(project_id=project_id)
        
        # Get centralized configuration
        central_config = get_config()
        
        # Model configuration from centralized config
        self.config = config or {}
        self.config.update({
            'multimodal_model': central_config.llm.multimodal_model,
            'detection_model': central_config.image.detection_model,
            'openrouter_api_key': central_config.openrouter_api_key,
            'replicate_api_key': central_config.replicate_api_key,
            'openrouter_base_url': central_config.llm.base_url,
            'similarity_threshold': central_config.image.similarity_threshold,
            'max_image_size_mb': central_config.image.max_size_mb,
            'min_image_dimension': central_config.image.min_dimension,
            'max_image_dimension': central_config.image.max_dimension
        })
        
        # Initialize API clients
        self.replicate_client = None
        self.openrouter_client = None
        
        if self.config.get('replicate_api_key'):
            self.replicate_client = ReplicateClient(
                api_key=self.config['replicate_api_key'],
                model=self.config['detection_model']
            )
        
        if self.config.get('openrouter_api_key'):
            self.openrouter_client = OpenRouterClient(
                api_key=self.config['openrouter_api_key'],
                model=self.config['multimodal_model'],
                base_url=self.config['openrouter_base_url']
            )
        
        # Initialize LangGraph workflow
        self._build_graph()
    
    @property
    def agent_type(self) -> str:
        """Return the type identifier for this agent."""
        return "image_processing"
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this agent supports."""
        return [
            "process_image",  # Primary capability expected by orchestrator
            "validate_image",
            "detect_poster", 
            "analyze_multimodal_content",
            "create_raw_event"
        ]
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this agent can handle."""
        # Set high limit for image processing - Gemini 2.5 Flash Lite supports 1M+ tokens
        return 2_000_000
    
    def _build_graph(self) -> None:
        """Build LangGraph workflow for image processing."""
        self._graph = StateGraph(ImageProcessingState)
        
        # Add nodes for each step
        self._graph.add_node('validate_image', self.validate_image_node)
        self._graph.add_node('detect_posters', self.detect_posters_node)
        self._graph.add_node('analyze_multimodal', self.analyze_multimodal_node)
        self._graph.add_node('fetch_cached_analysis', self.fetch_cached_analysis_node)
        self._graph.add_node('store_raw_event', self.store_raw_event_node)
        
        # Set entry point
        self._graph.set_entry_point('validate_image')
        
        # Conditional routing based on validation
        self._graph.add_conditional_edges(
            'validate_image',
            self.should_continue_after_validation,
            {
                'continue': 'detect_posters',
                'error': END
            }
        )
        
        # Conditional routing based on detection results
        self._graph.add_conditional_edges(
            'detect_posters',
            self.should_continue_after_detection,
            {
                'analyze_multimodal': 'analyze_multimodal',
                'fetch_cached_analysis': 'fetch_cached_analysis',
                'error': END
            }
        )
        
        # Both analysis paths converge at store_raw_event
        self._graph.add_edge('analyze_multimodal', 'store_raw_event')
        self._graph.add_edge('fetch_cached_analysis', 'store_raw_event')
        self._graph.add_edge('store_raw_event', END)
        
        # Compile the graph
        self._compiled_graph = self._graph.compile()
    
    async def execute(self, task: AgentTask) -> AgentResult:
        """
        Execute task with custom token counting that excludes base64 image data.
        
        This overrides BaseAgent.execute() to use proper token counting for images.
        """
        start_time = time.time()
        self._metrics['total_executions'] += 1
        
        # Validate task capability
        if not self.validate_task(task):
            self._metrics['failed_executions'] += 1
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Capability '{task.capability}' not supported by {self.agent_type}"
            )
        
        # Check token limits using custom counting (excludes base64 image data)
        input_tokens = self.count_payload_tokens(task.payload)
        if input_tokens > self.max_context_tokens:
            from de_onderbuik.agent.core.exceptions import TokenLimitExceededError
            raise TokenLimitExceededError(
                self.agent_type, task.task_id,
                input_tokens, self.max_context_tokens
            )
        
        try:
            # Execute with timeout
            logger.debug(f"Starting internal execution for task {task.task_id}")
            result = await asyncio.wait_for(
                self._execute_internal(task),
                timeout=task.timeout_seconds
            )
            
            # Track metrics
            execution_time = (time.time() - start_time) * 1000
            result.execution_time_ms = execution_time
            self._update_metrics(result, execution_time)
            
            return result
            
        except asyncio.TimeoutError:
            self._metrics['failed_executions'] += 1
            from de_onderbuik.agent.core.exceptions import TimeoutError
            raise TimeoutError(
                self.agent_type, task.task_id,
                task.timeout_seconds
            )
        except Exception as e:
            self._metrics['failed_executions'] += 1
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=str(e), error_type=type(e).__name__
            )
    
    def count_payload_tokens(self, payload: Dict[str, Any]) -> int:
        """
        Custom token counting for image processing that excludes base64 image data.
        
        Args:
            payload: Task payload containing image data and other parameters
            
        Returns:
            Token count excluding base64 image data
        """
        # Create a copy excluding base64 image data for token counting
        filtered_payload = {k: v for k, v in payload.items() if k != 'image_data'}
        return self.token_counter.count_tokens(filtered_payload)
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Internal execution logic using LangGraph workflow.
        
        Args:
            task: The task to execute
            
        Returns:
            AgentResult containing execution results
        """
        start_time = time.time()
        
        try:
            # Initialize clean workflow state
            initial_state = ImageProcessingState(
                task=task,
                image_path=task.payload.get('image_path', ''),
                image_metadata={},
                perceptual_hash='',
                is_duplicate=False,
                original_event_id=None,
                poster_regions=[],
                detection_source='',
                extracted_events=[],
                unique_segments_processed=0,
                raw_event_id=None
            )
            
            # Execute the workflow
            logger.debug(f"Invoking compiled graph for task {task.task_id}")
            final_state = await self._compiled_graph.ainvoke(initial_state)
            logger.debug(f"Graph execution completed for task {task.task_id}, final_state keys: {list(final_state.keys()) if final_state else 'None'}")
            
            # Calculate execution time
            execution_time = (time.time() - start_time) * 1000
            
            # Handle workflow errors
            if final_state.get('error'):
                logger.error(f"Workflow error for task {task.task_id}: {final_state['error']}")
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=final_state['error'],
                    error_type=final_state.get('error_type', 'ProcessingError')
                )
            
            # Build result data from final state
            result_data = {
                'raw_event_id': final_state.get('raw_event_id'),
                'extracted_events': final_state.get('extracted_events', []),
                'perceptual_hash': final_state.get('perceptual_hash'),
                'is_duplicate': final_state.get('is_duplicate', False),
                'original_event_id': final_state.get('original_event_id'),
                'detection_source': final_state.get('detection_source'),
                'unique_segments_processed': final_state.get('unique_segments_processed', 0),
                'segment_phashes': final_state.get('segment_phashes', []),
                'processing_metadata': {
                    'poster_regions_found': len(final_state.get('poster_regions', [])),
                    'execution_time_ms': execution_time,
                    'image_metadata': final_state.get('image_metadata', {})
                }
            }
            
            logger.debug(f"Creating result for task {task.task_id} with raw_event_id: {result_data.get('raw_event_id')}")
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result=result_data
            )
            
        except Exception as e:
            logger.error(f"Error in image processing workflow: {e}")
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=str(e), error_type=type(e).__name__
            )
    
    async def validate_image_node(self, state: ImageProcessingState) -> ImageProcessingState:
        """
        Step 1: Image Validation
        
        - Check file exists and is accessible (GCS or local)
        - Verify image format (JPEG, PNG, WebP)
        - Check file size (<10MB)
        - Validate image dimensions (min 300x300, max 4096x4096)
        - Extract metadata (size, format, dimensions)
        """
        logger.info(f"🔍 Validating image: {state['image_path']}")
        
        try:
            image_path = state['image_path']
            
            # Check if file exists
            if not os.path.exists(image_path):
                state['error'] = f"Image file not found: {image_path}"
                return state
            
            # Check file size
            file_size = os.path.getsize(image_path)
            max_size_bytes = self.config['max_image_size_mb'] * 1024 * 1024
            
            if file_size > max_size_bytes:
                state['error'] = f"Image too large: {file_size} bytes > {max_size_bytes} bytes"
                return state
            
            # Open and validate image
            try:
                image = Image.open(image_path)
                width, height = image.size
                image_format = image.format
                
                # Validate format (MPO is Multi Picture Object format from cameras/phones)
                if image_format not in ['JPEG', 'PNG', 'WEBP', 'MPO']:
                    state['error'] = f"Unsupported image format: {image_format}"
                    return state
                
                # Validate dimensions
                min_dim = self.config['min_image_dimension']
                max_dim = self.config['max_image_dimension']
                
                if width < min_dim or height < min_dim:
                    state['error'] = f"Image too small: {width}x{height} < {min_dim}x{min_dim}"
                    return state
                
                if width > max_dim or height > max_dim:
                    state['error'] = f"Image too large: {width}x{height} > {max_dim}x{max_dim}"
                    return state
                
                # Store metadata
                state['image_metadata'] = {
                    'format': image_format,
                    'dimensions': {'width': width, 'height': height},
                    'size_bytes': file_size,
                    'mode': image.mode
                }
                
                logger.info(f"✅ Image validation successful: {width}x{height} {image_format}")
                
            except Exception as e:
                state['error'] = f"Failed to open image: {str(e)}"
                return state
            
        except Exception as e:
            logger.error(f"Error in image validation: {e}")
            state['error'] = f"Validation error: {str(e)}"
        
        return state
    
    def should_continue_after_validation(self, state: ImageProcessingState) -> str:
        """Determine whether to continue processing after validation."""
        if state.get('error'):
            return 'error'
        return 'continue'
    
    def should_continue_after_detection(self, state: ImageProcessingState) -> str:
        """Determine whether to continue to multimodal analysis or fetch cached results."""
        if state.get('error'):
            return 'error'
        
        detection_source = state.get('detection_source', 'api')
        
        if detection_source in ['cache', 'duplicate']:
            logger.info("🔀 Routing to cached analysis retrieval")
            return 'fetch_cached_analysis'
        elif detection_source in ['api', 'fallback']:
            logger.info("🔀 Routing to fresh multimodal analysis")
            return 'analyze_multimodal'
        else:
            logger.info("🔀 Default routing to multimodal analysis")
            return 'analyze_multimodal'  # Default fallback
    
    async def detect_posters_node(self, state: ImageProcessingState) -> ImageProcessingState:
        """
        Step 2: Poster Detection with Perceptual Hashing & Caching
        
        - Generate perceptual hash for duplicate detection
        - Check for exact duplicates in database
        - Use cached detection results if available
        - Call object detection API if cache miss
        - Handle multiple posters in single image
        """
        logger.info(f"🎯 Detecting posters in image: {state['image_path']}")
        
        try:
            image_path = state['image_path']
            
            # Generate perceptual hash for duplicate detection
            image = Image.open(image_path)
            phash = self.phash_manager.generate_phash_from_pil(image)
            state['perceptual_hash'] = phash
            
            logger.info(f"📸 Generated perceptual hash: {phash}")
            
            # Check if we've seen this exact image before using unified hash manager
            duplicate_info = await self.hash_manager.check_duplicate_image(phash)
            
            if duplicate_info:
                logger.info("🔄 Found duplicate image, reusing previous results")
                
                state['is_duplicate'] = True
                state['original_event_id'] = duplicate_info['raw_event_id']
                state['poster_regions'] = duplicate_info['poster_regions']
                state['detection_source'] = 'duplicate'
                return state
            
            # Generate cache key from perceptual hash
            cache_key = f"detection_{phash}"
            
            # Check cache for previous detection results
            cached_detection = self.poster_cache.get(cache_key)
            if cached_detection:
                logger.info("💾 Using cached poster detection results")
                state['poster_regions'] = cached_detection.get('regions', [])
                state['detection_source'] = 'cache'
                return state
            
            # Call object detection API if cache miss
            logger.info("🔍 Calling object detection API")
            if self.replicate_client:
                regions = await self.replicate_client.detect_posters(image_path)
            else:
                # Fallback if no client available
                image = Image.open(image_path)
                width, height = image.size
                regions = [{
                    'bbox': [0, 0, width, height],
                    'confidence': 1.0,
                    'fallback': True
                }]
            
            # Cache the detection results
            self.poster_cache.set(cache_key, {'regions': regions})
            
            state['poster_regions'] = regions
            state['detection_source'] = 'api'
            
            logger.info(f"✅ Detected {len(regions)} poster regions")
            
        except Exception as e:
            logger.error(f"Error in poster detection: {e}")
            # Fall back to full image if detection fails
            state['poster_regions'] = [{
                'bbox': [0, 0, state['image_metadata']['dimensions']['width'], 
                        state['image_metadata']['dimensions']['height']],
                'confidence': 1.0,
                'fallback': True
            }]
            state['detection_source'] = 'fallback'
        
        return state
    
    async def fetch_cached_analysis_node(self, state: ImageProcessingState) -> ImageProcessingState:
        """
        Step 3a: Fetch Cached Analysis Results
        
        When poster detection results are cached or duplicate images are detected,
        fetch the corresponding cached analysis results to avoid redundant
        multimodal LLM calls.
        
        For duplicate images: Fetch complete event data directly from raw_events
        For cached detections: Process each cached poster region and fetch analysis
        """
        detection_source = state.get('detection_source', 'cache')
        
        # Handle duplicate images - fetch complete event data directly
        if detection_source == 'duplicate' and state.get('original_event_id'):
            logger.info(f"💾 Fetching complete cached event data for duplicate image")
            try:
                # Fetch the original raw event document
                raw_event_ref = self.db.collection('raw_events').document(state['original_event_id'])
                raw_event_doc = raw_event_ref.get()
                
                if raw_event_doc.exists:
                    raw_event_data = raw_event_doc.to_dict()
                    extracted_events = raw_event_data.get('extractedData', [])
                    
                    # Update state with cached results
                    state['extracted_events'] = extracted_events
                    state['unique_segments_processed'] = len(extracted_events)
                    state['segment_phashes'] = [event.get('segment_phash', '') for event in extracted_events]
                    
                    logger.info(f"✅ Retrieved {len(extracted_events)} cached events for duplicate image")
                    return state
                else:
                    logger.warning(f"⚠️ Original raw event {state['original_event_id']} not found")
                    # Fall through to segment-based processing
            except Exception as e:
                logger.error(f"Error fetching duplicate event data: {e}")
                # Fall through to segment-based processing
        
        # Handle cached poster detections - process segments
        logger.info(f"💾 Fetching cached analysis for {len(state['poster_regions'])} cached poster regions")
        
        extracted_events = []
        processed_phashes = []  # Track phashes to avoid duplicate segments in same image
        cache_hits = 0
        cache_misses = 0
        
        try:
            for i, region in enumerate(state['poster_regions']):
                logger.debug(f"📋 Processing cached region {i + 1}/{len(state['poster_regions'])}")
                
                # Extract and generate perceptual hash for this poster segment
                cropped_image = self._crop_region(state['image_path'], region)
                segment_phash = self.phash_manager.generate_phash_from_pil(cropped_image)
                
                # Check if this segment is similar to already processed segments in this batch
                is_duplicate_segment = False
                for processed_hash in processed_phashes:
                    if self.phash_manager.are_similar(segment_phash, processed_hash):
                        logger.debug(f"🔄 Skipping similar cached segment (phash: {segment_phash})")
                        is_duplicate_segment = True
                        break
                
                if is_duplicate_segment:
                    continue  # Skip similar poster segments
                
                processed_phashes.append(segment_phash)
                
                # Check if we've seen this exact poster segment before using unified hash manager
                segment_duplicate = await self.hash_manager.check_duplicate_segment(segment_phash)
                
                if segment_duplicate:
                    logger.debug(f"🔄 Found duplicate segment in hash manager, reusing analysis")
                    # Reuse previous analysis for this poster segment
                    cached_analysis = segment_duplicate['analysis_result']
                    extracted_events.append({
                        **cached_analysis,
                        'source': 'duplicate_segment',
                        'segment_phash': segment_phash
                    })
                    cache_hits += 1
                    continue
                
                # Generate cache key from perceptual hash
                cache_key = f"analysis_{segment_phash}"
                
                # Check analysis cache for previous results
                cached_analysis = self.analysis_cache.get(cache_key)
                if cached_analysis:
                    logger.debug(f"💾 Using cached analysis for segment {segment_phash}")
                    extracted_events.append({
                        **cached_analysis,
                        'source': 'cache',
                        'segment_phash': segment_phash
                    })
                    cache_hits += 1
                else:
                    # Analysis cache miss - this shouldn't happen often if poster detection was cached
                    logger.warning(f"⚠️ Analysis cache miss for segment {segment_phash} despite cached poster detection")
                    cache_misses += 1
                    
                    # For now, we'll skip this segment rather than falling back to fresh analysis
                    # This maintains the performance benefit of the cached path
                    # Alternative: Could fall back to fresh analysis here
                    continue
            
            # Update state with cached results
            state['extracted_events'] = extracted_events
            state['unique_segments_processed'] = len(processed_phashes)
            state['segment_phashes'] = processed_phashes
            
            logger.info(f"✅ Cached analysis retrieval complete: {cache_hits} hits, {cache_misses} misses, {len(extracted_events)} events")
            
        except Exception as e:
            logger.error(f"Error in cached analysis retrieval: {e}")
            # Set error state to handle gracefully
            state['error'] = f"Cached analysis retrieval error: {str(e)}"
        
        return state
    
    async def analyze_multimodal_node(self, state: ImageProcessingState) -> ImageProcessingState:
        """
        Step 3: Multimodal Analysis with Perceptual Hashing & Deduplication
        
        - Extract and analyze each poster region
        - Generate perceptual hash for each segment
        - Check for duplicate segments within image and in database
        - Use cached analysis results when available
        - Call multimodal LLM via OpenRouter for new segments
        """
        logger.info(f"🧠 Analyzing {len(state['poster_regions'])} poster regions")
        
        extracted_events = []
        processed_phashes = []  # Track phashes to avoid duplicate segments in same image
        
        try:
            for i, region in enumerate(state['poster_regions']):
                logger.info(f"📋 Processing region {i + 1}/{len(state['poster_regions'])}")
                
                # Extract and generate perceptual hash for this poster segment
                cropped_image = self._crop_region(state['image_path'], region)
                segment_phash = self.phash_manager.generate_phash_from_pil(cropped_image)
                
                # Check if this segment is similar to already processed segments in this batch
                is_duplicate_segment = False
                for processed_hash in processed_phashes:
                    if self.phash_manager.are_similar(segment_phash, processed_hash):
                        logger.info(f"🔄 Skipping similar segment (phash: {segment_phash})")
                        is_duplicate_segment = True
                        break
                
                if is_duplicate_segment:
                    continue  # Skip similar poster segments
                
                processed_phashes.append(segment_phash)
                
                # Check if we've seen this exact poster segment before using unified hash manager
                segment_duplicate = await self.hash_manager.check_duplicate_segment(segment_phash)
                
                if segment_duplicate:
                    logger.info(f"🔄 Found duplicate segment, reusing analysis")
                    # Reuse previous analysis for this poster segment
                    cached_analysis = segment_duplicate['analysis_result']
                    extracted_events.append({
                        **cached_analysis,
                        'source': 'duplicate_segment',
                        'segment_phash': segment_phash
                    })
                    continue
                
                # Generate cache key from perceptual hash
                cache_key = f"analysis_{segment_phash}"
                
                # Check cache for previous analysis
                cached_analysis = self.analysis_cache.get(cache_key)
                if cached_analysis:
                    logger.info(f"💾 Using cached analysis for segment")
                    extracted_events.append({
                        **cached_analysis,
                        'source': 'cache',
                        'segment_phash': segment_phash
                    })
                    continue
                
                # Call multimodal LLM via OpenRouter if cache miss
                logger.info(f"🤖 Calling multimodal LLM for new segment")
                if self.openrouter_client:
                    analysis_result = await self.openrouter_client.analyze_poster(cropped_image, segment_phash)
                else:
                    logger.warning("No OpenRouter client available")
                    analysis_result = None
                
                if analysis_result:
                    # Cache the analysis result
                    self.analysis_cache.set(cache_key, analysis_result)
                    
                    # Store poster segment phash using unified hash manager
                    await self.hash_manager.store_segment_hash(
                        segment_phash, 
                        analysis_result, 
                        state.get('perceptual_hash')
                    )
                    
                    extracted_events.append({
                        **analysis_result,
                        'source': 'api',
                        'segment_phash': segment_phash
                    })
            
            state['extracted_events'] = extracted_events
            state['unique_segments_processed'] = len(processed_phashes)
            state['segment_phashes'] = processed_phashes
            
            logger.info(f"✅ Extracted {len(extracted_events)} events from {len(processed_phashes)} unique segments")
            
        except Exception as e:
            logger.error(f"Error in multimodal analysis: {e}")
            state['error'] = f"Analysis error: {str(e)}"
            state['error_type'] = 'AnalysisError'
        
        return state
    
    def _crop_region(self, image_path: str, region: Dict[str, Any]) -> Image.Image:
        """
        Crop image region based on bounding box.
        
        Args:
            image_path: Path to the source image
            region: Region dictionary with bbox coordinates
            
        Returns:
            Cropped PIL Image
        """
        image = Image.open(image_path)
        bbox = region['bbox']
        
        # Ensure bbox is within image bounds
        width, height = image.size
        x1, y1, x2, y2 = bbox
        x1 = max(0, min(x1, width))
        y1 = max(0, min(y1, height))
        x2 = max(x1, min(x2, width))
        y2 = max(y1, min(y2, height))
        
        return image.crop((x1, y1, x2, y2))
    
    async def store_raw_event_node(self, state: ImageProcessingState) -> ImageProcessingState:
        """
        Step 4: Store Raw Event
        
        For duplicate images: Skip storage and reuse original event ID
        For fresh processing: Create new document in raw_events collection
        """
        # Handle duplicate images - no need to store again
        if state.get('is_duplicate') and state.get('original_event_id'):
            logger.info("🔄 Duplicate image detected, reusing original event ID")
            state['raw_event_id'] = state['original_event_id']
            logger.info(f"✅ Reusing raw event ID: {state['original_event_id']}")
            return state
        
        # Store new raw event for fresh processing
        logger.info("💾 Storing new raw event data")
        
        try:
            # Create raw event document
            raw_event_data = {
                'imageUrl': state['image_path'],
                'extractedData': state['extracted_events'],
                'segment_phashes': state.get('segment_phashes', []),
                'extractionMetadata': {
                    'model': self.config.get('multimodal_model'),
                    'model_provider': 'openrouter',
                    'confidence': self._calculate_overall_confidence(state['extracted_events']),
                    'timestamp': firestore.SERVER_TIMESTAMP,
                    'agent_id': self.agent_id,
                    'processing_time_ms': state.get('execution_time_ms', 0),
                    'poster_regions': len(state['poster_regions']),
                    'detection_source': state.get('detection_source'),
                    'unique_segments_processed': state.get('unique_segments_processed', 0)
                },
                'processingStatus': 'extracted',
                'imageMetadata': state['image_metadata'],
                'perceptualHash': state['perceptual_hash'],
                'isDuplicate': state.get('is_duplicate', False),
                'originalEventId': state.get('original_event_id')
            }
            
            # Store in Firestore
            doc_ref = self.db.collection('raw_events').add(raw_event_data)
            raw_event_id = doc_ref[1].id
            
            # Store image hash using unified hash manager for duplicate detection
            if not state.get('is_duplicate'):
                await self.hash_manager.store_image_hash(
                    state['perceptual_hash'],
                    raw_event_id,
                    state['poster_regions'],
                    state['image_path']
                )
            
            state['raw_event_id'] = raw_event_id
            
            logger.info(f"✅ Stored raw event with ID: {raw_event_id}")
            
        except Exception as e:
            logger.error(f"Error storing raw event: {e}")
            state['error'] = f"Storage error: {str(e)}"
            state['error_type'] = 'StorageError'
        
        return state
    
    def _calculate_overall_confidence(self, extracted_events: List[Dict[str, Any]]) -> float:
        """Calculate overall confidence score from extracted events."""
        if not extracted_events:
            return 0.0
        
        confidences = [event.get('confidence', 0.5) for event in extracted_events]
        return sum(confidences) / len(confidences)
    
    async def cleanup(self):
        """Clean up resources."""
        if hasattr(self, 'openrouter_client') and self.openrouter_client:
            await self.openrouter_client.close()
