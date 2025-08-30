"""
Mock database infrastructure for testing.

Provides realistic mock data generation and in-memory database functionality
for testing the De Onderbuik v2 system without external dependencies.
"""

import random
import uuid
import json
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from collections import defaultdict
import hashlib
from pathlib import Path


@dataclass
class MockEntity:
    """Represents a mock entity for testing."""
    name: str
    type: str  # PERSON, ORGANIZATION, LOCATION, EVENT, DATE, GENRE
    role: str  # performer, venue, organizer, etc.
    confidence: float = 0.85
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MockVenue:
    """Represents a mock venue."""
    name: str
    city: str
    address: str
    venue_type: str
    capacity: int
    coordinates: Tuple[float, float]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MockEvent:
    """Represents a mock event."""
    event_id: str
    name: str
    date: datetime
    description: str
    category: str
    venue: MockVenue
    entities: List[MockEntity]
    price_amount: float
    price_currency: str = "EUR"
    perceptual_hash: str = ""
    enrichment: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)


class MockEventGenerator:
    """Generates realistic mock events for testing."""
    
    # Dutch event venues (realistic data)
    VENUES = [
        {
            "name": "Paradiso",
            "city": "Amsterdam",
            "address": "Weteringschans 6-8, 1017 SG Amsterdam",
            "type": "music_venue",
            "capacity": 1500,
            "coordinates": (52.3676, 4.8831)
        },
        {
            "name": "Melkweg",
            "city": "Amsterdam", 
            "address": "Lijnbaansgracht 234A, 1017 PH Amsterdam",
            "type": "music_venue",
            "capacity": 1000,
            "coordinates": (52.3644, 4.8800)
        },
        {
            "name": "TivoliVredenburg",
            "city": "Utrecht",
            "address": "Vredenburgkade 11, 3511 WC Utrecht",
            "type": "concert_hall",
            "capacity": 2000,
            "coordinates": (52.0907, 5.1214)
        },
        {
            "name": "Ziggo Dome",
            "city": "Amsterdam",
            "address": "De Passage 100, 1101 AX Amsterdam",
            "type": "arena",
            "capacity": 17000,
            "coordinates": (52.3142, 4.9419)
        },
        {
            "name": "Effenaar",
            "city": "Eindhoven",
            "address": "Dommelstraat 2, 5611 CK Eindhoven",
            "type": "music_venue",
            "capacity": 1300,
            "coordinates": (51.4416, 5.4697)
        },
        {
            "name": "Doornroosje",
            "city": "Nijmegen",
            "address": "Stationsweg 70, 6515 AC Nijmegen",
            "type": "music_venue",
            "capacity": 900,
            "coordinates": (51.8426, 5.8528)
        },
        {
            "name": "Concertgebouw",
            "city": "Amsterdam",
            "address": "Concertgebouwplein 10, 1071 LN Amsterdam",
            "type": "concert_hall",
            "capacity": 2036,
            "coordinates": (52.3566, 4.8789)
        },
        {
            "name": "AFAS Live",
            "city": "Amsterdam",
            "address": "Johan Cruijff Boulevard 590, 1101 DM Amsterdam",
            "type": "arena",
            "capacity": 6000,
            "coordinates": (52.3142, 4.9419)
        }
    ]
    
    # Dutch and international artists
    ARTISTS = [
        # Dutch Electronic Artists
        {"name": "Martin Garrix", "type": "PERSON", "role": "performer", "genre": "progressive_house", "spotify": "60d24wfXkVzDSfLS6hyCjZ"},
        {"name": "Tiësto", "type": "PERSON", "role": "performer", "genre": "trance", "spotify": "2o5jDhtHVPhrJdv3cEQ99Z"},
        {"name": "Armin van Buuren", "type": "PERSON", "role": "performer", "genre": "trance", "spotify": "0SfsnGyD8FpIN4U4WCkBZ5"},
        {"name": "Hardwell", "type": "PERSON", "role": "performer", "genre": "big_room_house", "spotify": "6BrvowZBreEkXzJQMpL174"},
        {"name": "Oliver Heldens", "type": "PERSON", "role": "performer", "genre": "future_house", "spotify": "0lNa0OgLGU8s4FdgkHgEw8"},
        {"name": "Don Diablo", "type": "PERSON", "role": "performer", "genre": "future_house", "spotify": "7MqnCTCAX6SsIYYdJCQj9B"},
        {"name": "Nicky Romero", "type": "PERSON", "role": "performer", "genre": "progressive_house", "spotify": "3YcBF2ttyueytpXtEzn1Za"},
        {"name": "Afrojack", "type": "PERSON", "role": "performer", "genre": "electro_house", "spotify": "4D75GcNG95ebPtNvoNVXhz"},
        
        # International Electronic Artists
        {"name": "Charlotte de Witte", "type": "PERSON", "role": "performer", "genre": "techno", "spotify": "1DZtoJeeH1dC5WK3rX4Xyo"},
        {"name": "Carl Cox", "type": "PERSON", "role": "performer", "genre": "techno", "spotify": "6fxyWrfmjcbj5d12gXeiNV"},
        {"name": "Amelie Lens", "type": "PERSON", "role": "performer", "genre": "techno", "spotify": "4obzFoKoKRHIphyHzJ35G3"},
        {"name": "Boris Brejcha", "type": "PERSON", "role": "performer", "genre": "minimal_techno", "spotify": "1r4hJ1h58CWwUQe3MxPuau"},
        {"name": "Deadmau5", "type": "PERSON", "role": "performer", "genre": "progressive_house", "spotify": "2CIMQHirSU0MQqyYHq0eOx"},
        {"name": "Skrillex", "type": "PERSON", "role": "performer", "genre": "dubstep", "spotify": "5he5w2lnU9x7JFhnwcekXX"},
        {"name": "Calvin Harris", "type": "PERSON", "role": "performer", "genre": "edm", "spotify": "7CajNmpbOovFoOoasH2HaY"},
        
        # Dutch Bands and Other Artists
        {"name": "Kensington", "type": "PERSON", "role": "performer", "genre": "rock", "spotify": "4TXdHyuAOl3rAOFmZ6MeKz"},
        {"name": "Caro Emerald", "type": "PERSON", "role": "performer", "genre": "jazz", "spotify": "2NjfBq1NflQcKSeiDooVjY"},
        {"name": "Chef'Special", "type": "PERSON", "role": "performer", "genre": "pop_rock", "spotify": "1Cs0zKBU1kc0i8ypK3B9ai"},
        {"name": "Racoon", "type": "PERSON", "role": "performer", "genre": "rock", "spotify": "7ltDVBr6mKbRvohxheJ9h1"},
    ]
    
    # Event organizations and labels
    ORGANIZATIONS = [
        {"name": "Amsterdam Dance Event", "type": "ORGANIZATION", "role": "organizer", "category": "festival"},
        {"name": "Mysteryland", "type": "ORGANIZATION", "role": "organizer", "category": "festival"},
        {"name": "Awakenings", "type": "ORGANIZATION", "role": "organizer", "category": "techno_festival"},
        {"name": "DGTL Festival", "type": "ORGANIZATION", "role": "organizer", "category": "electronic_festival"},
        {"name": "Spinnin' Records", "type": "ORGANIZATION", "role": "label", "category": "record_label"},
        {"name": "STMPD RCRDS", "type": "ORGANIZATION", "role": "label", "category": "record_label"},
        {"name": "Armada Music", "type": "ORGANIZATION", "role": "label", "category": "record_label"},
        {"name": "Revealed Recordings", "type": "ORGANIZATION", "role": "label", "category": "record_label"},
        {"name": "Protocol Recordings", "type": "ORGANIZATION", "role": "label", "category": "record_label"},
        {"name": "Mau5trap", "type": "ORGANIZATION", "role": "label", "category": "record_label"},
    ]
    
    # Music genres and event categories
    GENRES = [
        "techno", "house", "trance", "progressive_house", "deep_house", "tech_house",
        "minimal_techno", "hardstyle", "hardcore", "drum_and_bass", "dubstep", "trap",
        "ambient", "downtempo", "jazz", "funk", "disco", "indie_rock", "pop", "hip_hop"
    ]
    
    EVENT_CATEGORIES = [
        "music", "festival", "concert", "club_night", "warehouse_party", "boat_party",
        "rooftop_party", "underground", "mainstream", "techno_night", "house_session",
        "trance_event", "jazz_night", "live_music", "dj_set", "album_launch"
    ]
    
    # Price ranges by venue type and event category
    PRICE_RANGES = {
        "music_venue": (15, 65),
        "concert_hall": (25, 85),
        "arena": (45, 150),
        "club": (10, 35),
        "festival": (75, 250),
        "underground": (5, 25)
    }
    
    def __init__(self, seed: int = 42):
        """Initialize with random seed for reproducible data."""
        self.random = random.Random(seed)
    
    def generate_events(
        self,
        count: int = 100,
        days_ahead: int = 90,
        include_past: bool = False
    ) -> List[MockEvent]:
        """
        Generate realistic mock events.
        
        Args:
            count: Number of events to generate
            days_ahead: Number of days in the future to generate events
            include_past: Whether to include past events
            
        Returns:
            List of MockEvent objects
        """
        events = []
        
        for i in range(count):
            event = self._generate_single_event(
                event_id=f"mock_event_{i:04d}",
                days_ahead=days_ahead,
                include_past=include_past
            )
            events.append(event)
        
        return events
    
    def _generate_single_event(
        self,
        event_id: str,
        days_ahead: int = 90,
        include_past: bool = False
    ) -> MockEvent:
        """Generate a single realistic mock event."""
        
        # Select random venue
        venue_data = self.random.choice(self.VENUES)
        venue = MockVenue(
            name=venue_data["name"],
            city=venue_data["city"],
            address=venue_data["address"],
            venue_type=venue_data["type"],
            capacity=venue_data["capacity"],
            coordinates=venue_data["coordinates"],
            metadata={
                "website": f"https://{venue_data['name'].lower().replace(' ', '')}.nl",
                "phone": f"+31 20 {self.random.randint(100, 999)} {self.random.randint(1000, 9999)}",
                "metro_lines": self.random.sample(["1", "2", "5", "51", "52", "53", "54"], k=self.random.randint(1, 3))
            }
        )
        
        # Generate event date
        if include_past:
            date_offset = self.random.randint(-30, days_ahead)
        else:
            date_offset = self.random.randint(1, days_ahead)
        
        event_date = datetime.now() + timedelta(
            days=date_offset,
            hours=self.random.randint(19, 23),  # Evening events
            minutes=self.random.choice([0, 30])
        )
        
        # Select artists/performers (1-4 per event)
        num_artists = self.random.choices([1, 2, 3, 4], weights=[40, 35, 20, 5])[0]
        selected_artists = self.random.sample(self.ARTISTS, k=num_artists)
        
        # Determine headliner
        headliner = selected_artists[0]
        
        # Generate event name
        if num_artists == 1:
            event_name = f"{headliner['name']} at {venue.name}"
        elif num_artists == 2:
            event_name = f"{headliner['name']} & {selected_artists[1]['name']}"
        else:
            event_name = f"{headliner['name']} and Friends"
        
        # Add special event types occasionally
        if self.random.random() < 0.15:
            special_types = ["Album Launch", "Birthday Bash", "Farewell Tour", "Exclusive Set"]
            event_name += f" - {self.random.choice(special_types)}"
        
        # Generate entities
        entities = []
        
        # Add performers
        for i, artist in enumerate(selected_artists):
            role = "headliner" if i == 0 else "support_act"
            entity = MockEntity(
                name=artist["name"],
                type=artist["type"],
                role=role,
                confidence=self.random.uniform(0.85, 0.95),
                metadata={
                    "genre": artist["genre"],
                    "spotify_id": artist.get("spotify", ""),
                    "popularity": self.random.randint(60, 95),
                    "monthly_listeners": self.random.randint(100000, 10000000)
                }
            )
            entities.append(entity)
        
        # Add venue as entity
        venue_entity = MockEntity(
            name=venue.name,
            type="ORGANIZATION",
            role="venue",
            confidence=0.95,
            metadata={
                "venue_type": venue.venue_type,
                "capacity": venue.capacity,
                "city": venue.city
            }
        )
        entities.append(venue_entity)
        
        # Add organizer occasionally
        if self.random.random() < 0.3:
            organizer = self.random.choice(self.ORGANIZATIONS)
            org_entity = MockEntity(
                name=organizer["name"],
                type=organizer["type"],
                role=organizer["role"],
                confidence=self.random.uniform(0.75, 0.90),
                metadata={
                    "category": organizer["category"]
                }
            )
            entities.append(org_entity)
        
        # Add location entity
        location_entity = MockEntity(
            name=venue.city,
            type="LOCATION",
            role="event_location",
            confidence=0.90,
            metadata={
                "country": "Netherlands",
                "region": self._get_region_for_city(venue.city)
            }
        )
        entities.append(location_entity)
        
        # Add genre entity
        primary_genre = headliner["genre"]
        genre_entity = MockEntity(
            name=primary_genre.replace("_", " ").title(),
            type="GENRE",
            role="music_style",
            confidence=0.85,
            metadata={
                "subgenre": self._get_subgenre(primary_genre),
                "bpm_range": self._get_bpm_range(primary_genre)
            }
        )
        entities.append(genre_entity)
        
        # Generate event description
        description = self._generate_event_description(
            headliner_name=headliner["name"],
            venue_name=venue.name,
            genre=primary_genre,
            num_artists=num_artists
        )
        
        # Generate pricing
        venue_type_key = venue.venue_type
        if venue_type_key not in self.PRICE_RANGES:
            venue_type_key = "music_venue"
        
        price_range = self.PRICE_RANGES[venue_type_key]
        base_price = self.random.uniform(price_range[0], price_range[1])
        
        # Adjust price based on artist popularity
        if headliner.get("spotify") and len(headliner["spotify"]) > 0:
            base_price *= self.random.uniform(1.2, 1.8)  # Known artists cost more
        
        price_amount = round(base_price, 2)
        
        # Generate perceptual hash (mock)
        hash_input = f"{event_name}_{venue.name}_{event_date.isoformat()}"
        perceptual_hash = hashlib.md5(hash_input.encode()).hexdigest()[:16]
        
        # Generate enrichment data
        enrichment = self._generate_enrichment_data(entities, venue)
        
        # Select event category
        category = self.random.choice(self.EVENT_CATEGORIES)
        
        return MockEvent(
            event_id=event_id,
            name=event_name,
            date=event_date,
            description=description,
            category=category,
            venue=venue,
            entities=entities,
            price_amount=price_amount,
            price_currency="EUR",
            perceptual_hash=perceptual_hash,
            enrichment=enrichment
        )
    
    def _generate_event_description(
        self,
        headliner_name: str,
        venue_name: str,
        genre: str,
        num_artists: int
    ) -> str:
        """Generate realistic event description."""
        
        templates = [
            f"Join us for an unforgettable night with {headliner_name} at the legendary {venue_name}.",
            f"Experience the best of {genre.replace('_', ' ')} with {headliner_name} live at {venue_name}.",
            f"{headliner_name} brings their signature sound to {venue_name} for one night only.",
            f"Don't miss {headliner_name} performing their latest tracks at {venue_name}.",
        ]
        
        description = self.random.choice(templates)
        
        if num_artists > 1:
            description += f" Featuring {num_artists} incredible artists on one stage."
        
        # Add additional details occasionally
        if self.random.random() < 0.4:
            extras = [
                "VIP packages available.",
                "Limited capacity - early booking recommended.",
                "Full bar and food available.",
                "18+ event with ID required.",
                "Coat check available on site.",
                "Public transport easily accessible."
            ]
            description += " " + self.random.choice(extras)
        
        return description
    
    def _generate_enrichment_data(
        self,
        entities: List[MockEntity],
        venue: MockVenue
    ) -> Dict[str, Any]:
        """Generate realistic enrichment data."""
        
        enrichment = {
            "spotify_ids": [],
            "instagram_handles": [],
            "websites": [],
            "knowledge_graph_ids": [],
            "social_media": {},
            "streaming_stats": {},
            "tour_dates": [],
            "collaborations": []
        }
        
        for entity in entities:
            if entity.type == "PERSON" and entity.role in ["headliner", "support_act"]:
                # Add Spotify ID if available
                if "spotify_id" in entity.metadata:
                    enrichment["spotify_ids"].append(entity.metadata["spotify_id"])
                
                # Generate Instagram handle
                instagram_handle = entity.name.lower().replace(" ", "").replace("ë", "e")
                enrichment["instagram_handles"].append(f"@{instagram_handle}")
                
                # Generate website
                website = f"https://{entity.name.lower().replace(' ', '').replace('ë', 'e')}.com"
                enrichment["websites"].append(website)
                
                # Add streaming stats
                if "monthly_listeners" in entity.metadata:
                    enrichment["streaming_stats"][entity.name] = {
                        "spotify_monthly_listeners": entity.metadata["monthly_listeners"],
                        "top_tracks": [
                            f"Track {i}" for i in range(1, self.random.randint(3, 6))
                        ]
                    }
        
        # Add venue information
        enrichment["venue_info"] = {
            "capacity": venue.capacity,
            "address": venue.address,
            "coordinates": venue.coordinates,
            "public_transport": venue.metadata.get("metro_lines", []),
            "website": venue.metadata.get("website", ""),
            "phone": venue.metadata.get("phone", "")
        }
        
        return enrichment
    
    def _get_region_for_city(self, city: str) -> str:
        """Get Dutch region for city."""
        regions = {
            "Amsterdam": "Noord-Holland",
            "Utrecht": "Utrecht",
            "Eindhoven": "Noord-Brabant",
            "Nijmegen": "Gelderland",
            "Rotterdam": "Zuid-Holland",
            "The Hague": "Zuid-Holland",
            "Groningen": "Groningen",
            "Maastricht": "Limburg"
        }
        return regions.get(city, "Noord-Holland")
    
    def _get_subgenre(self, genre: str) -> str:
        """Get subgenre for main genre."""
        subgenres = {
            "techno": "minimal techno",
            "house": "deep house",
            "trance": "uplifting trance",
            "progressive_house": "melodic progressive",
            "dubstep": "melodic dubstep",
            "drum_and_bass": "liquid dnb"
        }
        return subgenres.get(genre, genre)
    
    def _get_bpm_range(self, genre: str) -> Tuple[int, int]:
        """Get BPM range for genre."""
        bpm_ranges = {
            "techno": (120, 135),
            "house": (120, 130),
            "trance": (128, 140),
            "progressive_house": (120, 128),
            "dubstep": (140, 150),
            "drum_and_bass": (160, 180),
            "hardcore": (160, 200),
            "ambient": (60, 90)
        }
        return bpm_ranges.get(genre, (120, 130))


class LocalTestDatabase:
    """In-memory database for testing with realistic data operations."""
    
    def __init__(self):
        self.collections = {
            "enriched_events": {},
            "entity_registry": {},
            "raw_events": {},
            "perceptual_hashes": {},
            "user_queries": {}
        }
        self.embeddings = {}  # Mock vector store
        self.query_history = []
        self._setup_indexes()
    
    def _setup_indexes(self):
        """Set up mock indexes for efficient querying."""
        self.indexes = {
            "enriched_events": {
                "by_date": defaultdict(list),
                "by_venue": defaultdict(list),
                "by_city": defaultdict(list),
                "by_genre": defaultdict(list),
                "by_price_range": defaultdict(list)
            },
            "entity_registry": {
                "by_type": defaultdict(list),
                "by_name": defaultdict(list)
            }
        }
    
    def seed_data(self, event_count: int = 100, seed: int = 42) -> Dict[str, int]:
        """
        Seed database with realistic mock data.
        
        Args:
            event_count: Number of events to generate
            seed: Random seed for reproducible data
            
        Returns:
            Dictionary with counts of generated data
        """
        generator = MockEventGenerator(seed=seed)
        events = generator.generate_events(count=event_count, include_past=True)
        
        stats = {
            "events": 0,
            "entities": 0,
            "venues": set(),
            "artists": set(),
            "organizations": set()
        }
        
        # Add events to collections
        for event in events:
            # Store enriched event
            enriched_event = self._convert_event_to_enriched(event)
            self.collections["enriched_events"][event.event_id] = enriched_event
            
            # Store raw event
            raw_event = self._convert_event_to_raw(event)
            self.collections["raw_events"][event.event_id] = raw_event
            
            # Store perceptual hash
            self.collections["perceptual_hashes"][event.perceptual_hash] = {
                "event_id": event.event_id,
                "hash": event.perceptual_hash,
                "created_at": event.created_at.isoformat()
            }
            
            # Update indexes
            self._update_indexes(event.event_id, enriched_event)
            
            # Register entities
            for entity in event.entities:
                entity_id = self._generate_entity_id(entity.name, entity.type)
                
                if entity_id not in self.collections["entity_registry"]:
                    self.collections["entity_registry"][entity_id] = {
                        "id": entity_id,
                        "name": entity.name,
                        "type": entity.type,
                        "canonical_name": self._normalize_entity_name(entity.name, entity.type),
                        "metadata": entity.metadata,
                        "appears_in_events": [],
                        "created_at": event.created_at.isoformat()
                    }
                    stats["entities"] += 1
                
                # Track entity appearances
                self.collections["entity_registry"][entity_id]["appears_in_events"].append(event.event_id)
                
                # Update stats
                if entity.type == "PERSON":
                    stats["artists"].add(entity.name)
                elif entity.type == "ORGANIZATION" and entity.role == "venue":
                    stats["venues"].add(entity.name)
                elif entity.type == "ORGANIZATION":
                    stats["organizations"].add(entity.name)
            
            # Generate mock embeddings
            self._generate_mock_embeddings(event)
            
            stats["events"] += 1
        
        # Convert sets to counts
        stats["venues"] = len(stats["venues"])
        stats["artists"] = len(stats["artists"])
        stats["organizations"] = len(stats["organizations"])
        
        return stats
    
    def _convert_event_to_enriched(self, event: MockEvent) -> Dict[str, Any]:
        """Convert MockEvent to enriched event format."""
        return {
            "id": event.event_id,
            "event_name": event.name,
            "event_date": event.date.isoformat(),
            "event_description": event.description,
            "event_category": event.category,
            
            # Venue fields (flattened)
            "venue_name": event.venue.name,
            "venue_city": event.venue.city,
            "venue_address": event.venue.address,
            "venue_type": event.venue.venue_type,
            "venue_capacity": event.venue.capacity,
            "venue_lat": event.venue.coordinates[0],
            "venue_lng": event.venue.coordinates[1],
            
            # Price fields
            "price_amount": event.price_amount,
            "price_currency": event.price_currency,
            
            # Entities
            "entities": [
                {
                    "name": e.name,
                    "type": e.type,
                    "role": e.role,
                    "confidence": e.confidence,
                    "metadata": e.metadata
                }
                for e in event.entities
            ],
            
            # Enrichment data
            "enrichment": event.enrichment,
            
            # Search optimization
            "search_text": self._generate_search_text(event),
            
            # Metadata
            "created_at": event.created_at.isoformat(),
            "perceptual_hash": event.perceptual_hash,
            "embedding_id": f"emb_{event.event_id}"
        }
    
    def _convert_event_to_raw(self, event: MockEvent) -> Dict[str, Any]:
        """Convert MockEvent to raw event format."""
        return {
            "id": event.event_id,
            "raw_text": f"{event.name} at {event.venue.name} on {event.date.strftime('%B %d, %Y')}. {event.description}",
            "image_data": {
                "perceptual_hash": event.perceptual_hash,
                "dimensions": (800, 600),  # Mock dimensions
                "file_size": 1024 * random.randint(100, 500)  # Mock file size
            },
            "extraction_metadata": {
                "confidence": 0.85,
                "processing_time_ms": random.randint(800, 1500),
                "model_used": "mock_multimodal_model_v1"
            },
            "created_at": event.created_at.isoformat()
        }
    
    def _generate_search_text(self, event: MockEvent) -> str:
        """Generate searchable text for event."""
        text_parts = [
            event.name,
            event.description,
            event.venue.name,
            event.venue.city,
            event.category
        ]
        
        # Add entity names
        for entity in event.entities:
            text_parts.append(entity.name)
            if entity.metadata.get("genre"):
                text_parts.append(entity.metadata["genre"])
        
        return " ".join(text_parts).lower()
    
    def _update_indexes(self, event_id: str, enriched_event: Dict[str, Any]):
        """Update search indexes for efficient querying."""
        # Date index
        event_date = enriched_event["event_date"][:10]  # YYYY-MM-DD
        self.indexes["enriched_events"]["by_date"][event_date].append(event_id)
        
        # Venue index
        venue_name = enriched_event["venue_name"]
        self.indexes["enriched_events"]["by_venue"][venue_name].append(event_id)
        
        # City index
        city = enriched_event["venue_city"]
        self.indexes["enriched_events"]["by_city"][city].append(event_id)
        
        # Price range index
        price = enriched_event["price_amount"]
        price_range = self._get_price_range(price)
        self.indexes["enriched_events"]["by_price_range"][price_range].append(event_id)
        
        # Genre index (from entities)
        for entity in enriched_event["entities"]:
            if entity["type"] == "GENRE":
                genre = entity["name"].lower()
                self.indexes["enriched_events"]["by_genre"][genre].append(event_id)
    
    def _get_price_range(self, price: float) -> str:
        """Get price range category."""
        if price < 20:
            return "budget"
        elif price < 50:
            return "moderate"
        elif price < 100:
            return "premium"
        else:
            return "luxury"
    
    def _generate_mock_embeddings(self, event: MockEvent):
        """Generate mock embeddings for event."""
        # Create deterministic but varied embeddings
        seed_text = f"{event.name}_{event.venue.name}_{event.category}"
        random.seed(hash(seed_text) % (2**32))
        
        # Generate 768-dimensional embedding (common size)
        embedding = [random.gauss(0, 1) for _ in range(768)]
        
        self.embeddings[f"emb_{event.event_id}"] = {
            "vector": embedding,
            "metadata": {
                "event_id": event.event_id,
                "venue": event.venue.name,
                "category": event.category,
                "date": event.date.isoformat()
            }
        }
    
    def _generate_entity_id(self, name: str, entity_type: str) -> str:
        """Generate consistent entity ID."""
        normalized = self._normalize_entity_name(name, entity_type)
        return hashlib.md5(normalized.encode()).hexdigest()[:12]
    
    def _normalize_entity_name(self, name: str, entity_type: str) -> str:
        """Normalize entity name for deduplication."""
        cleaned = name.lower().strip()
        cleaned = ''.join(c for c in cleaned if c.isalnum() or c.isspace())
        words = sorted(cleaned.split())
        canonical = ' '.join(words)
        return f"{canonical}_{entity_type.lower()}"
    
    async def query(
        self,
        collection: str,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        sort_by: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Query mock database with filters.
        
        Args:
            collection: Collection name to query
            filters: Query filters
            limit: Maximum results to return
            sort_by: Field to sort by
            
        Returns:
            List of matching documents
        """
        if collection not in self.collections:
            return []
        
        results = []
        
        # Use indexes for efficient querying when possible
        candidate_ids = self._get_candidates_from_indexes(collection, filters)
        
        if candidate_ids is not None:
            # Use indexed candidates
            for doc_id in candidate_ids:
                if doc_id in self.collections[collection]:
                    doc = self.collections[collection][doc_id]
                    if self._matches_filters(doc, filters or {}):
                        results.append(doc)
                        if len(results) >= limit:
                            break
        else:
            # Full scan
            for doc_id, doc in self.collections[collection].items():
                if self._matches_filters(doc, filters or {}):
                    results.append(doc)
                    if len(results) >= limit:
                        break
        
        # Sort results
        if sort_by and results:
            reverse = sort_by.startswith("-")
            field = sort_by.lstrip("-")
            
            try:
                results.sort(
                    key=lambda x: x.get(field, ""),
                    reverse=reverse
                )
            except TypeError:
                # Handle mixed types
                pass
        
        return results
    
    def _get_candidates_from_indexes(
        self,
        collection: str,
        filters: Optional[Dict[str, Any]]
    ) -> Optional[List[str]]:
        """Get candidate document IDs from indexes."""
        if not filters or collection not in self.indexes:
            return None
        
        candidates = None
        
        # Check for indexed fields
        if "venue_name" in filters:
            venue_candidates = self.indexes[collection]["by_venue"].get(filters["venue_name"], [])
            candidates = set(venue_candidates) if candidates is None else candidates.intersection(venue_candidates)
        
        if "venue_city" in filters:
            city_candidates = self.indexes[collection]["by_city"].get(filters["venue_city"], [])
            candidates = set(city_candidates) if candidates is None else candidates.intersection(city_candidates)
        
        return list(candidates) if candidates is not None else None
    
    def _matches_filters(self, doc: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        """Check if document matches all filters."""
        for field, condition in filters.items():
            if isinstance(condition, dict):
                # Handle operators like >=, <=, ==
                for op, value in condition.items():
                    doc_value = doc.get(field)
                    if doc_value is None:
                        return False
                    
                    if op == ">=":
                        if doc_value < value:
                            return False
                    elif op == "<=":
                        if doc_value > value:
                            return False
                    elif op == "==":
                        if doc_value != value:
                            return False
                    elif op == "!=":
                        if doc_value == value:
                            return False
                    elif op == "in":
                        if doc_value not in value:
                            return False
                    elif op == "contains":
                        if value.lower() not in str(doc_value).lower():
                            return False
            else:
                # Direct equality
                if doc.get(field) != condition:
                    return False
        
        return True
    
    async def vector_search(
        self,
        query_vector: List[float],
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Perform mock vector similarity search.
        
        Args:
            query_vector: Query embedding vector
            top_k: Number of top results to return
            filters: Optional metadata filters
            
        Returns:
            List of similar embeddings with similarity scores
        """
        results = []
        
        for emb_id, emb_data in self.embeddings.items():
            # Calculate mock similarity (cosine similarity approximation)
            similarity = self._calculate_mock_similarity(query_vector, emb_data["vector"])
            
            # Apply metadata filters
            if filters and not self._matches_filters(emb_data["metadata"], filters):
                continue
            
            results.append({
                "id": emb_id,
                "similarity": similarity,
                "metadata": emb_data["metadata"]
            })
        
        # Sort by similarity and return top k
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:top_k]
    
    def _calculate_mock_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate mock similarity between vectors."""
        # Simplified similarity calculation for testing
        min_len = min(len(vec1), len(vec2))
        if min_len == 0:
            return 0.0
        
        dot_product = sum(a * b for a, b in zip(vec1[:min_len], vec2[:min_len]))
        magnitude1 = sum(a * a for a in vec1[:min_len]) ** 0.5
        magnitude2 = sum(b * b for b in vec2[:min_len]) ** 0.5
        
        if magnitude1 == 0 or magnitude2 == 0:
            return 0.0
        
        cosine_similarity = dot_product / (magnitude1 * magnitude2)
        # Normalize from [-1, 1] to [0, 1] for test compatibility
        return (cosine_similarity + 1) / 2
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get database statistics."""
        return {
            "collections": {
                name: len(docs) for name, docs in self.collections.items()
            },
            "embeddings": len(self.embeddings),
            "indexes": {
                collection: {
                    index_name: len(index_data)
                    for index_name, index_data in indexes.items()
                }
                for collection, indexes in self.indexes.items()
            }
        }


# Pytest fixtures for easy use in tests
import pytest

@pytest.fixture
def mock_event_generator():
    """Provide MockEventGenerator instance."""
    return MockEventGenerator(seed=42)

@pytest.fixture
def test_database():
    """Provide seeded test database."""
    db = LocalTestDatabase()
    stats = db.seed_data(event_count=50, seed=42)
    return db

@pytest.fixture
def large_test_database():
    """Provide large seeded test database for performance testing."""
    db = LocalTestDatabase()
    stats = db.seed_data(event_count=500, seed=42)
    return db

@pytest.fixture
def mock_firestore_client(test_database):
    """Mock Firestore client that uses local test database."""
    
    class MockFirestoreClient:
        def __init__(self, db: LocalTestDatabase):
            self.db = db
        
        def collection(self, name: str):
            return MockCollection(self.db, name)
        
        async def batch(self):
            return MockBatch(self.db)
    
    class MockCollection:
        def __init__(self, db: LocalTestDatabase, collection_name: str):
            self.db = db
            self.collection_name = collection_name
        
        def where(self, field: str, op: str, value: Any):
            return MockQuery(self.db, self.collection_name, {field: {op: value}})
        
        async def add(self, data: Dict[str, Any]) -> MockDocumentReference:
            doc_id = str(uuid.uuid4())
            self.db.collections[self.collection_name][doc_id] = data
            return MockDocumentReference(doc_id, data)
        
        def document(self, doc_id: str):
            return MockDocumentReference(doc_id, self.db.collections[self.collection_name].get(doc_id))
    
    class MockQuery:
        def __init__(self, db: LocalTestDatabase, collection_name: str, filters: Dict[str, Any]):
            self.db = db
            self.collection_name = collection_name
            self.filters = filters
        
        def where(self, field: str, op: str, value: Any):
            self.filters[field] = {op: value}
            return self
        
        def order_by(self, field: str):
            return self
        
        def limit(self, count: int):
            self.limit_count = count
            return self
        
        async def get(self):
            results = await self.db.query(
                self.collection_name,
                self.filters,
                getattr(self, 'limit_count', 100)
            )
            return [MockDocument(doc) for doc in results]
    
    class MockDocument:
        def __init__(self, data: Dict[str, Any]):
            self.data = data
            self.id = data.get("id", str(uuid.uuid4()))
        
        def to_dict(self):
            return self.data
    
    class MockDocumentReference:
        def __init__(self, doc_id: str, data: Optional[Dict[str, Any]]):
            self.id = doc_id
            self.data = data
        
        async def get(self):
            return MockDocument(self.data) if self.data else None
        
        async def update(self, updates: Dict[str, Any]):
            if self.data:
                self.data.update(updates)
    
    class MockBatch:
        def __init__(self, db: LocalTestDatabase):
            self.db = db
            self.operations = []
        
        def set(self, doc_ref: MockDocumentReference, data: Dict[str, Any]):
            self.operations.append(("set", doc_ref, data))
        
        async def commit(self):
            for op, doc_ref, data in self.operations:
                if op == "set":
                    # Simulate batch write
                    pass
    
    return MockFirestoreClient(test_database)
