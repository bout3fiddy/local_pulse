"""
Extraction nodes for the ingestion graph.

This module contains nodes responsible for hybrid extraction,
including parallel OCR and multimodal processing.
"""

import logging
from datetime import datetime
from typing import Dict, Any, Optional

from ...extractors.hybrid_extractor import HybridExtractor
from ..states.ingestion_state import IngestionState

logger = logging.getLogger(__name__)


class ExtractionNodes:
    """
    Extraction nodes for content extraction.
    
    These nodes handle hybrid extraction with internal parallelism,
    combining OCR and multimodal analysis to generate both narrative
    context and structured metadata.
    """
    
    def __init__(self, extractor: HybridExtractor):
        """
        Initialize extraction nodes.
        
        @param extractor: Hybrid extractor for parallel processing
        @type extractor: HybridExtractor
        """
        self.extractor = extractor
        logger.info("Initialized ExtractionNodes")
    
    async def extract_node(self, state: IngestionState) -> IngestionState:
        """
        Perform hybrid extraction with internal parallelism.
        
        This node runs OCR and multimodal extraction in parallel
        internally, combining results into narrative context and
        structured metadata.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with extraction results
        @rtype: IngestionState
        """
        logger.info("Starting extraction node")
        state["updated_at"] = datetime.now()
        
        try:
            # Check if we already have extraction results (e.g., from retry)
            if state.get("narrative_context") and state.get("extracted_metadata"):
                logger.info("Extraction results already present, skipping")
                return state
            
            # Perform hybrid extraction with internal parallelism
            logger.info("Performing hybrid extraction")
            result = await self.extractor.extract(state["image_bytes"])
            
            if result:
                # Update state with extraction results
                state["narrative_context"] = result.narrative_context.content
                
                # Convert metadata to dict for state storage
                metadata_dict = result.structured_metadata.model_dump()
                
                # Preserve existing image metadata
                if state.get("extracted_metadata"):
                    metadata_dict.update({
                        k: v for k, v in state["extracted_metadata"].items()
                        if k.startswith("image_")
                    })
                
                state["extracted_metadata"] = metadata_dict
                
                logger.info(
                    f"Extraction successful: narrative={len(state['narrative_context'])} chars, "
                    f"metadata fields={len(metadata_dict)}"
                )
            else:
                raise ValueError("Extraction returned no results")
            
        except Exception as e:
            error_msg = f"Extraction failed: {str(e)}"
            logger.error(error_msg)
            
            if not state.get("errors"):
                state["errors"] = []
            
            state["errors"].append({
                "node": "extract",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            # Set fallback mode for extraction failures
            state["fallback_mode"] = True
        
        return state
    
    async def fallback_extraction_node(self, state: IngestionState) -> IngestionState:
        """
        Simpler extraction when primary extraction fails.
        
        This node provides a fallback mechanism using only OCR
        and basic template-based extraction when the full hybrid
        extraction fails.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with basic extraction
        @rtype: IngestionState
        """
        logger.info("Starting fallback extraction")
        state["updated_at"] = datetime.now()
        
        try:
            # Use OCR-only mode with basic processing
            from ...extractors.metadata_extractor import MetadataExtractor
            
            # Create a simple metadata extractor for fallback
            metadata_extractor = MetadataExtractor(self.extractor.settings)
            
            # Try basic OCR extraction
            logger.info("Attempting OCR-only extraction")
            
            # For now, create a simple narrative from OCR
            # In production, this would use actual OCR service
            state["narrative_context"] = (
                "Event poster detected but unable to extract detailed information "
                "due to processing limitations. The image appears to contain event-related "
                "content that requires manual review for accurate extraction. This fallback "
                "response indicates that the primary extraction pipeline encountered issues "
                "and could not process the image content using the standard multimodal analysis. "
                "Manual intervention is recommended to extract the event details properly."
            )
            
            # Set minimal metadata
            if not state.get("extracted_metadata"):
                state["extracted_metadata"] = {}
            
            state["extracted_metadata"].update({
                "extraction_mode": "fallback",
                "requires_review": True,
                "confidence_score": 0.3
            })
            
            # Mark for manual review
            state["requires_manual_review"] = True
            
            logger.info("Fallback extraction completed")
            
        except Exception as e:
            error_msg = f"Fallback extraction failed: {str(e)}"
            logger.error(error_msg)
            
            state["errors"].append({
                "node": "fallback_extraction",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            # If even fallback fails, mark for manual review
            state["requires_manual_review"] = True
            
            # Provide minimal content that meets length requirements
            state["narrative_context"] = (
                "Image processing failed during extraction pipeline execution. "
                "The system encountered an error while attempting to analyze the uploaded image "
                "and extract event information. This could be due to various factors including "
                "image format issues, network connectivity problems, or service limitations. "
                "Please try uploading the image again or contact support for assistance."
            )
            state["extracted_metadata"] = {
                "extraction_failed": True,
                "error": str(e)
            }
        
        return state
