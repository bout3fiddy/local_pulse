"""
Entity extraction for targeted enrichment.

This module extracts entities from context for targeted enrichment using
robust validation methods instead of LLM confidence scores.

Key Features:
- Entity extraction from context
- Category-based entity classification
- Robust validation using pattern matching
- Prioritization for enrichment order

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Entity extraction prompt for identifying enrichment targets from event contexts
# Model: "gemini-2.5-flash-lite" (cost-optimized model for entity recognition)
# Input tokens: ~400-1000 (prompt + context text)
# Output tokens: ~300-800 (JSON object with categorized entities)
# Cost per query: ~$0.0003-0.001 (lower cost using GPT-3.5)
# Used in: extract_entities() method for finding venues, artists, organizers, sponsors
ENTITY_EXTRACTION_PROMPT = """
Extract entities from this event context that would benefit from additional information.

Categories: {categories}

For each entity provide:
- name: exact name as mentioned
- category: one of the categories above
- context: surrounding text (20 words)
- mentions: list of all occurrences in the text

Context: {context}

Return a JSON object with entities grouped by category.
"""

# System prompt for entity extraction providing role and expertise context
# Model: "gemini-2.5-flash-lite" (cost-optimized model for entity recognition)
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in main extraction response above
# Cost per query: Included in main extraction cost above
# Used in: extract_entities() method to set the model's role as entity extraction expert
ENTITY_EXTRACTION_SYSTEM_PROMPT = """You are an expert at extracting entities from event descriptions."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import json
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

import aiohttp
import structlog

from ...core.config.settings import Settings
from ...ai.config.models import get_model_config_for_task

logger = structlog.get_logger(__name__)


@dataclass
class Entity:
    """
    Represents an extracted entity for enrichment.
    
    @param name: Entity name as mentioned in text
    @type name: str
    @param category: Entity category (venue, artist, organizer, sponsor)
    @type category: str
    @param context: Surrounding text for context
    @type context: str
    @param mentions: List of all occurrences in text
    @type mentions: List[str]
    @param priority: Priority score for enrichment order
    @type priority: float
    """
    name: str
    category: str
    context: str
    mentions: List[str]
    priority: float = 0.0


class EntityValidator:
    """
    Validates entities against known data sources and patterns.
    
    This service validates extracted entities using pattern matching
    and potentially external data sources to ensure quality.
    """
    
    def __init__(self):
        """Initialize the entity validator."""
        self.logger = logger.bind(service="entity_validator")
        
        # Known venue cache (could be loaded from database)
        self.venue_cache = {
            "paradiso", "melkweg", "tivoli", "tivolivredenburg",
            "013", "poppodium 013", "doornroosje", "vera", "patronaat",
            "luxor", "effenaar", "hedon", "mezz", "bitterzoet",
            "tolhuistuin", "de school", "shelter", "claire", "cinetol",
            "occii", "winston kingdom", "paard", "bird", "lantarenvenster"
        }
        
        # Known artist cache (could be loaded from music databases)
        self.artist_cache = set()  # Would be populated from database
    
    async def is_known_venue(self, name: str) -> bool:
        """
        Check if venue exists in known databases.
        
        @param name: Venue name to check
        @type name: str
        @return: True if venue is known
        @rtype: bool
        """
        # Check local cache first
        if name.lower() in self.venue_cache:
            return True
        
        # Could query external APIs like Google Places, Foursquare, etc.
        # For now, return False if not in cache
        return False
    
    async def is_known_artist(self, name: str) -> bool:
        """
        Check if artist exists in music databases.
        
        @param name: Artist name to check
        @type name: str
        @return: True if artist is known
        @rtype: bool
        """
        # Check local cache first
        if name.lower() in self.artist_cache:
            return True
        
        # Could query music APIs like Spotify, MusicBrainz, etc.
        return False


class EntityExtractor:
    """
    Extract entities from context for targeted enrichment.
    
    This service extracts entities that would benefit from enrichment,
    validates them, and prioritizes them for processing.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize the entity extractor.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        """
        self.settings = settings or Settings()
        self.api_key = self.settings.openrouter_api_key.get_secret_value()
        
        # Get model configuration for simple classification tasks
        model_config = get_model_config_for_task("classification")
        self.model = model_config["model"]
        self.temperature = model_config["temperature"]
        self.max_tokens = model_config["max_tokens"]
        self.categories = ["venue", "artist", "organizer", "sponsor"]
        self.entity_validator = EntityValidator()
        
        self.logger = logger.bind(
            service="entity_extractor",
            model=self.model
        )
        
        # API configuration
        self.api_url = "https://openrouter.ai/api/v1/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://deonderbuik.nl",
            "X-Title": "De Onderbuik v3 Entity Extractor",
            "Content-Type": "application/json"
        }
    
    async def extract_entities(self, context: str) -> Dict[str, List[Entity]]:
        """
        Extract entities that need enrichment with robust validation.
        
        @param context: Context text to extract entities from
        @type context: str
        @return: Dictionary of entities by category
        @rtype: Dict[str, List[Entity]]
        """
        self.logger.info("Starting entity extraction", context_length=len(context))
        
        prompt = ENTITY_EXTRACTION_PROMPT.format(
            categories=', '.join(self.categories),
            context=context
        )
        
        try:
            # Make API call for entity extraction
            messages = [
                {
                    "role": "system",
                    "content": ENTITY_EXTRACTION_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.1,  # Low temperature for consistency
                "max_tokens": 1000,
                "response_format": {"type": "json_object"}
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
                        raise Exception(f"API error {response.status}: {error_text}")
                    
                    result = await response.json()
            
            # Parse response
            content = result["choices"][0]["message"]["content"]
            entities_data = json.loads(content)
            
            # Validate and structure entities
            validated = {}
            for category in self.categories:
                validated[category] = []
                
                if category in entities_data:
                    for entity_data in entities_data[category]:
                        entity = Entity(
                            name=entity_data.get("name", ""),
                            category=category,
                            context=entity_data.get("context", ""),
                            mentions=entity_data.get("mentions", [])
                        )
                        
                        # Validate entity
                        if await self.validate_entity(entity, context):
                            validated[category].append(entity)
                            self.logger.debug(
                                "Valid entity found",
                                entity_name=entity.name,
                                category=category
                            )
            
            # Prioritize entities
            all_entities = []
            for category_entities in validated.values():
                all_entities.extend(category_entities)
            
            prioritized = self.prioritize_entities(all_entities)
            
            # Rebuild dictionary with prioritized entities
            result = {cat: [] for cat in self.categories}
            for entity in prioritized:
                result[entity.category].append(entity)
            
            total_entities = sum(len(entities) for entities in result.values())
            self.logger.info(
                "Entity extraction completed",
                total_entities=total_entities,
                by_category={cat: len(entities) for cat, entities in result.items()}
            )
            
            return result
            
        except Exception as e:
            self.logger.error(
                "Failed to extract entities",
                error=str(e),
                error_type=type(e).__name__
            )
            return {cat: [] for cat in self.categories}
    
    async def validate_entity(self, entity: Entity, original_context: str) -> bool:
        """
        Validate entity using pattern matching and data source checks.
        
        @param entity: Entity to validate
        @type entity: Entity
        @param original_context: Original context text
        @type original_context: str
        @return: True if entity is valid
        @rtype: bool
        """
        # Check entity actually exists in context (case-insensitive)
        if entity.name.lower() not in original_context.lower():
            self.logger.debug(
                "Entity not found in context",
                entity_name=entity.name
            )
            return False
        
        # Check minimum name length and basic validity
        if len(entity.name.strip()) < 2 or entity.name.isdigit():
            self.logger.debug(
                "Entity name too short or invalid",
                entity_name=entity.name
            )
            return False
        
        # Category-specific validation
        if entity.category == "venue":
            # Venues often have location indicators
            venue_patterns = [
                "theater", "hall", "club", "arena", "center", "centre",
                "café", "cafe", "bar", "venue", "space", "gallery",
                "podium", "zaal", "huis", "kerk", "studio", "park"
            ]
            
            name_lower = entity.name.lower()
            context_lower = entity.context.lower()
            
            # Check if name or context contains venue patterns
            has_pattern = any(p in name_lower or p in context_lower for p in venue_patterns)
            
            if not has_pattern:
                # Check against known venue database if available
                if not await self.entity_validator.is_known_venue(entity.name):
                    self.logger.debug(
                        "Venue validation failed",
                        entity_name=entity.name
                    )
                    return False
        
        elif entity.category == "artist":
            # Artists should have performance context
            performance_indicators = [
                "perform", "play", "show", "concert", "dj",
                "band", "artist", "musician", "singer", "producer",
                "live", "presents", "featuring", "with", "support"
            ]
            
            if not any(ind in entity.context.lower() for ind in performance_indicators):
                # Check against known artist database
                if not await self.entity_validator.is_known_artist(entity.name):
                    self.logger.debug(
                        "Artist validation failed",
                        entity_name=entity.name,
                        context=entity.context[:50]
                    )
                    return False
        
        elif entity.category == "organizer":
            # Organizers should have organizing context
            org_indicators = ["presents", "organiz", "host", "produc", "promot", "by"]
            
            if not any(ind in entity.context.lower() for ind in org_indicators):
                self.logger.debug(
                    "Organizer validation failed",
                    entity_name=entity.name
                )
                return False
        
        return True
    
    def prioritize_entities(self, entities: List[Entity]) -> List[Entity]:
        """
        Determine enrichment order based on importance and frequency.
        
        @param entities: List of entities to prioritize
        @type entities: List[Entity]
        @return: Prioritized list of entities
        @rtype: List[Entity]
        """
        priorities = {
            "venue": 1,     # Most important - location context
            "artist": 2,    # Second priority - main content
            "organizer": 3, # Third priority - additional context
            "sponsor": 4    # Lowest priority
        }
        
        # Calculate priority score for each entity
        for entity in entities:
            base_priority = priorities.get(entity.category, 5)
            
            # Boost priority for frequently mentioned entities
            mention_boost = min(0.5, 0.1 * len(entity.mentions))
            
            # Calculate final priority (lower is better)
            entity.priority = base_priority - mention_boost
        
        # Sort by priority (ascending - lower scores first)
        return sorted(entities, key=lambda x: x.priority)
    
    async def extract_new_entities(
        self,
        context: str,
        already_enriched: List[str]
    ) -> List[Entity]:
        """
        Extract entities that haven't been enriched yet.
        
        @param context: Context to extract from
        @type context: str
        @param already_enriched: List of already enriched entity names
        @type already_enriched: List[str]
        @return: List of new entities to enrich
        @rtype: List[Entity]
        """
        # Extract all entities
        entities_by_category = await self.extract_entities(context)
        
        # Filter out already enriched
        new_entities = []
        enriched_lower = [name.lower() for name in already_enriched]
        
        for category_entities in entities_by_category.values():
            for entity in category_entities:
                if entity.name.lower() not in enriched_lower:
                    new_entities.append(entity)
        
        self.logger.info(
            "Found new entities for enrichment",
            total_new=len(new_entities),
            already_enriched=len(already_enriched)
        )
        
        return new_entities
