"""
LLM synthesis of enrichment findings.

This module synthesizes search results into natural context additions
with semantic validation to ensure quality.

Key Features:
- LLM-based synthesis of search results
- Semantic similarity validation
- Quality assessment
- Natural language integration

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Validation prompt for assessing enrichment quality and value
# Model: "gemini-2.5-flash-lite" (cost-optimized model for quality validation)
# Input tokens: ~300-500 (prompt + original context sample + proposed addition)
# Output tokens: ~100-200 (JSON assessment with reasoning)
# Cost per query: ~$0.0002-0.0005 (low cost validation check)
# Used in: assess_enrichment() method in QualityValidator for validating additions
VALIDATION_PROMPT = """
Assess if this addition provides valuable new information to the context.

Original context (first 200 chars): {original_context}...

Proposed addition: {addition}

Return JSON with:
- is_valuable: true if addition provides new, relevant information
- is_redundant: true if information already exists in context
- is_relevant: true if addition relates to the event/entity
- confidence: 0-1 score
- reason: brief explanation
"""

# System prompt for validation providing quality assessment role
# Model: "gemini-2.5-flash-lite" (cost-optimized model for quality validation)
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in validation response above
# Cost per query: Included in validation cost above
# Used in: assess_enrichment() method to set the model's role as quality assessor
VALIDATION_SYSTEM_PROMPT = """You are an expert at assessing information value and relevance."""

# Synthesis prompt for converting search findings into natural narrative additions
# Model: synthesis task (thinking capability)
# Input tokens: ~600-1500 (prompt + original context + search findings)
# Output tokens: ~100-200 (2-3 sentences of enrichment)
# Cost per query: ~$0.0008-0.002 (moderate cost for quality synthesis)
# Used in: synthesize_findings() method for creating natural enrichments
SYNTHESIS_PROMPT = """
Add relevant information about {entity_name} to this context.

Original context:
{original_context}

Search findings about {entity_name} ({entity_category}):
{findings}

Instructions:
- Add 2-3 sentences of relevant background
- Maintain the narrative style of the original
- Only include factual, useful information
- Don't repeat what's already mentioned
- Focus on: history, capacity, style, notable facts
- Make it flow naturally with the existing text

Return ONLY the additional sentences to append, no explanations.
"""

# System prompt for synthesis providing enrichment expertise context
# Model: synthesis task (thinking capability)
# Input tokens: ~100-150 (system context)
# Output tokens: Included in synthesis response above
# Cost per query: Included in synthesis cost above
# Used in: synthesize_findings() method to set the model's role as enrichment expert
SYNTHESIS_SYSTEM_PROMPT = """You are an expert at enriching event descriptions with relevant background information while maintaining natural flow."""

# Merge prompt for combining multiple enrichments into cohesive additions
# Model: synthesis task (thinking capability)
# Input tokens: ~500-1000 (prompt + context ending + multiple enrichments)
# Output tokens: ~200-400 (1-2 merged paragraphs)
# Cost per query: ~$0.0005-0.0015 (moderate cost for merge operations)
# Used in: merge_enrichments() method for combining multiple entity enrichments
MERGE_PROMPT = """
Merge these enrichments into a natural flowing addition to the context.

Original context ending:
...{context_ending}

Enrichments to merge:
{enrichments_list}

Instructions:
- Combine into 1-2 flowing paragraphs
- Remove any redundancy
- Maintain narrative style
- Ensure smooth transition from original

Return ONLY the merged text to append.
"""

# System prompt for merge operations providing text combination expertise
# Model: synthesis task (thinking capability)
# Input tokens: ~100-150 (system context)
# Output tokens: Included in merge response above
# Cost per query: Included in merge cost above
# Used in: merge_enrichments() method to set the model's role as text merging expert
MERGE_SYSTEM_PROMPT = """You are an expert at merging text additions while maintaining natural flow."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

import numpy as np
import aiohttp
import structlog

from ...core.config.settings import Settings
from ...ai.config.models import get_model_config_for_task
from .entity_extractor import Entity

logger = structlog.get_logger(__name__)


@dataclass
class ValidationResult:
    """
    Result of enrichment quality validation.
    
    @param is_valuable: Whether enrichment adds value
    @type is_valuable: bool
    @param confidence: Confidence score 0-1
    @type confidence: float
    @param reason: Reason for validation result
    @type reason: Optional[str]
    """
    is_valuable: bool
    confidence: float
    reason: Optional[str] = None


class QualityValidator:
    """
    Validates enrichment quality using a low-cost LLM check.
    
    This service assesses whether an enrichment adds valuable
    new information to the context.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize quality validator.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        """
        self.settings = settings or Settings()
        self.api_key = self.settings.openrouter_api_key.get_secret_value()
        
        # Get model configuration for validation tasks
        validation_config = get_model_config_for_task("validation")
        self.model = validation_config["model"]
        self.temperature = validation_config["temperature"]
        self.max_tokens = validation_config["max_tokens"]
        
        self.logger = logger.bind(
            service="quality_validator",
            model=self.model
        )
        
        # API configuration
        self.api_url = "https://openrouter.ai/api/v1/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://deonderbuik.nl",
            "X-Title": "De Onderbuik v3 Quality Validator",
            "Content-Type": "application/json"
        }
    
    async def assess_enrichment(
        self,
        original_context: str,
        addition: str
    ) -> ValidationResult:
        """
        Assess if an enrichment adds value.
        
        @param original_context: Original context text
        @type original_context: str
        @param addition: Proposed enrichment addition
        @type addition: str
        @return: Validation result
        @rtype: ValidationResult
        """
        prompt = VALIDATION_PROMPT.format(
            original_context=original_context[:200],
            addition=addition
        )
        
        try:
            messages = [
                {
                    "role": "system",
                    "content": VALIDATION_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.1,
                "max_tokens": 200,
                "response_format": {"type": "json_object"}
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as response:
                    if response.status != 200:
                        self.logger.error(f"Validation API error: {response.status}")
                        # Default to accepting on error
                        return ValidationResult(is_valuable=True, confidence=0.5)
                    
                    result = await response.json()
                    content = result["choices"][0]["message"]["content"]
                    assessment = json.loads(content)
                    
                    is_valuable = (
                        assessment.get("is_valuable", False) and
                        assessment.get("is_relevant", True) and
                        not assessment.get("is_redundant", False)
                    )
                    
                    return ValidationResult(
                        is_valuable=is_valuable,
                        confidence=assessment.get("confidence", 0.5),
                        reason=assessment.get("reason", "")
                    )
                    
        except Exception as e:
            self.logger.error(
                "Quality validation failed",
                error=str(e)
            )
            # Default to accepting on error
            return ValidationResult(
                is_valuable=True,
                confidence=0.5,
                reason="Validation error - defaulting to accept"
            )


class EnrichmentSynthesizer:
    """
    Synthesize search results into natural context additions.
    
    This service uses LLM to convert search findings into natural
    language additions that maintain narrative flow.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize enrichment synthesizer.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        """
        self.settings = settings or Settings()
        self.api_key = self.settings.openrouter_api_key.get_secret_value()
        
        # Get model configurations for synthesis tasks
        synthesis_config = get_model_config_for_task("synthesis")
        embedding_config = get_model_config_for_task("embeddings")
        
        self.model = synthesis_config["model"]
        self.temperature = synthesis_config["temperature"]
        self.max_tokens = synthesis_config["max_tokens"]
        self.embedding_model = embedding_config["model"]
        
        self.quality_validator = QualityValidator(settings)
        
        self.logger = logger.bind(
            service="enrichment_synthesizer",
            model=self.model
        )
        
        # API configuration
        self.api_url = "https://openrouter.ai/api/v1/chat/completions"
        self.embedding_url = "https://openrouter.ai/api/v1/embeddings"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://deonderbuik.nl",
            "X-Title": "De Onderbuik v3 Enrichment Synthesizer",
            "Content-Type": "application/json"
        }
    
    async def synthesize_findings(
        self,
        original_context: str,
        entity: Entity,
        search_results: List[Dict[str, Any]]
    ) -> str:
        """
        Convert search results into contextual additions.
        
        @param original_context: Original context to enrich
        @type original_context: str
        @param entity: Entity being enriched
        @type entity: Entity
        @param search_results: Search results to synthesize
        @type search_results: List[Dict[str, Any]]
        @return: Synthesized enrichment text
        @rtype: str
        """
        if not search_results:
            return ""
        
        # Prepare search findings
        findings = "\n".join([
            f"- {r.get('title', 'Finding')}: {r.get('snippet', '')}"
            for r in search_results[:3]  # Top 3 results
        ])
        
        prompt = SYNTHESIS_PROMPT.format(
            entity_name=entity.name,
            original_context=original_context,
            entity_category=entity.category,
            findings=findings
        )
        
        try:
            messages = [
                {
                    "role": "system",
                    "content": SYNTHESIS_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.3,  # Factual synthesis
                "max_tokens": 200
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        self.logger.error(f"Synthesis API error {response.status}: {error_text}")
                        return ""
                    
                    result = await response.json()
                    addition = result["choices"][0]["message"]["content"]
                    
                    # Validate quality using semantic checks
                    if await self.validate_addition_semantic(addition, original_context):
                        self.logger.info(
                            "Enrichment synthesized successfully",
                            entity_name=entity.name,
                            addition_length=len(addition)
                        )
                        return f"\n\n{addition}"
                    else:
                        self.logger.warning(
                            "Enrichment failed validation",
                            entity_name=entity.name
                        )
                        return ""
                        
        except Exception as e:
            self.logger.error(
                "Failed to synthesize findings",
                error=str(e),
                entity_name=entity.name
            )
            return ""
    
    async def validate_addition_semantic(self, addition: str, original: str) -> bool:
        """
        Ensure addition is valuable using semantic analysis.
        
        @param addition: Proposed addition text
        @type addition: str
        @param original: Original context text
        @type original: str
        @return: True if addition is valuable
        @rtype: bool
        """
        # Check basic length constraints
        if len(addition) < 50:
            self.logger.debug("Addition too short", length=len(addition))
            return False
        
        if len(addition) > 500:
            self.logger.debug("Addition too long", length=len(addition))
            return False
        
        # Check for structured data (should be natural language)
        if any(char in addition for char in ['{', '}', '[', ']', '```']):
            self.logger.debug("Addition contains structured data")
            return False
        
        # Semantic similarity check for redundancy
        similarity = await self.calculate_semantic_similarity(addition, original)
        if similarity > 0.85:  # Too similar to existing content
            self.logger.info(
                f"Addition too similar to original (similarity: {similarity:.2f})"
            )
            return False
        
        # Use quality validator for final assessment
        quality_check = await self.quality_validator.assess_enrichment(
            original_context=original,
            addition=addition
        )
        
        self.logger.debug(
            "Quality validation complete",
            is_valuable=quality_check.is_valuable,
            confidence=quality_check.confidence,
            reason=quality_check.reason
        )
        
        return quality_check.is_valuable
    
    async def calculate_semantic_similarity(self, text1: str, text2: str) -> float:
        """
        Calculate cosine similarity between text embeddings.
        
        @param text1: First text
        @type text1: str
        @param text2: Second text
        @type text2: str
        @return: Similarity score 0-1
        @rtype: float
        """
        try:
            # Get embeddings for both texts
            payload = {
                "model": self.embedding_model,
                "input": [text1[:1000], text2[:1000]]  # Limit length
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.embedding_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as response:
                    if response.status != 200:
                        self.logger.error(f"Embedding API error: {response.status}")
                        return 0.0
                    
                    result = await response.json()
                    embeddings = result["data"]
                    
                    vec1 = np.array(embeddings[0]["embedding"])
                    vec2 = np.array(embeddings[1]["embedding"])
                    
                    # Calculate cosine similarity
                    similarity = np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))
                    
                    return float(similarity)
                    
        except Exception as e:
            self.logger.error(
                "Failed to calculate similarity",
                error=str(e)
            )
            return 0.0
    
    async def merge_enrichments(
        self,
        original_context: str,
        enrichments: List[str]
    ) -> str:
        """
        Merge multiple enrichments into cohesive addition.
        
        @param original_context: Original context
        @type original_context: str
        @param enrichments: List of enrichment texts
        @type enrichments: List[str]
        @return: Merged enrichment text
        @rtype: str
        """
        if not enrichments:
            return original_context
        
        # Remove empty enrichments
        valid_enrichments = [e for e in enrichments if e and len(e.strip()) > 0]
        
        if not valid_enrichments:
            return original_context
        
        # If only one enrichment, append directly
        if len(valid_enrichments) == 1:
            return original_context + valid_enrichments[0]
        
        # Merge multiple enrichments
        prompt = MERGE_PROMPT.format(
            context_ending=original_context[-200:],
            enrichments_list=chr(10).join(f"{i+1}. {e}" for i, e in enumerate(valid_enrichments))
        )
        
        try:
            messages = [
                {
                    "role": "system",
                    "content": MERGE_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": 400
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        merged = result["choices"][0]["message"]["content"]
                        return original_context + "\n\n" + merged
                    
        except Exception as e:
            self.logger.error(
                "Failed to merge enrichments",
                error=str(e)
            )
        
        # Fallback: just append all enrichments
        return original_context + "\n\n".join(valid_enrichments)
