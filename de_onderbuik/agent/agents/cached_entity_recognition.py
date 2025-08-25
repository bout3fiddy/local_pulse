"""
Cached Entity Recognition Agent with intelligent caching and similarity detection.

This agent extends the base EntityRecognitionAgent with sophisticated caching
capabilities, reducing redundant processing for similar events and improving
cost efficiency through smart entity recognition patterns.
"""

import hashlib
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional

from de_onderbuik.agent.agents.entity_recognition import EntityRecognitionAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.utils.cache_manager import ProgressiveEntityCache, CacheManager

logger = logging.getLogger(__name__)


class CachedEntityRecognitionAgent(EntityRecognitionAgent):
    """
    Entity recognition agent with intelligent caching and pattern recognition.
    
    Features:
    - Event similarity detection for cache reuse
    - Progressive entity data population
    - Pattern-based recognition optimization
    - Cost-aware processing decisions
    """
    
    def __init__(self):
        """Initialize the cached entity recognition agent."""
        super().__init__()
        
        # Caching systems
        self.entity_cache = ProgressiveEntityCache()
        self.recognition_cache = CacheManager('entity_recognition_cache', ttl_days=7)
        self.pattern_cache = CacheManager('recognition_patterns_cache', ttl_days=30)
        
        # Similarity detection configuration
        self.similarity_config = {
            'venue_weight': 0.4,
            'artist_weight': 0.3,
            'date_weight': 0.2,
            'name_weight': 0.1,
            'similarity_threshold': 0.75
        }
        
        # Recognition statistics
        self.recognition_stats = {
            'events_processed': 0,
            'cache_hits': 0,
            'similarity_matches': 0,
            'new_recognitions': 0,
            'entities_pre_populated': 0,
            'cost_savings_estimated': 0.0
        }
        
        # Common recognition patterns
        self.recognition_patterns = self._initialize_patterns()
    
    async def execute(self, task: AgentTask) -> AgentResult:
        """Execute entity recognition with caching optimizations."""
        try:
            return await self.execute_with_caching(task)
        except Exception as e:
            logger.error(f"Cached entity recognition failed: {e}")
            # Fallback to base implementation
            return await super().execute(task)
    
    async def execute_with_caching(self, task: AgentTask) -> AgentResult:
        """
        Execute entity recognition with comprehensive caching strategy.
        
        Args:
            task: Recognition task containing raw event data
            
        Returns:
            AgentResult with recognized entities and caching metadata
        """
        raw_event_data = task.payload.get('raw_event_data', {})
        
        if not raw_event_data:
            return self._create_result(task, TaskStatus.FAILURE, error="No raw event data provided")
        
        start_time = datetime.now()
        self.recognition_stats['events_processed'] += 1
        
        # Generate event signature for similarity detection
        event_signature = self._generate_event_signature(raw_event_data)
        
        # Check for exact cache hit
        cached_recognition = self.recognition_cache.get(event_signature)
        if cached_recognition:
            logger.info(f"💾 Exact cache hit for event recognition")
            self.recognition_stats['cache_hits'] += 1
            self.recognition_stats['cost_savings_estimated'] += 0.01  # Estimate
            
            return self._create_result(task, TaskStatus.SUCCESS, result=cached_recognition)
        
        # Check for similar events
        similar_result = await self._find_similar_event_recognition(raw_event_data, event_signature)
        if similar_result:
            logger.info(f"🔍 Found similar event, adapting recognition")
            self.recognition_stats['similarity_matches'] += 1
            self.recognition_stats['cost_savings_estimated'] += 0.005
            
            # Cache the adapted result
            self.recognition_cache.set(event_signature, similar_result)
            return self._create_result(task, TaskStatus.SUCCESS, result=similar_result)
        
        # Perform new recognition with pattern assistance
        recognition_result = await self._perform_pattern_assisted_recognition(raw_event_data)
        
        if recognition_result.status == TaskStatus.SUCCESS:
            # Cache the recognition result
            self.recognition_cache.set(event_signature, recognition_result.result)
            
            # Pre-populate entity cache with basic data
            entities = recognition_result.result.get('entities', [])
            await self._populate_basic_entity_cache(entities, raw_event_data)
            
            # Update recognition patterns
            await self._update_recognition_patterns(raw_event_data, entities)
            
            self.recognition_stats['new_recognitions'] += 1
        
        # Add caching metadata to result
        if recognition_result.result:
            recognition_result.result['caching_metadata'] = {
                'event_signature': event_signature,
                'processing_time_ms': (datetime.now() - start_time).total_seconds() * 1000,
                'cache_strategy': 'new_recognition',
                'entities_pre_populated': len(entities) if recognition_result.status == TaskStatus.SUCCESS else 0
            }
        
        logger.info(f"🔧 New entity recognition completed in {(datetime.now() - start_time).total_seconds():.2f}s")
        
        return recognition_result
    
    def _generate_event_signature(self, event_data: Dict[str, Any]) -> str:
        """
        Generate signature for event similarity detection.
        
        Args:
            event_data: Raw event data
            
        Returns:
            Unique signature string for the event
        """
        extracted = event_data.get('extractedData', [{}])[0]
        
        # Create signature from key event features
        signature_components = [
            self._normalize_text(extracted.get('venue', '')),
            self._normalize_text(extracted.get('event_name', '')),
            str(sorted([self._normalize_text(a) for a in extracted.get('artists', [])])),
            self._normalize_date(extracted.get('date_time', '')),
        ]
        
        # Add image metadata if available (for poster similarity)
        image_metadata = event_data.get('imageMetadata', {})
        if image_metadata:
            signature_components.append(str(image_metadata.get('dimensions', '')))
        
        # Create hash
        signature_text = '|'.join(filter(None, signature_components))
        return hashlib.md5(signature_text.encode()).hexdigest()
    
    async def _find_similar_event_recognition(self, event_data: Dict[str, Any], 
                                             current_signature: str) -> Optional[Dict[str, Any]]:
        """
        Find and adapt recognition from similar events.
        
        Args:
            event_data: Current event data
            current_signature: Signature of current event
            
        Returns:
            Adapted recognition result or None if no similar event found
        """
        try:
            # Simple approach: check recent recognitions for similarity
            # In production, this could use more sophisticated similarity matching
            
            extracted = event_data.get('extractedData', [{}])[0]
            current_venue = self._normalize_text(extracted.get('venue', ''))
            current_artists = set(self._normalize_text(a) for a in extracted.get('artists', []))
            
            # Check pattern cache for similar venue+artist combinations
            pattern_key = f"venue_{hashlib.md5(current_venue.encode()).hexdigest()[:8]}"
            cached_pattern = self.pattern_cache.get(pattern_key)
            
            if cached_pattern:
                # Calculate similarity
                similarity = self._calculate_event_similarity(event_data, cached_pattern.get('reference_event', {}))
                
                if similarity >= self.similarity_config['similarity_threshold']:
                    logger.debug(f"High similarity found: {similarity:.2f}")
                    
                    # Adapt the cached recognition
                    return self._adapt_recognition_from_pattern(event_data, cached_pattern)
            
            return None
            
        except Exception as e:
            logger.warning(f"Error in similarity detection: {e}")
            return None
    
    def _calculate_event_similarity(self, event1_data: Dict[str, Any], event2_data: Dict[str, Any]) -> float:
        """
        Calculate similarity score between two events.
        
        Args:
            event1_data: First event data
            event2_data: Second event data
            
        Returns:
            Similarity score between 0 and 1
        """
        try:
            e1 = event1_data.get('extractedData', [{}])[0]
            e2 = event2_data.get('extractedData', [{}])[0]
            
            # Venue similarity
            venue1 = self._normalize_text(e1.get('venue', ''))
            venue2 = self._normalize_text(e2.get('venue', ''))
            venue_sim = 1.0 if venue1 == venue2 else self._text_similarity(venue1, venue2)
            
            # Artist similarity
            artists1 = set(self._normalize_text(a) for a in e1.get('artists', []))
            artists2 = set(self._normalize_text(a) for a in e2.get('artists', []))
            
            if artists1 and artists2:
                intersection = len(artists1.intersection(artists2))
                union = len(artists1.union(artists2))
                artist_sim = intersection / union if union > 0 else 0.0
            else:
                artist_sim = 0.0
            
            # Event name similarity
            name1 = self._normalize_text(e1.get('event_name', ''))
            name2 = self._normalize_text(e2.get('event_name', ''))
            name_sim = 1.0 if name1 == name2 else self._text_similarity(name1, name2)
            
            # Date proximity (events on same day get bonus)
            date1 = self._normalize_date(e1.get('date_time', ''))
            date2 = self._normalize_date(e2.get('date_time', ''))
            date_sim = 1.0 if date1 == date2 else 0.5 if abs(len(date1) - len(date2)) < 3 else 0.0
            
            # Weighted similarity
            config = self.similarity_config
            similarity = (
                venue_sim * config['venue_weight'] +
                artist_sim * config['artist_weight'] +
                name_sim * config['name_weight'] +
                date_sim * config['date_weight']
            )
            
            return min(1.0, similarity)
            
        except Exception as e:
            logger.warning(f"Error calculating similarity: {e}")
            return 0.0
    
    def _adapt_recognition_from_pattern(self, event_data: Dict[str, Any], pattern: Dict[str, Any]) -> Dict[str, Any]:
        """
        Adapt cached recognition pattern to current event.
        
        Args:
            event_data: Current event data
            pattern: Cached recognition pattern
            
        Returns:
            Adapted recognition result
        """
        template_entities = pattern.get('entities', [])
        extracted = event_data.get('extractedData', [{}])[0]
        
        adapted_entities = []
        
        for template_entity in template_entities:
            entity_type = template_entity.get('entity_type')
            
            if entity_type == 'venue':
                # Adapt venue entity
                adapted_entity = {
                    'entity_name': extracted.get('venue', ''),
                    'entity_type': 'venue',
                    'confidence': template_entity.get('confidence', 0.8) * 0.9,  # Slight reduction for adaptation
                    'location_hint': template_entity.get('location_hint', ''),
                    'source': 'pattern_adaptation'
                }
                adapted_entities.append(adapted_entity)
                
            elif entity_type == 'artist':
                # Adapt artist entities
                current_artists = extracted.get('artists', [])
                for i, artist_name in enumerate(current_artists):
                    adapted_entity = {
                        'entity_name': artist_name,
                        'entity_type': 'artist',
                        'confidence': template_entity.get('confidence', 0.8) * 0.85,
                        'lineup_position': i,
                        'source': 'pattern_adaptation'
                    }
                    adapted_entities.append(adapted_entity)
        
        return {
            'entities': adapted_entities,
            'recognition_method': 'pattern_adaptation',
            'pattern_similarity': pattern.get('similarity_score', 0.0),
            'adaptation_confidence': 0.8,
            'processing_metadata': {
                'adapted_from_pattern': True,
                'template_entity_count': len(template_entities),
                'adapted_entity_count': len(adapted_entities)
            }
        }
    
    async def _perform_pattern_assisted_recognition(self, raw_event_data: Dict[str, Any]) -> AgentResult:
        """
        Perform recognition with assistance from learned patterns.
        
        Args:
            raw_event_data: Raw event data
            
        Returns:
            Recognition result with pattern assistance
        """
        # Start with base recognition
        task = AgentTask(
            task_id=f"pattern_assisted_{uuid.uuid4().hex[:8]}",
            capability="identify_enrichable_entities",
            payload={'raw_event_data': raw_event_data}
        )
        
        base_result = await super().execute(task)
        
        if base_result.status == TaskStatus.SUCCESS and base_result.result:
            # Enhance with pattern-based confidence adjustments
            entities = base_result.result.get('entities', [])
            enhanced_entities = self._enhance_entities_with_patterns(entities, raw_event_data)
            
            base_result.result['entities'] = enhanced_entities
            base_result.result['pattern_enhancement_applied'] = True
        
        return base_result
    
    def _enhance_entities_with_patterns(self, entities: List[Dict[str, Any]], 
                                       event_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Enhance entity recognition with learned patterns."""
        enhanced_entities = []
        
        for entity in entities:
            enhanced_entity = entity.copy()
            
            # Apply pattern-based confidence adjustments
            entity_name = entity.get('entity_name', '')
            entity_type = entity.get('entity_type', '')
            
            # Check if entity matches known patterns
            pattern_confidence = self._get_pattern_confidence(entity_name, entity_type)
            
            if pattern_confidence > 0:
                # Boost confidence for entities matching known patterns
                original_confidence = entity.get('confidence', 0.5)
                enhanced_confidence = min(1.0, original_confidence + (pattern_confidence * 0.2))
                enhanced_entity['confidence'] = enhanced_confidence
                enhanced_entity['pattern_boost'] = True
                
                logger.debug(f"Pattern boost applied to {entity_name}: {original_confidence:.2f} -> {enhanced_confidence:.2f}")
            
            enhanced_entities.append(enhanced_entity)
        
        return enhanced_entities
    
    async def _populate_basic_entity_cache(self, entities: List[Dict[str, Any]], 
                                          event_data: Dict[str, Any]) -> None:
        """
        Pre-populate entity cache with basic data extracted during recognition.
        
        Args:
            entities: Recognized entities
            event_data: Original event data
        """
        populated_count = 0
        
        for entity in entities:
            entity_name = entity.get('entity_name', '')
            entity_type = entity.get('entity_type', '')
            
            if not entity_name or not entity_type:
                continue
            
            # Check if we already have this entity cached
            existing = self.entity_cache.get_progressive_data(entity_name, entity_type, 'basic')
            
            if not existing:
                # Create basic entity data from recognition
                basic_data = {
                    'name': entity_name,
                    'entity_type': entity_type,
                    'location': entity.get('location_hint', ''),
                    'confidence': entity.get('confidence', 0.5),
                    'source': 'entity_recognition',
                    'enrichment_needed': True,
                    'recognition_metadata': {
                        'lineup_position': entity.get('lineup_position'),
                        'recognition_confidence': entity.get('confidence', 0.5),
                        'event_context': self._extract_event_context(event_data)
                    }
                }
                
                success = self.entity_cache.set_progressive_data(
                    entity_name, entity_type, basic_data, 'basic'
                )
                
                if success:
                    populated_count += 1
                    logger.debug(f"💾 Pre-populated cache: {entity_name} ({entity_type})")
        
        self.recognition_stats['entities_pre_populated'] += populated_count
        logger.info(f"📊 Pre-populated {populated_count} entities in cache")
    
    async def _update_recognition_patterns(self, event_data: Dict[str, Any], 
                                          entities: List[Dict[str, Any]]) -> None:
        """
        Update recognition patterns based on successful recognition.
        
        Args:
            event_data: Event data
            entities: Successfully recognized entities
        """
        try:
            extracted = event_data.get('extractedData', [{}])[0]
            venue = self._normalize_text(extracted.get('venue', ''))
            
            if venue and entities:
                # Store pattern for this venue
                pattern_key = f"venue_{hashlib.md5(venue.encode()).hexdigest()[:8]}"
                
                pattern_data = {
                    'venue': venue,
                    'entities': entities,
                    'reference_event': event_data,
                    'recognition_timestamp': datetime.now().isoformat(),
                    'pattern_version': '1.0',
                    'usage_count': 1
                }
                
                # Check if pattern already exists and update usage count
                existing_pattern = self.pattern_cache.get(pattern_key)
                if existing_pattern:
                    pattern_data['usage_count'] = existing_pattern.get('usage_count', 0) + 1
                
                self.pattern_cache.set(pattern_key, pattern_data)
                logger.debug(f"📝 Updated recognition pattern for venue: {venue}")
                
        except Exception as e:
            logger.warning(f"Error updating recognition patterns: {e}")
    
    def _extract_event_context(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Extract contextual information from event data."""
        extracted = event_data.get('extractedData', [{}])[0]
        
        return {
            'venue': extracted.get('venue', ''),
            'event_name': extracted.get('event_name', ''),
            'date_time': extracted.get('date_time', ''),
            'artist_count': len(extracted.get('artists', [])),
            'has_price_info': bool(extracted.get('price', '')),
            'has_description': bool(extracted.get('description', ''))
        }
    
    def _get_pattern_confidence(self, entity_name: str, entity_type: str) -> float:
        """Get confidence boost based on recognition patterns."""
        # Check if entity matches common patterns
        normalized_name = self._normalize_text(entity_name)
        
        for pattern_name, pattern_config in self.recognition_patterns.items():
            if entity_type in pattern_config.get('entity_types', []):
                keywords = pattern_config.get('keywords', [])
                if any(keyword in normalized_name for keyword in keywords):
                    return pattern_config.get('confidence_boost', 0.0)
        
        return 0.0
    
    def _initialize_patterns(self) -> Dict[str, Dict[str, Any]]:
        """Initialize common recognition patterns."""
        return {
            'music_venues': {
                'entity_types': ['venue'],
                'keywords': ['club', 'hall', 'theater', 'arena', 'stadium', 'center'],
                'confidence_boost': 0.3
            },
            'music_artists': {
                'entity_types': ['artist'],
                'keywords': ['band', 'dj', 'orchestra', 'ensemble'],
                'confidence_boost': 0.2
            },
            'conference_venues': {
                'entity_types': ['venue'],
                'keywords': ['conference', 'convention', 'hotel', 'university'],
                'confidence_boost': 0.25
            },
            'academic_speakers': {
                'entity_types': ['speaker'],
                'keywords': ['dr', 'prof', 'phd', 'professor', 'researcher'],
                'confidence_boost': 0.3
            }
        }
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text for comparison."""
        if not text:
            return ''
        return ' '.join(text.lower().split())
    
    def _normalize_date(self, date_str: str) -> str:
        """Normalize date string for comparison."""
        if not date_str:
            return ''
        # Extract just the date part (ignore time)
        return date_str.split('T')[0] if 'T' in date_str else date_str[:10]
    
    def _text_similarity(self, text1: str, text2: str) -> float:
        """Calculate simple text similarity."""
        if not text1 or not text2:
            return 0.0
        
        # Simple word-based similarity
        words1 = set(text1.split())
        words2 = set(text2.split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = len(words1.intersection(words2))
        union = len(words1.union(words2))
        
        return intersection / union if union > 0 else 0.0
    
    def get_recognition_statistics(self) -> Dict[str, Any]:
        """Get comprehensive recognition statistics."""
        cache_efficiency = self.entity_cache.get_cache_efficiency_report()
        
        return {
            'recognition_stats': self.recognition_stats,
            'cache_efficiency': cache_efficiency,
            'similarity_config': self.similarity_config,
            'pattern_count': len(self.recognition_patterns),
            'performance_metrics': {
                'cache_hit_rate': (
                    self.recognition_stats['cache_hits'] / 
                    max(1, self.recognition_stats['events_processed'])
                ),
                'similarity_match_rate': (
                    self.recognition_stats['similarity_matches'] / 
                    max(1, self.recognition_stats['events_processed'])
                ),
                'entities_per_event': (
                    self.recognition_stats['entities_pre_populated'] / 
                    max(1, self.recognition_stats['events_processed'])
                )
            }
        }
    
    def reset_statistics(self) -> None:
        """Reset recognition statistics."""
        self.recognition_stats = {
            'events_processed': 0,
            'cache_hits': 0,
            'similarity_matches': 0,
            'new_recognitions': 0,
            'entities_pre_populated': 0,
            'cost_savings_estimated': 0.0
        }
        
        self.entity_cache.reset_progressive_stats()