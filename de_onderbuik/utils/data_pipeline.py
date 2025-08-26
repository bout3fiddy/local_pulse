"""
Data pipeline infrastructure for event processing.

This module provides the foundational data storage pipeline architecture that
transforms raw event data into enriched, queryable event information through
a structured Firestore collection hierarchy.

Key Features:
- Flattened data structures for easier LLM querying
- Perceptual hash-based deduplication
- Polymorphic event models based on category
- Transaction support for atomic operations
- Comprehensive error handling
"""

try:
    from google.cloud import firestore
except ImportError:
    # Allow imports to work without Google Cloud SDK for testing
    firestore = None

from typing import Dict, List, Optional, Union, Any
from datetime import datetime
import uuid
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Literal
import logging
from de_onderbuik.utils.logging_config import get_logger

logger = get_logger(__name__)


class DataPipelineManager:
    """Manages data flow through the pipeline stages with deduplication support."""

    def __init__(self, project_id: Optional[str] = None):
        """
        Initialize the DataPipelineManager.
        
        Args:
            project_id: GCP project ID. If None, uses default credentials.
        """
        if firestore is None:
            raise ImportError("google-cloud-firestore is required for DataPipelineManager")
            
        self.db = firestore.Client(project=project_id) if project_id else firestore.Client()
        self.raw_events = self.db.collection('raw_events')
        self.enriched_events = self.db.collection('enriched_events')
        self.processing_queue = self.db.collection('processing_queue')
        self.processed_images = self.db.collection('processed_images')
        self.poster_segments = self.db.collection('poster_segments')

    def check_duplicate_image(self, image_phash: str) -> Optional[Dict]:
        """
        Check if image has been processed before based on perceptual hash.
        
        Args:
            image_phash: Perceptual hash of the image
            
        Returns:
            Dictionary with existing image data if found, None otherwise
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            results = (self.processed_images
                      .where(filter=FieldFilter('phash', '==', image_phash))
                      .limit(1)
                      .get())
            
            if results:
                doc = results[0]
                # Update last_seen_at and increment count
                doc.reference.update({
                    'last_seen_at': firestore.SERVER_TIMESTAMP,
                    'processing_count': firestore.Increment(1)
                })
                return {'id': doc.id, **doc.to_dict()}
            return None
        except Exception as e:
            logger.error(f"Error checking duplicate image: {e}")
            raise

    def check_duplicate_segment(self, segment_phash: str) -> Optional[Dict]:
        """
        Check if poster segment has been processed before based on perceptual hash.
        
        Args:
            segment_phash: Perceptual hash of the poster segment
            
        Returns:
            Dictionary with existing segment data if found, None otherwise
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            results = (self.poster_segments
                      .where(filter=FieldFilter('phash', '==', segment_phash))
                      .limit(1)
                      .get())
            
            if results:
                doc = results[0]
                # Update last_seen_at and increment count
                doc.reference.update({
                    'last_seen_at': firestore.SERVER_TIMESTAMP,
                    'occurrence_count': firestore.Increment(1)
                })
                return {'id': doc.id, **doc.to_dict()}
            return None
        except Exception as e:
            logger.error(f"Error checking duplicate segment: {e}")
            raise

    def register_processed_image(self, image_phash: str, image_url: str,
                                poster_regions: List[Dict], metadata: Dict) -> str:
        """
        Register a newly processed image in the deduplication index.
        
        Args:
            image_phash: Perceptual hash of the image
            image_url: URL or path to the image
            poster_regions: List of detected poster regions
            metadata: Additional image metadata
            
        Returns:
            Document ID of the created record
        """
        try:
            doc_data = {
                'phash': image_phash,
                'image_url': image_url,
                'first_processed_at': firestore.SERVER_TIMESTAMP,
                'last_seen_at': firestore.SERVER_TIMESTAMP,
                'processing_count': 1,
                'raw_event_ids': [],
                'poster_regions': poster_regions,
                'image_metadata': metadata
            }
            doc_ref = self.processed_images.add(doc_data)[1]
            return doc_ref.id
        except Exception as e:
            logger.error(f"Error registering processed image: {e}")
            raise

    def register_poster_segment(self, segment_phash: str, parent_image_phash: str,
                               analysis: Dict, bounding_box: Dict, confidence: float) -> str:
        """
        Register a newly processed poster segment in the deduplication index.
        
        Args:
            segment_phash: Perceptual hash of the segment
            parent_image_phash: Perceptual hash of the parent image
            analysis: Multimodal analysis results
            bounding_box: Region coordinates
            confidence: Detection confidence score
            
        Returns:
            Document ID of the created record
        """
        try:
            doc_data = {
                'phash': segment_phash,
                'parent_image_phash': parent_image_phash,
                'analysis': analysis,
                'processed_at': firestore.SERVER_TIMESTAMP,
                'last_seen_at': firestore.SERVER_TIMESTAMP,
                'occurrence_count': 1,
                'enriched_event_ids': [],
                'bounding_box': bounding_box,
                'confidence_score': confidence
            }
            doc_ref = self.poster_segments.add(doc_data)[1]
            return doc_ref.id
        except Exception as e:
            logger.error(f"Error registering poster segment: {e}")
            raise

    def create_raw_event(self, image_url: str, extracted_data: List[Dict],
                        metadata: Dict) -> str:
        """
        Create a new raw event document with flattened structure and deduplication info.
        
        Args:
            image_url: URL or path to the source image
            extracted_data: Raw extraction results from multimodal AI
            metadata: Processing metadata including model info and phashes
            
        Returns:
            Document ID of the created raw event
        """
        try:
            # Check for duplicate image
            image_phash = metadata.get('image_phash')
            duplicate_info = self.check_duplicate_image(image_phash) if image_phash else None

            # Flatten metadata fields
            doc_data = {
                'imageUrl': image_url,
                'image_phash': image_phash,
                'extractedData': extracted_data,
                'extraction_model': metadata.get('model'),  # From OpenRouter config
                'extraction_model_provider': metadata.get('model_provider', 'openrouter'),
                'extraction_confidence': metadata.get('confidence'),
                'extraction_timestamp': firestore.SERVER_TIMESTAMP,
                'extraction_agent_id': metadata.get('agent_id'),
                'extraction_processing_time_ms': metadata.get('processing_time_ms'),
                'extraction_poster_regions': metadata.get('poster_regions', 0),
                'unique_segments_processed': metadata.get('unique_segments_processed', 0),
                'segment_phashes': metadata.get('segment_phashes', []),
                'processingStatus': 'duplicate' if duplicate_info else 'extracted',
                'is_duplicate': bool(duplicate_info),
                'original_event_id': (duplicate_info.get('raw_event_ids', [None])[0] 
                                    if duplicate_info and duplicate_info.get('raw_event_ids') 
                                    else None)
            }

            # Add image metadata if provided
            if 'image_metadata' in metadata:
                img_meta = metadata['image_metadata']
                doc_data.update({
                    'image_format': img_meta.get('format'),
                    'image_width': img_meta.get('width'),
                    'image_height': img_meta.get('height'),
                    'image_size_bytes': img_meta.get('size_bytes')
                })

            doc_ref = self.raw_events.add(doc_data)[1]

            # Update processed_images collection with new raw_event_id if not duplicate
            if not duplicate_info and image_phash:
                self.register_processed_image(
                    image_phash, 
                    image_url,
                    metadata.get('poster_regions', []),
                    metadata.get('image_metadata', {})
                )
                # Update with the raw_event_id
                from google.cloud.firestore_v1.base_query import FieldFilter
                
                processed_img_docs = (self.processed_images
                                    .where(filter=FieldFilter('phash', '==', image_phash))
                                    .limit(1)
                                    .get())
                if processed_img_docs:
                    processed_img_docs[0].reference.update({
                        'raw_event_ids': firestore.ArrayUnion([doc_ref.id])
                    })

            return doc_ref.id
        except Exception as e:
            logger.error(f"Error creating raw event: {e}")
            raise

    def transition_raw_event_status(self, doc_id: str, new_status: str,
                                   error_details: Optional[Dict] = None) -> None:
        """
        Update raw event processing status with flattened error fields.
        
        Args:
            doc_id: Document ID of the raw event
            new_status: New processing status
            error_details: Optional error information
        """
        try:
            update_data = {'processingStatus': new_status}
            if error_details:
                update_data.update({
                    'error_message': error_details.get('message'),
                    'error_code': error_details.get('code'),
                    'error_timestamp': firestore.SERVER_TIMESTAMP
                })
            self.raw_events.document(doc_id).update(update_data)
        except Exception as e:
            logger.error(f"Error updating raw event status: {e}")
            raise

    def _prepare_enriched_data_for_creation(self, raw_event_id: str, enriched_data: Dict) -> Dict:
        """
        Prepare enriched event data with polymorphic, flattened structure based on category.
        
        Args:
            raw_event_id: ID of the source raw event
            enriched_data: Enriched event data
            
        Returns:
            Flattened document data ready for Firestore
        """
        category = enriched_data.get('category')
        if not category:
            raise ValueError("'category' is a required field for enriched events")

        doc_data = {
            'id': str(uuid.uuid4()),
            'rawEventId': raw_event_id,
            'eventName': enriched_data.get('eventName'),
            'startDate': enriched_data.get('startDate'),
            'endDate': enriched_data.get('endDate'),
            'category': category,
            'description': enriched_data.get('description', '')[:100]  # Truncate to 100 chars
        }

        # Flatten common venue data
        if 'venue' in enriched_data:
            venue = enriched_data['venue']
            doc_data.update({
                'venue_name': venue.get('name'),
                'venue_address': venue.get('address'),
                'venue_latitude': venue.get('coordinates', {}).get('lat'),
                'venue_longitude': venue.get('coordinates', {}).get('lng'),
                'venue_type': venue.get('venueType'),
                'venue_capacity': venue.get('capacity')
            })

        # Add category-specific fields
        if category == 'music':
            # Flatten artists data (up to 10 artists)
            artists = enriched_data.get('artists', [])
            doc_data['artist_count'] = len(artists)
            all_artist_names = []
            all_genres = set()

            for i, artist in enumerate(artists[:10], 1):
                doc_data[f'artist_{i}_name'] = artist.get('name')
                genres = artist.get('genres', [])
                doc_data[f'artist_{i}_genres'] = ','.join(genres) if genres else None
                doc_data[f'artist_{i}_spotify_id'] = artist.get('spotifyId')
                doc_data[f'artist_{i}_musicbrainz_id'] = artist.get('musicbrainzId')
                doc_data[f'artist_{i}_popularity'] = artist.get('popularity')

                if artist.get('name'):
                    all_artist_names.append(artist['name'])
                all_genres.update(genres)

            doc_data['all_artist_names'] = ','.join(all_artist_names)
            doc_data['all_genres'] = ','.join(sorted(all_genres))

        elif category == 'sports':
            sports_data = enriched_data.get('sports_details', {})
            doc_data.update({
                'sport': sports_data.get('sport'),
                'league': sports_data.get('league'),
                'home_team_name': sports_data.get('home_team_name'),
                'away_team_name': sports_data.get('away_team_name'),
                'participant_count': sports_data.get('participant_count', 2),
                'all_participant_names': sports_data.get('all_participant_names', ''),
            })

        elif category == 'conference':
            conf_data = enriched_data.get('conference_details', {})
            speakers = conf_data.get('speakers', [])
            doc_data['conference_topic'] = conf_data.get('topic')
            doc_data['speaker_count'] = len(speakers)
            all_speaker_names = [s.get('name') for s in speakers if s.get('name')]
            doc_data['all_speaker_names'] = ','.join(all_speaker_names)

            for i, speaker in enumerate(speakers[:5], 1):  # Support up to 5 speakers
                doc_data[f'speaker_{i}_name'] = speaker.get('name')
                doc_data[f'speaker_{i}_affiliation'] = speaker.get('affiliation')
                doc_data[f'speaker_{i}_talk_title'] = speaker.get('talk_title')

        # Flatten common price data
        if 'price' in enriched_data:
            price = enriched_data['price']
            doc_data.update({
                'price_amount': price.get('amount'),
                'price_currency': price.get('currency', 'USD'),
                'price_type': price.get('type', 'fixed')
            })

        # Flatten tags
        tags = enriched_data.get('tags', [])
        doc_data['tags'] = ','.join(tags) if tags else ''

        # Flatten enrichment metadata
        enrich_meta = enriched_data.get('enrichmentMetadata', {})
        doc_data.update({
            'enrichment_timestamp': firestore.SERVER_TIMESTAMP,
            'enrichment_sources': ','.join(enrich_meta.get('sources', [])),
            'enrichment_agent': enrich_meta.get('enrichmentAgent'),
            'enrichment_cache_hits': enrich_meta.get('cacheHits', 0),
            'enrichment_time_ms': enrich_meta.get('enrichmentTime_ms')
        })

        return doc_data

    def create_enriched_event(self, raw_event_id: str, enriched_data: Dict) -> str:
        """
        Create enriched event with a polymorphic, flattened structure based on category.
        
        Args:
            raw_event_id: ID of the source raw event
            enriched_data: Enriched event data
            
        Returns:
            Document ID of the created enriched event
        """
        try:
            doc_data = self._prepare_enriched_data_for_creation(raw_event_id, enriched_data)
            doc_ref = self.enriched_events.add(doc_data)[1]
            return doc_ref.id
        except Exception as e:
            logger.error(f"Error creating enriched event: {e}")
            raise

    def atomic_enrichment_update(self, raw_event_id: str, enriched_data: Dict) -> str:
        """
        Atomically create enriched event and update raw event status.
        
        Args:
            raw_event_id: ID of the source raw event
            enriched_data: Enriched event data
            
        Returns:
            Document ID of the created enriched event
        """
        transaction = self.db.transaction()

        @firestore.transactional
        def update_in_transaction(transaction):
            # Prepare enriched event data
            enriched_ref = self.enriched_events.document()
            flattened_data = self._prepare_enriched_data_for_creation(raw_event_id, enriched_data)
            flattened_data['id'] = enriched_ref.id

            # Create enriched event
            transaction.set(enriched_ref, flattened_data)

            # Update raw event status
            raw_ref = self.raw_events.document(raw_event_id)
            transaction.update(raw_ref, {
                'processingStatus': 'completed',
                'enrichedEventId': enriched_ref.id
            })

            return enriched_ref.id

        try:
            return update_in_transaction(transaction)
        except Exception as e:
            logger.error(f"Error in atomic enrichment update: {e}")
            raise

    def queue_processing_task(self, task_type: str, payload: Dict, priority: int = 5) -> str:
        """
        Add task to processing queue.
        
        Args:
            task_type: Type of task (e.g., 'image_processing', 'enrichment')
            payload: Task-specific data
            priority: Priority level (0=high, 10=low)
            
        Returns:
            Document ID of the queued task
        """
        try:
            task_data = {
                'type': task_type,
                'priority': priority,
                'payload': payload,
                'status': 'pending',
                'createdAt': firestore.SERVER_TIMESTAMP,
                'retryCount': 0,
                'maxRetries': 3
            }
            doc_ref = self.processing_queue.add(task_data)[1]
            return doc_ref.id
        except Exception as e:
            logger.error(f"Error queuing processing task: {e}")
            raise

    def get_pending_tasks(self, task_type: str, limit: int = 10) -> List[Dict]:
        """
        Retrieve pending tasks from queue.
        
        Args:
            task_type: Type of tasks to retrieve
            limit: Maximum number of tasks to return
            
        Returns:
            List of pending tasks
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            query = (self.processing_queue
                    .where(filter=FieldFilter('type', '==', task_type))
                    .where(filter=FieldFilter('status', '==', 'pending'))
                    .order_by('priority')
                    .order_by('createdAt')
                    .limit(limit))
            return [{'id': doc.id, **doc.to_dict()} for doc in query.stream()]
        except Exception as e:
            logger.error(f"Error retrieving pending tasks: {e}")
            raise

    def update_task_status(self, task_id: str, status: str, 
                          error_details: Optional[Dict] = None) -> None:
        """
        Update task status in processing queue.
        
        Args:
            task_id: Document ID of the task
            status: New status ('processing', 'completed', 'failed')
            error_details: Optional error information for failed tasks
        """
        try:
            update_data = {
                'status': status,
                'startedAt' if status == 'processing' else 'completedAt': firestore.SERVER_TIMESTAMP
            }
            
            if error_details:
                update_data.update({
                    'error_message': error_details.get('message'),
                    'error_code': error_details.get('code'),
                    'error_timestamp': firestore.SERVER_TIMESTAMP,
                    'error_stack_trace': error_details.get('stack_trace'),
                    'retryCount': firestore.Increment(1)
                })
            
            self.processing_queue.document(task_id).update(update_data)
        except Exception as e:
            logger.error(f"Error updating task status: {e}")
            raise


# Pydantic Models for Data Validation

class BaseEnrichedEventModel(BaseModel):
    """Base flattened event model for common fields."""
    
    eventName: str = Field(..., min_length=1, max_length=200)
    startDate: datetime
    endDate: Optional[datetime] = None
    category: str

    # Venue fields (flattened)
    venue_name: str
    venue_address: str
    venue_latitude: float
    venue_longitude: float
    venue_type: str
    venue_capacity: Optional[int] = None

    # Price fields (flattened)
    price_amount: Optional[float] = None
    price_currency: str = 'USD'
    price_type: str = 'fixed'  # 'fixed', 'from', 'free'

    # Other fields
    tags: str = ''  # Comma-separated
    description: str = Field(..., max_length=100)

    # Enrichment metadata (flattened)
    enrichment_sources: str  # Comma-separated
    enrichment_agent: str
    enrichment_cache_hits: int = 0
    enrichment_time_ms: Optional[int] = None

    @field_validator('venue_latitude')
    @classmethod
    def validate_latitude(cls, v):
        if not (-90 <= v <= 90):
            raise ValueError('Invalid latitude: must be between -90 and 90')
        return v

    @field_validator('venue_longitude')
    @classmethod
    def validate_longitude(cls, v):
        if not (-180 <= v <= 180):
            raise ValueError('Invalid longitude: must be between -180 and 180')
        return v

    @model_validator(mode='after')
    def validate_end_date(self):
        if self.endDate and self.endDate < self.startDate:
            raise ValueError('End date must be after start date')
        return self

    @field_validator('price_type')
    @classmethod
    def validate_price_type(cls, v):
        if v not in ['fixed', 'from', 'free']:
            raise ValueError('Price type must be one of: fixed, from, free')
        return v


class MusicEventDetails(BaseModel):
    """Music-specific event fields."""
    
    artist_count: int = Field(ge=0)
    all_artist_names: str
    all_genres: str
    
    # Individual artist fields (up to 10 artists)
    artist_1_name: Optional[str] = None
    artist_1_genres: Optional[str] = None
    artist_1_spotify_id: Optional[str] = None
    artist_1_musicbrainz_id: Optional[str] = None
    artist_1_popularity: Optional[int] = None
    
    artist_2_name: Optional[str] = None
    artist_2_genres: Optional[str] = None
    artist_2_spotify_id: Optional[str] = None
    artist_2_musicbrainz_id: Optional[str] = None
    artist_2_popularity: Optional[int] = None
    
    artist_3_name: Optional[str] = None
    artist_3_genres: Optional[str] = None
    artist_3_spotify_id: Optional[str] = None
    artist_3_musicbrainz_id: Optional[str] = None
    artist_3_popularity: Optional[int] = None


class SportsEventDetails(BaseModel):
    """Sports-specific event fields."""
    
    sport: str
    league: Optional[str] = None
    home_team_name: str
    away_team_name: str
    participant_count: int = Field(ge=2)
    all_participant_names: str


class ConferenceEventDetails(BaseModel):
    """Conference-specific event fields."""
    
    conference_topic: str
    speaker_count: int = Field(ge=0)
    all_speaker_names: str
    
    # Individual speaker fields (up to 5 speakers)
    speaker_1_name: Optional[str] = None
    speaker_1_affiliation: Optional[str] = None
    speaker_1_talk_title: Optional[str] = None
    
    speaker_2_name: Optional[str] = None
    speaker_2_affiliation: Optional[str] = None
    speaker_2_talk_title: Optional[str] = None
    
    speaker_3_name: Optional[str] = None
    speaker_3_affiliation: Optional[str] = None
    speaker_3_talk_title: Optional[str] = None


class MusicEnrichedEventModel(BaseEnrichedEventModel, MusicEventDetails):
    """Complete music event model."""
    category: Literal['music']


class SportsEnrichedEventModel(BaseEnrichedEventModel, SportsEventDetails):
    """Complete sports event model."""
    category: Literal['sports']


class ConferenceEnrichedEventModel(BaseEnrichedEventModel, ConferenceEventDetails):
    """Complete conference event model."""
    category: Literal['conference']


# Union type for polymorphic validation
FlattenedEnrichedEventModel = Union[
    MusicEnrichedEventModel, 
    SportsEnrichedEventModel, 
    ConferenceEnrichedEventModel
]


def validate_enriched_event(event_data: dict) -> BaseModel:
    """
    Validate enriched event data based on category.
    
    Args:
        event_data: Event data dictionary
        
    Returns:
        Validated Pydantic model instance
        
    Raises:
        ValueError: If category is missing or unknown
        ValidationError: If data doesn't match the model
    """
    category = event_data.get('category')
    
    if category == 'music':
        return MusicEnrichedEventModel(**event_data)
    elif category == 'sports':
        return SportsEnrichedEventModel(**event_data)
    elif category == 'conference':
        return ConferenceEnrichedEventModel(**event_data)
    else:
        # Fallback to base model for unknown categories
        return BaseEnrichedEventModel(**event_data)


class RawEventModel(BaseModel):
    """Model for raw event validation."""
    
    imageUrl: str
    image_phash: Optional[str] = None
    extractedData: List[Dict[str, Any]]
    extraction_model: str
    extraction_model_provider: str = 'openrouter'
    extraction_confidence: Optional[float] = None
    extraction_agent_id: str
    extraction_processing_time_ms: Optional[int] = None
    extraction_poster_regions: int = Field(ge=0)
    unique_segments_processed: int = Field(ge=0)
    segment_phashes: List[str] = []
    processingStatus: str = 'extracted'
    is_duplicate: bool = False
    original_event_id: Optional[str] = None
    
    # Image metadata
    image_format: Optional[str] = None
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    image_size_bytes: Optional[int] = None
    
    # Error fields
    error_message: Optional[str] = None
    error_code: Optional[str] = None

    @field_validator('processingStatus')
    @classmethod
    def validate_processing_status(cls, v):
        valid_statuses = ['extracted', 'enriching', 'completed', 'failed', 'duplicate']
        if v not in valid_statuses:
            raise ValueError(f'Processing status must be one of: {valid_statuses}')
        return v


class ProcessingTaskModel(BaseModel):
    """Model for processing queue task validation."""
    
    type: str
    priority: int = Field(ge=0, le=10)
    payload: Dict[str, Any]
    status: str = 'pending'
    retryCount: int = Field(ge=0)
    maxRetries: int = Field(ge=1)
    assignedAgent: Optional[str] = None
    
    # Error fields
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    error_stack_trace: Optional[str] = None

    @field_validator('status')
    @classmethod
    def validate_status(cls, v):
        valid_statuses = ['pending', 'processing', 'completed', 'failed']
        if v not in valid_statuses:
            raise ValueError(f'Status must be one of: {valid_statuses}')
        return v

    @field_validator('type')
    @classmethod
    def validate_type(cls, v):
        valid_types = ['image_processing', 'enrichment']
        if v not in valid_types:
            raise ValueError(f'Task type must be one of: {valid_types}')
        return v
