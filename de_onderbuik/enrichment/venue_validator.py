"""
Venue Validator - LLM-based Venue Relevance Validation

Purpose:
    Validates venue relevance using LLM to prevent irrelevant venue injection.
    Analyzes whether external venue data is actually relevant to the poster event
    instead of relying on simple similarity matching.

Critical Components:
    - VenueRelevanceValidator: Main venue validation implementation
    - Context-aware validation with poster and vision analysis
    - Confidence scoring for validation decisions
    - Structured reasoning for validation results

Navigation Guide:
    1. VenueRelevanceValidator.validate_venue_relevance() for main validation
    2. validate_venue_relevance_with_context() for context-aware validation
    3. validate_multiple_venues() for batch validation
    4. get_validation_summary() for validation results analysis

Design Decisions:
    - LLM-based validation instead of similarity matching
    - Context-aware validation using poster and vision data
    - Confidence scoring with structured reasoning
    - Graceful degradation when LLM is unavailable
    - Validation result caching to avoid redundant calls

Dependencies:
    - Used by: Enrichment providers for venue validation
    - Depends on: OpenRouter client for LLM validation
    - External: OpenRouter API for LLM-based validation

Example Usage:
    validator = VenueRelevanceValidator(openrouter_client)
    result = validator.validate_venue_relevance("TivoliVredenburg", "LOOSE ENDS festival", vision_context)

Performance Notes:
    - Validation: ~1-2 seconds per venue
    - Memory usage: ~1-3MB per validation request
    - Caching: Reduces redundant validation calls
    - Batch processing for multiple venues recommended
"""

import logging
import hashlib
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime

from de_onderbuik.core.openrouter import OpenRouterClient
from de_onderbuik.enrichment.contracts import EntityData

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

@dataclass
class ValidationResult:
    """Result of venue relevance validation."""
    venue_name: str
    is_relevant: bool
    confidence: float
    reasoning: str
    context_used: str
    validation_method: str
    processing_time: float
    validation_id: str = field(default_factory=lambda: datetime.now().isoformat())

@dataclass
class ValidationBatch:
    """Batch of validation results with summary statistics."""
    results: List[ValidationResult]
    batch_id: str = field(default_factory=lambda: datetime.now().isoformat())
    total_venues: int = 0
    relevant_venues: int = 0
    irrelevant_venues: int = 0
    average_confidence: float = 0.0
    processing_time: float = 0.0

# ============================================================================
# VALIDATION PROMPT
# ============================================================================

VENUE_VALIDATION_PROMPT = """
Analyze whether this external venue is actually relevant to the event shown in this poster.

EXTERNAL VENUE TO VALIDATE: {external_venue}

POSTER CONTENT:
{poster_content}

{vision_context_section}

{location_context_section}

VALIDATION TASK:
Determine if this external venue is actually related to the event in the poster.

ANALYSIS CONSIDERATIONS:
- Does the venue name appear in the poster content?
- Does the venue type match the event type (e.g., music venue for concerts)?
- Is the venue location consistent with the poster location context?
- Could this be the same venue mentioned differently?
- Is there any evidence suggesting this venue is related to the event?
- Consider venue characteristics: size, type, typical events hosted

VISUAL CONTEXT INDICATORS:
- Event type and style (formal, casual, underground, mainstream)
- Venue appearance and characteristics in the poster
- Location indicators in the image (city skyline, landmarks)
- Event scale and production level

RESPONSE REQUIREMENTS:
Return a JSON object with this exact structure:
{{
    "is_relevant": true/false,
    "confidence": 0.0-1.0,
    "reasoning": "Detailed explanation of why the venue is or isn't relevant",
    "context_used": "List of context sources that influenced the decision",
    "venue_match_factors": {{
        "name_similarity": 0.0-1.0,
        "location_consistency": 0.0-1.0,
        "type_compatibility": 0.0-1.0,
        "context_relevance": 0.0-1.0
    }}
}}

DECISION CRITERIA:
- High confidence (>0.8): Strong evidence of relevance or irrelevance
- Medium confidence (0.5-0.8): Some evidence but not conclusive
- Low confidence (<0.5): Insufficient evidence, assume irrelevant

Be conservative: if uncertain, mark as irrelevant to avoid incorrect venue injection.
"""

# ============================================================================
# IMPLEMENTATION
# ============================================================================

class VenueRelevanceValidator:
    """
    LLM-based venue relevance validation service.

    Uses context-aware LLM analysis to determine if external venue data
    is actually relevant to the poster event, preventing irrelevant venue injection.
    """

    def __init__(self, openrouter_client: Optional[OpenRouterClient]):
        """
        Initialize venue validator.

        @param openrouter_client: OpenRouter client for LLM validation
        """
        self.client = openrouter_client
        self.logger = logging.getLogger(f"{__name__}.VenueValidator")
        self.validation_cache = {}  # Cache for validation results

        if not self.client:
            error_msg = "OpenRouter client not available - venue validation cannot function without it"
            self.logger.error(error_msg)
            self.logger.error("This is a critical error that prevents proper venue validation.")
            self.logger.error("Please ensure OpenRouter client is properly initialized before using venue validation.")
            raise SystemExit(f"CRITICAL: {error_msg}")

    def validate_venue_relevance(
        self,
        external_venue: str,
        poster_content: str,
        vision_context: str = "",
        location_context: str = ""
    ) -> ValidationResult:
        """
        Validate if an external venue is relevant to the poster event.

        @param external_venue: Venue name from external data sources
        @param poster_content: Text extracted from the poster
        @param vision_context: Visual analysis context from poster
        @param location_context: Location context from poster analysis
        @return: Validation result with confidence and reasoning
        """
        if not external_venue or not external_venue.strip():
            return ValidationResult(
                venue_name=external_venue,
                is_relevant=False,
                confidence=0.0,
                reasoning="Empty venue name provided",
                context_used="none",
                validation_method="input_validation",
                processing_time=0.0
            )

        if not self.client:
            error_msg = "OpenRouter client not available during venue validation - this should not happen"
            self.logger.error(error_msg)
            self.logger.error("VenueRelevanceValidator was initialized with None client but is being used")
            raise SystemExit(f"CRITICAL: {error_msg}")

        # Check cache first
        cache_key = self._generate_cache_key(external_venue, poster_content, vision_context, location_context)
        if cache_key in self.validation_cache:
            cached_result = self.validation_cache[cache_key]
            self.logger.debug(f"Using cached validation result for venue: {external_venue}")
            return cached_result

        try:
            self.logger.info(f"Validating venue relevance with LLM: {external_venue}")

            # Build context sections
            vision_section = f"VISUAL CONTEXT FROM POSTER:\n{vision_context}\n\n" if vision_context else ""
            location_section = f"LOCATION CONTEXT:\n{location_context}\n\n" if location_context else ""

            prompt = VENUE_VALIDATION_PROMPT.format(
                external_venue=external_venue,
                poster_content=poster_content,
                vision_context_section=vision_section,
                location_context_section=location_section
            )

            import time
            start_time = time.time()
            response = self.client.generate_text(
                prompt,
                max_tokens=1024,
                temperature=0.1
            )
            processing_time = time.time() - start_time

            # Parse response
            result = self._parse_validation_response(response, external_venue, processing_time)

            # Cache result
            self.validation_cache[cache_key] = result

            self.logger.info(f"Validated venue '{external_venue}': relevant={result.is_relevant}, confidence={result.confidence:.2f}")
            return result

        except Exception as e:
            error_msg = f"CRITICAL: Venue validation failed for {external_venue}: {e}. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg) from e

    def validate_multiple_venues(
        self,
        external_venues: List[str],
        poster_content: str,
        vision_context: str = "",
        location_context: str = ""
    ) -> ValidationBatch:
        """
        Validate multiple venues for relevance using batch processing.

        @param external_venues: List of venue names to validate
        @param poster_content: Text extracted from the poster
        @param vision_context: Visual analysis context from poster
        @param location_context: Location context from poster analysis
        @return: Batch validation results with summary
        """
        if not external_venues:
            return ValidationBatch(results=[], total_venues=0)

        if not self.client:
            error_msg = "CRITICAL: OpenRouter not available for batch venue validation. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg)

        self.logger.info(f"Batch validating {len(external_venues)} venues with single LLM call")

        import time
        start_time = time.time()

        try:
            # Build context sections
            vision_section = f"\nVISUAL CONTEXT:\n{vision_context}" if vision_context else ""
            location_section = f"\nLOCATION CONTEXT:\n{location_context}" if location_context else ""

            # Create batch prompt
            venues_list = "\n".join([f"{i+1}. {venue}" for i, venue in enumerate(external_venues)])

            batch_prompt = f"""
Analyze each of the following external venues and determine if they are actually relevant to the event shown in this poster.

VENUES TO VALIDATE:
{venues_list}

POSTER CONTENT:
{poster_content}
{vision_section}
{location_section}

VALIDATION TASK:
For each venue, determine if it is actually related to the event in the poster.

ANALYSIS CONSIDERATIONS:
- Does the venue name appear in the poster content?
- Does the venue type match the event type (e.g., music venue for concerts)?
- Is the venue location consistent with the poster location context?
- Could this be the same venue mentioned differently?
- Is there any evidence suggesting this venue is related to the event?
- Consider venue characteristics: size, type, typical events hosted

VISUAL CONTEXT INDICATORS:
- Event type and style (formal, casual, underground, mainstream)
- Venue appearance and characteristics in the poster
- Location indicators in the image (city skyline, landmarks)
- Event scale and production level

RESPONSE REQUIREMENTS:
Return a JSON object with this exact structure:
{{
    "venues": [
        {{
            "venue": "Venue Name",
            "is_relevant": true/false,
            "confidence": 0.0-1.0,
            "reasoning": "Detailed explanation of why the venue is or isn't relevant",
            "context_used": "List of context sources that influenced the decision",
            "venue_match_factors": {{
                "name_similarity": 0.0-1.0,
                "location_consistency": 0.0-1.0,
                "type_compatibility": 0.0-1.0,
                "context_relevance": 0.0-1.0
            }}
        }},
        ...
    ]
}}

DECISION CRITERIA:
- High confidence (>0.8): Strong evidence of relevance or irrelevance
- Medium confidence (0.5-0.8): Some evidence but not conclusive
- Low confidence (<0.5): Insufficient evidence, assume irrelevant

Be conservative: if uncertain, mark as irrelevant to avoid incorrect venue injection.
"""

            response = self.client.generate_text(
                batch_prompt,
                max_tokens=2048,
                temperature=0.1
            )

            # Parse batch response
            results = []
            try:
                import json
                import re

                # Try to extract JSON from response
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group()
                    result_data = json.loads(json_str)

                    if 'venues' in result_data:
                        for item in result_data['venues']:
                            venue_name = item.get('venue', '')
                            # Find matching venue name
                            matching_venue = None
                            for venue in external_venues:
                                if venue.lower() == venue_name.lower():
                                    matching_venue = venue
                                    break

                            if matching_venue:
                                # Create ValidationResult from batch response
                                validation_result = ValidationResult(
                                    external_venue=matching_venue,
                                    is_relevant=item.get('is_relevant', False),
                                    confidence=item.get('confidence', 0.0),
                                    reasoning=item.get('reasoning', ''),
                                    context_used=item.get('context_used', ''),
                                    validation_method='batch_llm_context_aware',
                                    venue_match_factors=item.get('venue_match_factors', {}),
                                    processing_time=0.0  # Will be calculated overall
                                )
                                results.append(validation_result)

                # If parsing failed, create fallback results
                if not results:
                    for venue in external_venues:
                        results.append(ValidationResult(
                            external_venue=venue,
                            is_relevant=False,
                            confidence=0.0,
                            reasoning='Batch validation failed',
                            context_used='none',
                            validation_method='fallback',
                            venue_match_factors={},
                            processing_time=0.0
                        ))

            except Exception as e:
                self.logger.warning(f"Failed to parse batch validation response: {e}")
                # Create fallback results
                for venue in external_venues:
                    results.append(ValidationResult(
                        external_venue=venue,
                        is_relevant=False,
                        confidence=0.0,
                        reasoning='Batch validation parsing failed',
                        context_used='none',
                        validation_method='fallback',
                        venue_match_factors={},
                        processing_time=0.0
                    ))

            processing_time = time.time() - start_time

            # Calculate summary statistics
            relevant_count = sum(1 for r in results if r.is_relevant)
            irrelevant_count = len(results) - relevant_count
            avg_confidence = sum(r.confidence for r in results) / len(results) if results else 0.0

            batch = ValidationBatch(
                results=results,
                total_venues=len(results),
                relevant_venues=relevant_count,
                irrelevant_venues=irrelevant_count,
                average_confidence=avg_confidence,
                processing_time=processing_time
            )

            self.logger.info(f"Batch validation complete: {relevant_count}/{len(results)} relevant venues")
            return batch

        except Exception as e:
            error_msg = f"CRITICAL: Batch venue validation failed: {e}. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg) from e

    def _parse_validation_response(self, response: str, venue_name: str, processing_time: float) -> ValidationResult:
        """Parse LLM response for venue validation."""
        try:
            import json
            import re

            # Try to extract JSON from response
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                json_str = json_match.group()
                result_data = json.loads(json_str)

                # Validate required fields
                if 'is_relevant' in result_data and 'confidence' in result_data:
                    return ValidationResult(
                        venue_name=venue_name,
                        is_relevant=bool(result_data['is_relevant']),
                        confidence=float(result_data['confidence']),
                        reasoning=result_data.get('reasoning', 'No reasoning provided'),
                        context_used=result_data.get('context_used', 'unknown'),
                        validation_method='llm_context_aware',
                        processing_time=processing_time
                    )

            # Fallback parsing
            return self._parse_text_response(response, venue_name, processing_time)

        except Exception as e:
            self.logger.warning(f"Failed to parse validation response: {e}")
            return self._parse_text_response(response, venue_name, processing_time)

    def _parse_text_response(self, response: str, venue_name: str, processing_time: float) -> ValidationResult:
        """Parse non-JSON validation response."""
        response_lower = response.lower()

        # Look for relevance indicators
        positive_indicators = [
            'relevant', 'related', 'matches', 'consistent', 'appropriate',
            'suitable', 'correct venue', 'same location'
        ]

        negative_indicators = [
            'irrelevant', 'unrelated', 'different', 'inconsistent',
            'wrong venue', 'not related', 'different location'
        ]

        positive_score = sum(1 for indicator in positive_indicators if indicator in response_lower)
        negative_score = sum(1 for indicator in negative_indicators if indicator in response_lower)

        if positive_score > negative_score:
            is_relevant = True
            confidence = min(positive_score * 0.2, 0.7)
            reasoning = f"Found {positive_score} relevance indicators in response"
        elif negative_score > positive_score:
            is_relevant = False
            confidence = min(negative_score * 0.2, 0.7)
            reasoning = f"Found {negative_score} irrelevance indicators in response"
        else:
            is_relevant = False
            confidence = 0.3
            reasoning = "No clear relevance indicators found, assuming irrelevant"

        return ValidationResult(
            venue_name=venue_name,
            is_relevant=is_relevant,
            confidence=confidence,
            reasoning=reasoning,
            context_used='partial',
            validation_method='text_parsing_fallback',
            processing_time=processing_time
        )

    def _fallback_validation(self, venue_name: str, poster_content: str, vision_context: str) -> ValidationResult:
        """Fallback validation when LLM is not available."""
        # Simple keyword-based validation
        poster_lower = poster_content.lower()
        venue_lower = venue_name.lower()

        # Check if venue name appears in poster
        name_similarity = 1.0 if venue_lower in poster_lower else 0.0

        # Check for common venue types in poster
        venue_types = ['club', 'theater', 'hall', 'venue', 'bar', 'cafe', 'arena']
        has_venue_context = any(vtype in poster_lower for vtype in venue_types)

        # Basic heuristic scoring
        if name_similarity > 0.5:
            confidence = 0.6
            reasoning = "Venue name found in poster content"
        elif has_venue_context:
            confidence = 0.4
            reasoning = "Poster mentions venue context but no exact match"
        else:
            confidence = 0.2
            reasoning = "No clear venue connection found"

        return ValidationResult(
            venue_name=venue_name,
            is_relevant=name_similarity > 0.5,
            confidence=confidence,
            reasoning=reasoning,
            context_used='poster_text',
            validation_method='keyword_fallback',
            processing_time=0.0
        )

    def _generate_cache_key(self, venue: str, poster: str, vision: str, location: str) -> str:
        """Generate cache key for validation results."""
        content = f"{venue}|{poster[:100]}|{vision[:100]}|{location[:50]}"
        return hashlib.md5(content.encode()).hexdigest()

    def get_validation_summary(self, batch: ValidationBatch) -> Dict[str, Any]:
        """Get summary statistics for validation batch."""
        return {
            'batch_id': batch.batch_id,
            'total_venues': batch.total_venues,
            'relevant_venues': batch.relevant_venues,
            'irrelevant_venues': batch.irrelevant_venues,
            'relevance_ratio': batch.relevant_venues / batch.total_venues if batch.total_venues > 0 else 0,
            'average_confidence': batch.average_confidence,
            'processing_time': batch.processing_time,
            'validation_methods': list(set(r.validation_method for r in batch.results)),
            'high_confidence_results': sum(1 for r in batch.results if r.confidence > 0.7)
        }
