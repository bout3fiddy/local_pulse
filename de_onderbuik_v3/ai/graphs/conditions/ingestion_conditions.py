"""
Condition functions for the ingestion graph.

This module contains functions that determine graph flow
based on state conditions.
"""

import logging
from typing import Literal

from ..states.ingestion_state import IngestionState

logger = logging.getLogger(__name__)


def should_check_duplicates(state: IngestionState) -> str:
    """
    Determine next node after extraction based on state.
    
    This condition function routes the graph flow based on
    extraction results and error conditions.
    
    @param state: Current ingestion state
    @type state: IngestionState
    @return: Next node name
    @rtype: str
    """
    logger.debug("Evaluating should_check_duplicates condition")
    
    # Check for errors that need handling
    if state.get("errors") and len(state["errors"]) > 0:
        last_error = state["errors"][-1]
        
        # Don't retry if we've exceeded max attempts
        if state.get("retry_count", 0) >= 3:
            logger.info("Max retries exceeded, requiring manual review")
            return "validation_error"
        
        logger.info(f"Routing to error handler due to: {last_error.get('node')}")
        return "error_handler"
    
    # Check if extraction failed completely
    if not state.get("narrative_context") or not state.get("extracted_metadata"):
        logger.info("Extraction incomplete, routing to fallback")
        return "fallback_extraction"
    
    # Check if we're in fallback mode
    if state.get("fallback_mode"):
        logger.info("In fallback mode, skipping deduplication")
        return "generate_embeddings"
    
    # Normal flow: proceed to embedding generation
    logger.info("Extraction successful, proceeding to embeddings")
    return "generate_embeddings"


def duplicate_decision(state: IngestionState) -> str:
    """
    Determine action based on duplicate detection results.
    
    This condition function routes based on whether duplicate
    content was detected and the similarity score.
    
    @param state: Current ingestion state
    @type state: IngestionState
    @return: Next node name or END
    @rtype: str
    """
    logger.debug("Evaluating duplicate_decision condition")
    
    if not state.get("is_duplicate"):
        logger.info("No duplicate found, storing new content")
        return "store_new"
    
    similarity_score = state.get("similarity_score", 0)
    
    if similarity_score > 0.95:
        logger.info(f"Exact duplicate found (score={similarity_score}), returning existing")
        return "return_existing"
    else:
        logger.info(f"Similar content found (score={similarity_score}), merging contexts")
        return "merge_contexts"


def error_recovery_decision(state: IngestionState) -> str:
    """
    Determine recovery strategy after error handling.
    
    This condition function decides whether to retry, fallback,
    or mark for manual review based on error handling results.
    
    @param state: Current ingestion state
    @type state: IngestionState
    @return: Next node name
    @rtype: str
    """
    logger.debug("Evaluating error_recovery_decision")
    
    # Check if manual review is required
    if state.get("requires_manual_review"):
        logger.info("Manual review required, ending flow")
        return "END"
    
    # Check retry count
    retry_count = state.get("retry_count", 0)
    
    if retry_count > 0 and retry_count <= 3:
        # Determine which node to retry based on last error
        if state.get("errors"):
            last_error_node = state["errors"][-1].get("node", "")
            
            if last_error_node == "extract":
                if state.get("fallback_mode"):
                    logger.info("Retrying with fallback extraction")
                    return "fallback_extraction"
                else:
                    logger.info("Retrying extraction")
                    return "extract"
            elif last_error_node == "storage":
                logger.info("Retrying storage")
                return "store"
            elif last_error_node == "deduplication":
                logger.info("Skipping deduplication after error")
                return "store"
    
    # Default: try fallback extraction
    logger.info("Attempting fallback extraction after error")
    return "fallback_extraction"


def should_queue_enrichment(state: IngestionState) -> str:
    """
    Determine whether to queue enrichment job.
    
    This condition function checks if enrichment should be
    queued based on successful storage and content quality.
    
    @param state: Current ingestion state
    @type state: IngestionState
    @return: Next node name or END
    @rtype: str
    """
    logger.debug("Evaluating should_queue_enrichment")
    
    # Skip enrichment if no document was stored
    if not state.get("context_document_id"):
        logger.info("No document stored, skipping enrichment")
        return "END"
    
    # Skip enrichment for manual review items
    if state.get("requires_manual_review"):
        logger.info("Manual review required, skipping enrichment")
        return "END"
    
    # Skip enrichment for exact duplicates
    if state.get("is_duplicate") and state.get("similarity_score", 0) > 0.95:
        logger.info("Exact duplicate, skipping enrichment")
        return "END"
    
    # Queue enrichment for new or merged content
    logger.info("Queueing enrichment job")
    return "queue_enrichment"
