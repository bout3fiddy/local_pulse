"""
Query strategy definitions for entity enrichment.

Extracted from IntelligentQueryBuilder to follow bacterial code principles.
Each strategy defines search keywords for specific enrichment goals.
"""
from typing import Dict, List
from dataclasses import dataclass


@dataclass
class EntityStrategy:
    """Strategy definition for enriching a specific entity type."""
    entity_type: str
    enrichment_goals: Dict[str, str]
    default_goals: List[str]


class QueryStrategies:
    """Centralized query strategies for different entity types."""
    
    @staticmethod
    def get_music_strategies() -> EntityStrategy:
        """Get query strategies for music entities (artists, bands)."""
        return EntityStrategy(
            entity_type='artist',
            enrichment_goals={
                'biography': 'biography band history formed members',
                'genres': 'genre style music type sound',
                'spotify': 'spotify artist profile streaming',
                'social': 'instagram twitter facebook social media',
                'discography': 'albums songs discography releases',
                'popularity': 'popular famous well-known recognition',
                'location': 'from origin hometown based location'
            },
            default_goals=['biography', 'genres', 'spotify', 'popularity']
        )
    
    @staticmethod
    def get_sports_strategies() -> Dict[str, EntityStrategy]:
        """Get query strategies for sports entities."""
        athlete_strategy = EntityStrategy(
            entity_type='athlete',
            enrichment_goals={
                'biography': 'biography career achievements statistics',
                'sport': 'sport discipline event competition',
                'records': 'records achievements titles wins championships',
                'team': 'team club organization affiliation',
                'social': 'instagram twitter official social media',
                'popularity': 'ranking famous well-known recognition',
                'nationality': 'country nationality origin born'
            },
            default_goals=['biography', 'sport', 'records', 'team']
        )
        
        team_strategy = EntityStrategy(
            entity_type='sports_team',
            enrichment_goals={
                'roster': 'roster players squad team members',
                'history': 'history founded established achievements',
                'league': 'league division competition championship',
                'statistics': 'statistics performance wins losses record',
                'home_venue': 'home stadium venue ground arena',
                'social': 'official website social media accounts'
            },
            default_goals=['roster', 'history', 'league', 'statistics']
        )
        
        return {
            'athlete': athlete_strategy,
            'sports_team': team_strategy
        }
    
    @staticmethod
    def get_conference_strategies() -> Dict[str, EntityStrategy]:
        """Get query strategies for conference/academic entities."""
        speaker_strategy = EntityStrategy(
            entity_type='speaker',
            enrichment_goals={
                'biography': 'biography credentials background education',
                'expertise': 'expertise specialization field research',
                'publications': 'books publications papers research articles',
                'talks': 'talks presentations conferences keynotes',
                'social': 'linkedin twitter professional social media',
                'affiliation': 'university company organization institution',
                'awards': 'awards recognition achievements honors'
            },
            default_goals=['biography', 'expertise', 'talks', 'affiliation']
        )
        
        author_strategy = EntityStrategy(
            entity_type='author',
            enrichment_goals={
                'biography': 'biography author writer background',
                'books': 'books published works bibliography',
                'genre': 'genre writing style fiction non-fiction',
                'awards': 'awards literary prizes recognition',
                'social': 'official website social media goodreads',
                'publisher': 'publisher publishing house imprint'
            },
            default_goals=['biography', 'books', 'genre', 'awards']
        )
        
        return {
            'speaker': speaker_strategy,
            'author': author_strategy
        }
    
    @staticmethod
    def get_venue_strategies() -> Dict[str, EntityStrategy]:
        """Get query strategies for venue entities."""
        venue_strategy = EntityStrategy(
            entity_type='venue',
            enrichment_goals={
                'location': 'address location map coordinates',
                'capacity': 'capacity size seats maximum people',
                'type': 'venue type club hall theater arena',
                'contact': 'website phone contact booking',
                'amenities': 'facilities amenities services features'
            },
            default_goals=['location', 'capacity', 'type']
        )
        
        sports_venue_strategy = EntityStrategy(
            entity_type='sports_venue',
            enrichment_goals={
                'location': 'address location stadium arena ground',
                'capacity': 'capacity seating attendance maximum',
                'sports': 'sports played hosted events competitions',
                'facilities': 'facilities amenities parking concessions',
                'history': 'history built opened renovated famous events'
            },
            default_goals=['location', 'capacity', 'sports', 'facilities']
        )
        
        conference_venue_strategy = EntityStrategy(
            entity_type='conference_venue',
            enrichment_goals={
                'location': 'address location conference center',
                'capacity': 'capacity rooms meeting spaces attendees',
                'facilities': 'facilities AV equipment catering wifi',
                'type': 'conference center hotel convention center',
                'services': 'services catering technical support'
            },
            default_goals=['location', 'capacity', 'facilities', 'services']
        )
        
        return {
            'venue': venue_strategy,
            'sports_venue': sports_venue_strategy,
            'conference_venue': conference_venue_strategy
        }
    
    @staticmethod
    def get_event_strategies() -> Dict[str, EntityStrategy]:
        """Get query strategies for event entities."""
        music_event_strategy = EntityStrategy(
            entity_type='music_event',
            enrichment_goals={
                'lineup': 'lineup artists performers musicians',
                'genre': 'genre music style festival concert',
                'tickets': 'tickets price cost booking purchase',
                'schedule': 'time schedule doors show start',
                'venue_info': 'venue location capacity amenities'
            },
            default_goals=['lineup', 'genre', 'tickets', 'schedule']
        )
        
        sports_event_strategy = EntityStrategy(
            entity_type='sports_event',
            enrichment_goals={
                'participants': 'teams players athletes participants',
                'sport': 'sport game match competition tournament',
                'schedule': 'schedule game time kickoff start',
                'tickets': 'tickets price seating booking purchase',
                'broadcasting': 'TV broadcast streaming coverage'
            },
            default_goals=['participants', 'sport', 'schedule', 'tickets']
        )
        
        conference_strategy = EntityStrategy(
            entity_type='conference',
            enrichment_goals={
                'speakers': 'speakers keynotes presenters lineup',
                'topics': 'topics agenda program sessions workshops',
                'schedule': 'schedule program timetable sessions',
                'registration': 'registration tickets cost attendance',
                'sponsors': 'sponsors partners exhibitors'
            },
            default_goals=['speakers', 'topics', 'schedule', 'registration']
        )
        
        workshop_strategy = EntityStrategy(
            entity_type='workshop',
            enrichment_goals={
                'instructor': 'instructor teacher facilitator leader',
                'topics': 'topics curriculum learning objectives',
                'requirements': 'requirements prerequisites materials',
                'schedule': 'schedule duration sessions timing',
                'registration': 'registration cost booking enrollment'
            },
            default_goals=['instructor', 'topics', 'schedule', 'registration']
        )
        
        exhibition_strategy = EntityStrategy(
            entity_type='exhibition',
            enrichment_goals={
                'artists': 'artists exhibitors creators featured',
                'theme': 'theme concept exhibition focus',
                'artworks': 'artworks pieces installations displays',
                'schedule': 'schedule opening hours duration',
                'gallery_info': 'gallery museum venue location'
            },
            default_goals=['artists', 'theme', 'schedule', 'gallery_info']
        )
        
        food_event_strategy = EntityStrategy(
            entity_type='food_event',
            enrichment_goals={
                'vendors': 'vendors restaurants food trucks chefs',
                'cuisine': 'cuisine food type culinary style',
                'schedule': 'schedule hours timing duration',
                'location': 'location venue market festival grounds',
                'activities': 'activities entertainment live music'
            },
            default_goals=['vendors', 'cuisine', 'schedule', 'location']
        )
        
        return {
            'music_event': music_event_strategy,
            'sports_event': sports_event_strategy,
            'conference': conference_strategy,
            'workshop': workshop_strategy,
            'exhibition': exhibition_strategy,
            'food_event': food_event_strategy
        }
    
    @classmethod
    def get_all_strategies(cls) -> Dict[str, EntityStrategy]:
        """Get all entity strategies in a single dictionary."""
        strategies = {}
        
        # Add music strategies
        music_strategy = cls.get_music_strategies()
        strategies[music_strategy.entity_type] = music_strategy
        
        # Add sports strategies
        strategies.update(cls.get_sports_strategies())
        
        # Add conference strategies
        strategies.update(cls.get_conference_strategies())
        
        # Add venue strategies
        strategies.update(cls.get_venue_strategies())
        
        # Add event strategies
        strategies.update(cls.get_event_strategies())
        
        return strategies
    
    @classmethod
    def get_default_goals(cls, entity_type: str) -> List[str]:
        """Get default enrichment goals for an entity type."""
        strategies = cls.get_all_strategies()
        strategy = strategies.get(entity_type)
        return strategy.default_goals if strategy else ['biography']
    
    @classmethod 
    def get_enrichment_goals(cls, entity_type: str) -> Dict[str, str]:
        """Get enrichment goals for an entity type."""
        strategies = cls.get_all_strategies()
        strategy = strategies.get(entity_type)
        return strategy.enrichment_goals if strategy else {}


class SourceStrategies:
    """Source-specific query strategies for different platforms."""
    
    @staticmethod
    def get_music_sources() -> Dict[str, str]:
        """Get query templates for music-specific sources."""
        return {
            'spotify': '{entity_name} spotify artist profile',
            'bandcamp': '{entity_name} bandcamp music',
            'soundcloud': '{entity_name} soundcloud',
            'musicbrainz': '{entity_name} musicbrainz database',
            'last.fm': '{entity_name} last.fm',
            'allmusic': '{entity_name} allmusic biography'
        }
    
    @staticmethod
    def get_sports_sources() -> Dict[str, str]:
        """Get query templates for sports-specific sources."""
        return {
            'espn': '{entity_name} ESPN sports profile',
            'sports_reference': '{entity_name} sports-reference statistics',
            'official_league': '{entity_name} official league website',
            'team_website': '{entity_name} official team website',
            'athlete_bio': '{entity_name} athlete biography profile'
        }
    
    @staticmethod
    def get_academic_sources() -> Dict[str, str]:
        """Get query templates for academic/professional sources."""
        return {
            'linkedin': '{entity_name} linkedin professional profile',
            'academia': '{entity_name} academia.edu research',
            'google_scholar': '{entity_name} google scholar publications',
            'researchgate': '{entity_name} researchgate profile',
            'university': '{entity_name} university faculty profile',
            'goodreads': '{entity_name} goodreads author'
        }
    
    @staticmethod
    def get_art_sources() -> Dict[str, str]:
        """Get query templates for art/exhibition sources."""
        return {
            'artnet': '{entity_name} artnet artist profile',
            'museum': '{entity_name} museum exhibition',
            'gallery': '{entity_name} art gallery',
            'artist_website': '{entity_name} artist official website'
        }
    
    @staticmethod
    def get_common_sources() -> Dict[str, str]:
        """Get query templates for common sources across all entity types."""
        return {
            'instagram': '{entity_name} instagram official',
            'wikipedia': '{entity_name} wikipedia',
            'youtube': '{entity_name} youtube channel',
            'facebook': '{entity_name} facebook page',
            'twitter': '{entity_name} twitter',
            'official_website': '{entity_name} official website'
        }
    
    @classmethod
    def get_sources_for_entity_type(cls, entity_type: str) -> Dict[str, str]:
        """Get appropriate sources for an entity type."""
        sources = cls.get_common_sources().copy()
        
        if entity_type in ['artist', 'music_event']:
            sources.update(cls.get_music_sources())
        elif entity_type in ['athlete', 'sports_team', 'sports_event']:
            sources.update(cls.get_sports_sources())
        elif entity_type in ['speaker', 'author', 'conference', 'workshop']:
            sources.update(cls.get_academic_sources())
        elif entity_type in ['exhibition', 'gallery_event']:
            sources.update(cls.get_art_sources())
        
        return sources