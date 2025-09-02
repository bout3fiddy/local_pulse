"""
Preprocessing nodes for the ingestion graph.

This module contains nodes responsible for initial image processing,
including perceptual hash computation and validation.
"""

import logging
from datetime import datetime
from typing import Dict, Any
from io import BytesIO
from PIL import Image

from ...deduplication.hash_generator import ImageHashGenerator as HashGenerator
from ..states.ingestion_state import IngestionState

logger = logging.getLogger(__name__)


class PreprocessingNodes:
    """
    Preprocessing nodes for image ingestion.
    
    These nodes handle initial image processing tasks such as
    validation, hash computation, and format normalization.
    """
    
    def __init__(self, hash_generator: HashGenerator):
        """
        Initialize preprocessing nodes.
        
        @param hash_generator: Hash generator for perceptual hashing
        @type hash_generator: HashGenerator
        """
        self.hash_generator = hash_generator
        logger.info("Initialized PreprocessingNodes")
    
    async def preprocess_node(self, state: IngestionState) -> IngestionState:
        """
        Preprocess image and compute perceptual hash.
        
        This node performs initial image processing including:
        - Validation of image format
        - Perceptual hash computation
        - Basic image metadata extraction
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with hash and metadata
        @rtype: IngestionState
        """
        logger.info("Starting preprocessing node")
        state["updated_at"] = datetime.now()
        
        try:
            # Validate image bytes
            if not state.get("image_bytes"):
                raise ValueError("No image bytes provided")
            
            # Open image to validate format
            image = Image.open(BytesIO(state["image_bytes"]))
            logger.info(f"Processing image: format={image.format}, size={image.size}, mode={image.mode}")
            
            # Compute perceptual hash
            state["image_hash"] = await self.hash_generator.generate_hash(state["image_bytes"])
            logger.info(f"Generated perceptual hash: {state['image_hash']}")
            
            # Extract basic metadata
            if not state.get("extracted_metadata"):
                state["extracted_metadata"] = {}
            
            state["extracted_metadata"]["image_format"] = image.format
            state["extracted_metadata"]["image_size"] = image.size
            state["extracted_metadata"]["image_mode"] = image.mode
            
            logger.info("Preprocessing completed successfully")
            
        except Exception as e:
            error_msg = f"Preprocessing failed: {str(e)}"
            logger.error(error_msg)
            
            if not state.get("errors"):
                state["errors"] = []
            
            state["errors"].append({
                "node": "preprocess",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            # Set fallback mode if preprocessing fails
            state["fallback_mode"] = True
        
        return state
    
    async def validate_input_node(self, state: IngestionState) -> IngestionState:
        """
        Validate input data before processing.
        
        This node ensures all required fields are present and valid
        before the main processing pipeline begins.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Validated state
        @rtype: IngestionState
        """
        logger.info("Validating input")
        
        try:
            # Check required fields
            if not state.get("image_bytes"):
                raise ValueError("image_bytes is required")
            
            if not state.get("source_type"):
                state["source_type"] = "poster"  # Default
                logger.info("Using default source_type: poster")
            
            # Validate source type
            valid_sources = ["poster", "scrape", "manual"]
            if state["source_type"] not in valid_sources:
                raise ValueError(f"Invalid source_type: {state['source_type']}")
            
            # Initialize tracking fields
            if not state.get("errors"):
                state["errors"] = []
            
            if not state.get("retry_count"):
                state["retry_count"] = 0
            
            if not state.get("created_at"):
                state["created_at"] = datetime.now()
            
            state["fallback_mode"] = False
            state["requires_manual_review"] = False
            state["is_duplicate"] = False
            
            logger.info("Input validation successful")
            
        except Exception as e:
            error_msg = f"Input validation failed: {str(e)}"
            logger.error(error_msg)
            
            state["errors"].append({
                "node": "validate_input",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            state["requires_manual_review"] = True
        
        return state
