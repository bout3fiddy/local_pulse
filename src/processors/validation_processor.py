"""
Validation and Aggregation Processor

This module handles the final validation and aggregation step of the hybrid pipeline.
It filters out failed extractions and compiles a final list of valid events according
to the specified validation rules.
"""

from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class ValidationProcessor:
    """
    Handles validation and aggregation of extracted event data.
    
    Following the hybrid pipeline specification:
    - Apply validation rule: if (eventName && (date.iso_8601 || venue.name)) { keep }
    - Filter out failed extractions
    - Compile final list of valid events
    """
    
    def __init__(self, 
                 require_event_name: bool = True,
                 require_date_or_venue: bool = True,
                 min_confidence_score: float = 0.3):
        """
        Initialize the validation processor.
        
        Args:
            require_event_name: Whether event name is required for validation
            require_date_or_venue: Whether date OR venue is required
            min_confidence_score: Minimum confidence score for acceptance
        """
        self.require_event_name = require_event_name
        self.require_date_or_venue = require_date_or_venue
        self.min_confidence_score = min_confidence_score
        
    def validate_and_aggregate(self, event_data_list: List[Optional[Dict[str, Any]]]) -> Dict[str, Any]:
        """
        Validate and aggregate extracted event data.
        
        Args:
            event_data_list: List of extracted event data (may contain None values)
            
        Returns:
            Dictionary containing validation results and final event list
        """
        try:
            logger.info(f"Starting validation of {len(event_data_list)} extracted events")
            
            # Filter out None values
            valid_extractions = [event for event in event_data_list if event is not None]
            
            # Apply validation rules
            validated_events = []
            validation_stats = {
                "total_processed": len(event_data_list),
                "successful_extractions": len(valid_extractions),
                "failed_extractions": len(event_data_list) - len(valid_extractions),
                "passed_validation": 0,
                "failed_validation": 0,
                "validation_failures": []
            }
            
            for i, event_data in enumerate(valid_extractions):
                validation_result = self._validate_single_event(event_data, i)
                
                if validation_result["is_valid"]:
                    # Add validation metadata
                    enhanced_event = event_data.copy()
                    enhanced_event["validation_passed"] = True
                    enhanced_event["validation_score"] = validation_result["score"]
                    
                    validated_events.append(enhanced_event)
                    validation_stats["passed_validation"] += 1
                else:
                    validation_stats["failed_validation"] += 1
                    validation_stats["validation_failures"].append({
                        "event_index": i,
                        "reason": validation_result["reason"],
                        "event_name": event_data.get("eventName", "Unknown")
                    })
            
            # Create final result
            result = {
                "events": validated_events,
                "validation_stats": validation_stats,
                "total_valid_events": len(validated_events),
                "success_rate": len(validated_events) / len(event_data_list) if event_data_list else 0.0
            }
            
            logger.info(f"Validation completed: {len(validated_events)} valid events from {len(event_data_list)} processed")
            
            return result
            
        except Exception as e:
            logger.error(f"Error in validation and aggregation: {e}")
            return {
                "events": [],
                "validation_stats": {
                    "total_processed": len(event_data_list),
                    "error": str(e)
                },
                "total_valid_events": 0,
                "success_rate": 0.0
            }
    
    def _validate_single_event(self, event_data: Dict[str, Any], index: int) -> Dict[str, Any]:
        """
        Validate a single event according to the hybrid pipeline rules.
        
        Args:
            event_data: Single event data dictionary
            index: Event index for logging
            
        Returns:
            Dictionary with validation result
        """
        try:
            validation_result = {
                "is_valid": False,
                "score": 0.0,
                "reason": "Unknown validation failure"
            }
            
            # Check minimum confidence score
            confidence = event_data.get("confidence", 0.0)
            if confidence < self.min_confidence_score:
                validation_result["reason"] = f"Confidence too low: {confidence} < {self.min_confidence_score}"
                return validation_result
            
            # Apply main validation rule: eventName && (date.iso_8601 || venue.name)
            event_name = event_data.get("eventName")
            date_iso = event_data.get("date", {}).get("iso_8601") if event_data.get("date") else None
            venue_name = event_data.get("venue", {}).get("name") if event_data.get("venue") else None
            
            # Check event name requirement
            if self.require_event_name and not event_name:
                validation_result["reason"] = "Missing event name"
                return validation_result
            
            # Check date OR venue requirement
            if self.require_date_or_venue and not (date_iso or venue_name):
                validation_result["reason"] = "Missing both date and venue information"
                return validation_result
            
            # Calculate validation score based on completeness
            score = self._calculate_validation_score(event_data)
            validation_result["score"] = score
            
            # Event passes validation
            validation_result["is_valid"] = True
            validation_result["reason"] = "Passed all validation checks"
            
            logger.debug(f"Event {index} passed validation with score {score:.2f}")
            
            return validation_result
            
        except Exception as e:
            logger.error(f"Error validating event {index}: {e}")
            return {
                "is_valid": False,
                "score": 0.0,
                "reason": f"Validation error: {str(e)}"
            }
    
    def _calculate_validation_score(self, event_data: Dict[str, Any]) -> float:
        """
        Calculate a validation score based on data completeness.
        
        Args:
            event_data: Event data dictionary
            
        Returns:
            Validation score between 0 and 1
        """
        try:
            score = 0.0
            max_score = 0.0
            
            # Core fields (required for validation)
            if event_data.get("eventName"):
                score += 0.3
            max_score += 0.3
            
            if event_data.get("date", {}).get("iso_8601"):
                score += 0.2
            max_score += 0.2
            
            if event_data.get("venue", {}).get("name"):
                score += 0.2
            max_score += 0.2
            
            # Additional valuable fields
            if event_data.get("artists") and len(event_data["artists"]) > 0:
                score += 0.1
            max_score += 0.1
            
            if event_data.get("time", {}).get("iso_24h"):
                score += 0.05
            max_score += 0.05
            
            if event_data.get("venue", {}).get("address"):
                score += 0.05
            max_score += 0.05
            
            if event_data.get("qrCodeURL"):
                score += 0.05
            max_score += 0.05
            
            if event_data.get("fullExtractedText") and len(event_data["fullExtractedText"]) > 50:
                score += 0.05
            max_score += 0.05
            
            return score / max_score if max_score > 0 else 0.0
            
        except Exception as e:
            logger.error(f"Error calculating validation score: {e}")
            return 0.0
    
    def get_validation_summary(self, validation_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Get a summary of validation results for reporting.
        
        Args:
            validation_result: Result from validate_and_aggregate
            
        Returns:
            Summary dictionary
        """
        try:
            stats = validation_result.get("validation_stats", {})
            
            summary = {
                "total_events_processed": stats.get("total_processed", 0),
                "successful_extractions": stats.get("successful_extractions", 0),
                "failed_extractions": stats.get("failed_extractions", 0),
                "passed_validation": stats.get("passed_validation", 0),
                "failed_validation": stats.get("failed_validation", 0),
                "final_valid_events": validation_result.get("total_valid_events", 0),
                "overall_success_rate": validation_result.get("success_rate", 0.0),
                "validation_success_rate": (
                    stats.get("passed_validation", 0) / stats.get("successful_extractions", 1)
                    if stats.get("successful_extractions", 0) > 0 else 0.0
                )
            }
            
            # Add failure reasons if any
            failures = stats.get("validation_failures", [])
            if failures:
                failure_reasons = {}
                for failure in failures:
                    reason = failure.get("reason", "Unknown")
                    failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
                summary["failure_reasons"] = failure_reasons
            
            return summary
            
        except Exception as e:
            logger.error(f"Error creating validation summary: {e}")
            return {"error": str(e)}
    
    def get_processor_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the validation processor configuration.
        
        Returns:
            Dictionary with processor statistics
        """
        return {
            "require_event_name": self.require_event_name,
            "require_date_or_venue": self.require_date_or_venue,
            "min_confidence_score": self.min_confidence_score,
            "validation_rules": [
                "eventName required" if self.require_event_name else "eventName optional",
                "date OR venue required" if self.require_date_or_venue else "date AND venue optional",
                f"minimum confidence: {self.min_confidence_score}"
            ]
        }
