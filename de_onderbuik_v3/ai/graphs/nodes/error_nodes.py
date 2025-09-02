"""
Error handling nodes for the ingestion graph.

This module contains nodes responsible for error handling,
retry logic, and fallback strategies.
"""

import logging
import asyncio
from datetime import datetime
from typing import Dict, Any, Optional

from ..states.ingestion_state import IngestionState

logger = logging.getLogger(__name__)


class ErrorNodes:
    """
    Error handling nodes for resilient processing.
    
    These nodes handle various error scenarios including
    rate limiting, timeouts, and general failures with
    appropriate retry and fallback strategies.
    """
    
    def __init__(
        self,
        max_retries: int = 3,
        backoff_multiplier: float = 2.0
    ):
        """
        Initialize error handling nodes.
        
        @param max_retries: Maximum number of retry attempts
        @type max_retries: int
        @param backoff_multiplier: Exponential backoff multiplier
        @type backoff_multiplier: float
        """
        self.max_retries = max_retries
        self.backoff_multiplier = backoff_multiplier
        logger.info(f"Initialized ErrorNodes with max_retries={max_retries}")
    
    async def error_handler_node(self, state: IngestionState) -> IngestionState:
        """
        Central error handling with categorization and recovery.
        
        This node analyzes errors and determines the appropriate
        recovery strategy based on error type and retry count.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with error handling decision
        @rtype: IngestionState
        """
        logger.info("Starting error handler")
        state["updated_at"] = datetime.now()
        
        if not state.get("errors"):
            logger.warning("Error handler called but no errors found")
            return state
        
        # Get most recent error
        recent_error = state["errors"][-1]
        error_msg = recent_error.get("error", "").lower()
        
        logger.info(f"Handling error: {recent_error}")
        
        # Categorize and handle error
        if "rate_limit" in error_msg or "429" in error_msg:
            return await self._handle_rate_limit(state)
        elif "timeout" in error_msg or "timed out" in error_msg:
            return await self._handle_timeout(state)
        elif "connection" in error_msg or "network" in error_msg:
            return await self._handle_network_error(state)
        else:
            return await self._handle_generic_error(state)
    
    async def _handle_rate_limit(self, state: IngestionState) -> IngestionState:
        """
        Handle rate limiting errors with exponential backoff.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state after handling
        @rtype: IngestionState
        """
        logger.info("Handling rate limit error")
        
        if state.get("retry_count", 0) < self.max_retries:
            # Calculate backoff delay
            delay = self.backoff_multiplier ** state.get("retry_count", 0)
            logger.info(f"Rate limited, waiting {delay} seconds before retry")
            
            await asyncio.sleep(delay)
            
            state["retry_count"] = state.get("retry_count", 0) + 1
            logger.info(f"Retry attempt {state['retry_count']}")
        else:
            logger.error("Max retries exceeded for rate limit")
            state["requires_manual_review"] = True
        
        return state
    
    async def _handle_timeout(self, state: IngestionState) -> IngestionState:
        """
        Handle timeout errors by switching to simpler processing.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with fallback mode
        @rtype: IngestionState
        """
        logger.info("Handling timeout error")
        
        # Switch to fallback mode for simpler processing
        state["fallback_mode"] = True
        
        if state.get("retry_count", 0) < 2:  # Fewer retries for timeouts
            state["retry_count"] = state.get("retry_count", 0) + 1
            logger.info(f"Timeout retry {state['retry_count']} with fallback mode")
        else:
            logger.error("Timeout persists after retries")
            state["requires_manual_review"] = True
        
        return state
    
    async def _handle_network_error(self, state: IngestionState) -> IngestionState:
        """
        Handle network-related errors with retry.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state after handling
        @rtype: IngestionState
        """
        logger.info("Handling network error")
        
        if state.get("retry_count", 0) < self.max_retries:
            # Short delay for network issues
            await asyncio.sleep(1)
            
            state["retry_count"] = state.get("retry_count", 0) + 1
            logger.info(f"Network error retry {state['retry_count']}")
        else:
            logger.error("Network error persists after retries")
            state["requires_manual_review"] = True
        
        return state
    
    async def _handle_generic_error(self, state: IngestionState) -> IngestionState:
        """
        Handle generic errors with standard retry logic.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state after handling
        @rtype: IngestionState
        """
        logger.info("Handling generic error")
        
        if state.get("retry_count", 0) < self.max_retries:
            state["retry_count"] = state.get("retry_count", 0) + 1
            logger.info(f"Generic error retry {state['retry_count']}")
        else:
            logger.error("Max retries exceeded for generic error")
            state["requires_manual_review"] = True
            
            # Store for manual review
            await self._store_failed_ingestion(state)
        
        return state
    
    async def _store_failed_ingestion(self, state: IngestionState) -> None:
        """
        Store failed ingestion for manual review.
        
        @param state: Failed ingestion state
        @type state: IngestionState
        """
        logger.info("Storing failed ingestion for manual review")
        
        # In production, this would store to a dead letter queue
        # or failed ingestion collection in Firestore
        failed_record = {
            "image_hash": state.get("image_hash"),
            "source_type": state.get("source_type"),
            "user_id": state.get("user_id"),
            "errors": state.get("errors"),
            "retry_count": state.get("retry_count"),
            "timestamp": datetime.now().isoformat()
        }
        
        logger.info(f"Failed ingestion stored: {failed_record}")
    
    async def validation_error_node(self, state: IngestionState) -> IngestionState:
        """
        Handle validation errors in extracted data.
        
        This node handles cases where extraction succeeded but
        validation of the extracted data failed.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state after validation error handling
        @rtype: IngestionState
        """
        logger.info("Handling validation error")
        state["updated_at"] = datetime.now()
        
        # Log validation issues
        if state.get("extracted_metadata"):
            metadata = state["extracted_metadata"]
            
            # Check for missing required fields
            required_fields = ["venue_name", "city"]
            missing = [f for f in required_fields if not metadata.get(f)]
            
            if missing:
                logger.warning(f"Missing required fields: {missing}")
                
                # Add validation error
                if not state.get("errors"):
                    state["errors"] = []
                
                state["errors"].append({
                    "node": "validation",
                    "error": f"Missing required fields: {missing}",
                    "timestamp": datetime.now().isoformat()
                })
        
        # Mark for review if critical fields are missing
        if state.get("errors"):
            state["requires_manual_review"] = True
        
        return state
