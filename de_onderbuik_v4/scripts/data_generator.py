"""
Data Generator - Realistic Test Data Creation

Purpose:
    Generates realistic test data for all ChromaDB collections
    with proper relationships and temporal distribution.

Critical Components:
    - EventGenerator: Creates diverse events
    - UserGenerator: Creates user profiles
    - ConversationGenerator: Creates chat histories
    - DataRelationships: Links entities properly

Navigation Guide:
    1. Event generation (lines 50-150)
    2. User generation (lines 151-220)
    3. Conversation generation (lines 221-300)
    4. Relationship linking (lines 301-350)

Design Decisions:
    - Realistic temporal distribution
    - Dutch and English content mix
    - Price/category diversity
    - Trade-off: Realism vs generation speed

Dependencies:
    - Used by: Population script
    - Depends on: Core models
    - External: Faker for random data

Example Usage:
    generator = DataGenerator()
    events = generator.generate_events(count=100)
    users = generator.generate_users(count=20)
    conversations = generator.generate_conversations(users, events)

Performance Notes:
    - Event generation: ~10ms per event
    - User generation: ~5ms per user
    - Conversation generation: ~20ms per conversation
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from decimal import Decimal
import random
import json
import sys
import os

# Add parent directory to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from core.models.event_model import EventModel, EventStatus, EventCategory, PriceType
from core.models.user_model import UserModel, UserPreferences
from core.models.organizer_model import OrganizerModel

# Try importing Faker, fallback if not available
try:
    from faker import Faker
    fake = Faker(['en_US', 'nl_NL', 'de_DE', 'it_IT', 'es_ES', 'fr_FR', 'zh_CN', 'ru_RU'])
except ImportError:
    # Simple fallback if Faker not available
    class FakeFallback:
        def name(self): return random.choice(["Jan de Vries", "Emma van der Berg", "Pieter Jansen"])
        def email(self): return f"user{random.randint(1,1000)}@example.com"
        def company(self): return random.choice(["Jazz Club Amsterdam", "Art Gallery Central", "Theater Group"])
        def company_email(self): return f"contact@{random.choice(['jazzclub', 'artgallery', 'theater'])}.nl"
        def text(self, max_nb_chars=500): return "Sample event description with details about the event."
        def catch_phrase(self): return random.choice(["Amazing Show", "Unforgettable Experience", "Must See"])
    fake = FakeFallback()

# ============================================================================
# EVENT DATA
# ============================================================================

AMSTERDAM_VENUES = [
    {"name": "Paradiso", "address": "Weteringschans 6", "capacity": 1500, "rating": 4.6},
    {"name": "Melkweg", "address": "Lijnbaansgracht 234A", "capacity": 1000, "rating": 4.5},
    {"name": "AFAS Live", "address": "ArenA Boulevard 590", "capacity": 6000, "rating": 4.4},
    {"name": "Concertgebouw", "address": "Concertgebouwplein 10", "capacity": 2000, "rating": 4.8},
    {"name": "Bitterzoet", "address": "Spuistraat 2", "capacity": 300, "rating": 4.3},
    {"name": "Café Alto", "address": "Korte Leidsedwarsstraat 115", "capacity": 80, "rating": 4.7},
    {"name": "Sugar Factory", "address": "Lijnbaansgracht 238", "capacity": 250, "rating": 4.2},
    {"name": "Tolhuistuin", "address": "IJpromenade 2", "capacity": 700, "rating": 4.4},
    {"name": "De Nieuwe Anita", "address": "Frederik Hendrikstraat 111", "capacity": 100, "rating": 4.5},
    {"name": "OCCII", "address": "Amstelveenseweg 134", "capacity": 200, "rating": 4.3},
]

EVENT_TITLES = {
    EventCategory.MUSIC: {
        "en": ["{entity} Live at {venue}", "{genre} Night: {entity}", "{entity} - {tour} Tour", "An Evening with {entity}"],
        "nl": ["{entity} Live in {venue}", "{genre} Avond: {entity}", "{entity} - {tour} Tournee", "Een Avond met {entity}"],
        "de": ["{entity} Live im {venue}", "{genre} Nacht: {entity}", "{entity} - {tour} Tour", "Ein Abend mit {entity}"],
        "it": ["{entity} Live al {venue}", "Notte {genre}: {entity}", "{entity} - Tour {tour}", "Una Serata con {entity}"],
        "es": ["{entity} en Vivo en {venue}", "Noche de {genre}: {entity}", "{entity} - Gira {tour}", "Una Noche con {entity}"],
        "fr": ["{entity} en Concert au {venue}", "Soirée {genre}: {entity}", "{entity} - Tournée {tour}", "Une Soirée avec {entity}"],
        "zh": ["{entity}现场演出在{venue}", "{genre}之夜：{entity}", "{entity} - {tour}巡演", "与{entity}共度夜晚"],
        "ru": ["{entity} Живой концерт в {venue}", "{genre} Вечер: {entity}", "{entity} - {tour} Тур", "Вечер с {entity}"]
    },
    EventCategory.ARTS: {
        "en": ["{entity} - New Exhibition", "Contemporary {medium} Showcase", "{theme} - Group Exhibition"],
        "nl": ["{entity} - Nieuwe Tentoonstelling", "Hedendaagse {medium} Showcase", "{theme} - Groepstentoonstelling"],
        "de": ["{entity} - Neue Ausstellung", "Zeitgenössische {medium} Ausstellung", "{theme} - Gruppenausstellung"],
        "it": ["{entity} - Nuova Mostra", "Vetrina {medium} Contemporanea", "{theme} - Mostra Collettiva"],
        "es": ["{entity} - Nueva Exposición", "Muestra {medium} Contemporánea", "{theme} - Exposición Colectiva"],
        "fr": ["{entity} - Nouvelle Exposition", "Vitrine {medium} Contemporaine", "{theme} - Exposition Collective"],
        "zh": ["{entity} - 新展览", "当代{medium}展示", "{theme} - 群展"],
        "ru": ["{entity} - Новая Выставка", "Современная {medium} Витрина", "{theme} - Групповая Выставка"]
    },
    EventCategory.THEATER: {
        "en": ["{title} - A {genre} Play", "{company} presents: {title}", "Musical: {title}"],
        "nl": ["{title} - Een {genre} Toneelstuk", "{company} presenteert: {title}", "Musical: {title}"],
        "de": ["{title} - Ein {genre} Theaterstück", "{company} präsentiert: {title}", "Musical: {title}"],
        "it": ["{title} - Una Commedia {genre}", "{company} presenta: {title}", "Musical: {title}"],
        "es": ["{title} - Una Obra {genre}", "{company} presenta: {title}", "Musical: {title}"],
        "fr": ["{title} - Une Pièce {genre}", "{company} présente: {title}", "Comédie Musicale: {title}"],
        "zh": ["{title} - {genre}剧", "{company}呈现：{title}", "音乐剧：{title}"],
        "ru": ["{title} - {genre} Пьеса", "{company} представляет: {title}", "Мюзикл: {title}"]
    },
    EventCategory.FOOD: {
        "en": ["{cuisine} Tasting Menu", "Wine & Dine: {region} Special", "{chef}'s Table Experience"],
        "nl": ["{cuisine} Proeverij Menu", "Wijn & Dineren: {region} Speciaal", "{chef}'s Tafel Ervaring"],
        "de": ["{cuisine} Degustationsmenü", "Wein & Speisen: {region} Spezial", "{chef}'s Tisch Erlebnis"],
        "it": ["Menu Degustazione {cuisine}", "Vino e Cena: Speciale {region}", "Esperienza Tavolo dello Chef {chef}"],
        "es": ["Menú de Degustación {cuisine}", "Vino y Cena: Especial {region}", "Experiencia Mesa del Chef {chef}"],
        "fr": ["Menu Dégustation {cuisine}", "Vin et Dîner: Spécial {region}", "Expérience Table du Chef {chef}"],
        "zh": ["{cuisine}品尝菜单", "酒食搭配：{region}特色", "{chef}主厨餐桌体验"],
        "ru": ["Дегустационное Меню {cuisine}", "Вино и Ужин: {region} Специальное", "Опыт Стола Шефа {chef}"]
    }
}

ARTISTS = [
    # English
    "The Amsterdam Jazz Quartet", "Electronic Dreams", "Midnight Express", "Urban Poets",
    # Dutch
    "Nina van der Berg", "DJ Dutchie", "The Canal Collective", "Sophie de Wit", "The Vondelpark Sessions", "Lisa & The Waves", "The Dutch Masters",
    # German
    "Die Berliner Musikanten", "Klaus & Das Orchestra", "Elektronische Träume", "Der Nachtexpress",
    # Italian
    "Marco's Ensemble", "La Bella Musica", "I Cantanti di Roma", "Notte Italiana",
    # Spanish
    "Los Artistas Unidos", "Flamenco Fusion", "Barcelona Beat", "Noche Española",
    # French
    "Les Musiciens de Paris", "Café Concert", "La Nuit Française", "Ensemble Moderne",
    # Chinese
    "北京爵士乐团", "上海电子音乐", "中国古典乐团", "现代音乐组合",
    # Russian
    "Московский Джаз", "Электронная Музыка", "Русский Оркестр", "Современные Ритмы"
]

# ============================================================================
# DATA GENERATOR
# ============================================================================

class DataGenerator:
    """
    Generates realistic test data for all collections.

    Creates interconnected data with proper relationships
    and realistic distributions for comprehensive testing.
    """

    def __init__(self, seed: Optional[int] = None):
        """
        Initialize generator with optional seed.

        @param seed: Random seed for reproducibility
        """
        if seed:
            random.seed(seed)
            if hasattr(fake, 'seed'):
                fake.seed(seed)

        self.fake = fake

    def generate_events(self,
                       count: int = 100,
                       days_ahead: int = 60) -> List[EventModel]:
        """
        Generate diverse events over time period.

        @param count: Number of events to generate
        @param days_ahead: Days into future to distribute events
        @return: List of event models
        """
        events = []
        start_date = datetime.now()

        for i in range(count):
            # Random date distribution (more events on weekends)
            days_offset = random.randint(0, days_ahead)
            event_date = start_date + timedelta(days=days_offset)

            # Bias towards Friday/Saturday
            if event_date.weekday() < 4:  # Mon-Thu
                if random.random() > 0.7:  # 30% chance to keep
                    days_offset += (5 - event_date.weekday())
                    event_date = start_date + timedelta(days=days_offset)

            # Random time (more events in evening)
            hour = random.choices(
                [14, 15, 16, 17, 18, 19, 20, 21, 22, 23],
                weights=[1, 1, 2, 2, 3, 5, 8, 10, 6, 2]
            )[0]
            event_date = event_date.replace(hour=hour, minute=random.choice([0, 30]))

            # Random venue
            venue_info = random.choice(AMSTERDAM_VENUES)

            # Random category with realistic distribution
            category = random.choices(
                list(EventCategory),
                weights=[40, 20, 15, 10, 5, 5, 2, 2, 1]  # Music most common
            )[0]

            # Random language for this event
            event_language = random.choice(["en", "nl", "de", "it", "es", "fr", "zh", "ru"])
            
            # Generate title based on category and language
            if category in EVENT_TITLES and event_language in EVENT_TITLES[category]:
                title_template = random.choice(EVENT_TITLES[category][event_language])
                
                # Language-specific content
                genres = {
                    "en": ["Jazz", "Rock", "Electronic", "Classical"],
                    "nl": ["Jazz", "Rock", "Elektronisch", "Klassiek"],
                    "de": ["Jazz", "Rock", "Elektronisch", "Klassisch"],
                    "it": ["Jazz", "Rock", "Elettronica", "Classica"],
                    "es": ["Jazz", "Rock", "Electrónica", "Clásica"],
                    "fr": ["Jazz", "Rock", "Électronique", "Classique"],
                    "zh": ["爵士", "摇滚", "电子", "古典"],
                    "ru": ["Джаз", "Рок", "Электронная", "Классическая"]
                }
                
                tours = {
                    "en": ["European", "World", "Farewell", "Reunion"],
                    "nl": ["Europese", "Wereld", "Afscheids", "Reünie"],
                    "de": ["Europäische", "Welt", "Abschied", "Wiedersehen"],
                    "it": ["Europea", "Mondiale", "Addio", "Reunion"],
                    "es": ["Europea", "Mundial", "Despedida", "Reunión"],
                    "fr": ["Européenne", "Mondiale", "Adieu", "Réunion"],
                    "zh": ["欧洲", "世界", "告别", "重聚"],
                    "ru": ["Европейский", "Мировой", "Прощальный", "Воссоединение"]
                }
                
                title = title_template.format(
                    entity=random.choice(ARTISTS),
                    venue=venue_info["name"],
                    genre=random.choice(genres.get(event_language, genres["en"])),
                    tour=random.choice(tours.get(event_language, tours["en"])),
                    medium=random.choice(["Photography", "Paintings", "Sculpture"]),
                    theme=random.choice(["Urban Life", "Nature", "Abstract", "Portrait"]),
                    title=self.fake.catch_phrase(),
                    company=self.fake.company(),
                    group=self.fake.company(),
                    cuisine=random.choice(["Italian", "Asian", "French", "Dutch"]),
                    region=random.choice(["Tuscany", "Bordeaux", "Rioja", "Rhine"]),
                    chef=self.fake.name(),
                )
            else:
                title = f"{random.choice(ARTISTS)} at {venue_info['name']}"

            # Random price (free events, normal distribution around €25)
            if random.random() < 0.1:  # 10% free events
                price = 0.0
                price_type = PriceType.FREE
            else:
                price = max(5, random.gauss(25, 15))  # Mean €25, std €15
                price = round(price, 2)
                price_type = PriceType.FIXED

            # Create event
            event = EventModel(
                id=f"evt_{i+1:03d}",
                title=title,
                date=event_date,
                venue=venue_info["name"],
                venue_address=venue_info["address"],
                city="Amsterdam",
                latitude=52.3676 + random.uniform(-0.05, 0.05),
                longitude=4.9041 + random.uniform(-0.05, 0.05),
                category=category,
                price=price,
                price_type=price_type,
                capacity=venue_info["capacity"],
                tickets_available=random.randint(0, venue_info["capacity"]),
                status=EventStatus.PUBLISHED,
                venue_rating=venue_info["rating"],
                description=self.fake.text(max_nb_chars=500),
                tags=self._generate_tags(category, price),
                organizer_id=f"org_{random.randint(1, 10)}"
            )

            # Add artists for music events
            if category == EventCategory.MUSIC:
                event.artists = [random.choice(ARTISTS)]
                event.artist_popularity = random.randint(20, 90)

            events.append(event)

        return events

    def generate_users(self, count: int = 20) -> List[UserModel]:
        """
        Generate diverse user profiles.

        @param count: Number of users to generate
        @return: List of user models
        """
        users = []

        for i in range(count):
            # Random preferences with all 8 languages
            preferences = UserPreferences(
                language=random.choice(["en", "nl", "de", "it", "es", "fr", "zh", "ru"]),
                city=random.choice(["Amsterdam", "Rotterdam", "Utrecht", None]),
                max_distance_km=random.choice([5, 10, 20, 50]),
                categories=random.sample(
                    ["music", "arts", "theater", "food", "sports"],
                    k=random.randint(1, 3)
                ),
                price_range_min=0,
                price_range_max=random.choice([20, 30, 50, 100, 200]),
                notification_enabled=random.choice([True, False])
            )

            user = UserModel(
                id=f"usr_{i+1}",
                email=self.fake.email() if random.random() > 0.3 else None,
                display_name=self.fake.name(),
                preferences=preferences,
                created_at=datetime.now() - timedelta(days=random.randint(0, 365))
            )

            # Add some search history
            user.search_history = [
                self._generate_search_query()
                for _ in range(random.randint(0, 10))
            ]

            users.append(user)

        return users

    def generate_organizers(self, count: int = 10) -> List[OrganizerModel]:
        """
        Generate event organizers.

        @param count: Number of organizers
        @return: List of organizer models
        """
        organizers = []

        for i in range(count):
            organizer = OrganizerModel(
                id=f"org_{i+1}",
                name=self.fake.company(),
                email=self.fake.company_email(),
                organization=self.fake.company() if random.random() > 0.3 else None,
                monthly_budget=Decimal(random.choice(["10.00", "25.00", "50.00", "100.00"])),
                verified=random.random() > 0.5
            )

            organizers.append(organizer)

        return organizers

    def generate_conversations(self,
                             users: List[UserModel],
                             events: List[EventModel],
                             count: int = 30) -> List[Dict[str, Any]]:
        """
        Generate sample conversations.

        @param users: Available users
        @param events: Available events
        @param count: Number of conversations
        @return: List of conversation data
        """
        conversations = []

        conversation_templates = [
            # Simple search
            [
                ("user", "Looking for jazz concerts this weekend"),
                ("assistant", "I found 3 jazz concerts this weekend in Amsterdam..."),
                ("user", "What about the one at Café Alto?"),
                ("assistant", "The jazz session at Café Alto is on Saturday at 21:00...")
            ],
            # Price-conscious search
            [
                ("user", "Any free events tonight?"),
                ("assistant", "There are 2 free events tonight..."),
                ("user", "Tell me more about the art gallery opening"),
                ("assistant", "The gallery opening at Foam starts at 19:00...")
            ],
            # Specific request
            [
                ("user", "I want to see {entity} perform"),
                ("assistant", "Great choice! {entity} is performing at {venue}..."),
                ("user", "How much are tickets?"),
                ("assistant", "Tickets are €{price}, with {tickets} still available...")
            ],
        ]

        for i in range(count):
            user = random.choice(users)
            template = random.choice(conversation_templates)
            event = random.choice(events)

            # Build conversation with actual data
            messages = []
            for role, content in template:
                # Substitute placeholders
                content = content.format(
                    entity=event.artists[0] if event.artists else "the entity",
                    venue=event.venue,
                    price=event.price,
                    tickets=event.tickets_available
                )

                messages.append({
                    "timestamp": datetime.now() - timedelta(minutes=len(messages)*2),
                    "role": role,
                    "content": content,
                    "metadata": {}
                })

            conversation = {
                "id": f"conv_{i+1}",
                "session_id": f"sess_{i+1}",
                "user_id": user.id,
                "messages": messages,
                "summary": f"User searched for events, discussed {event.category.value} events",
                "intent": "search",
                "outcome": "completed",
                "entities": {
                    "events": [event.id],
                    "venues": [event.venue]
                }
            }

            conversations.append(conversation)

        return conversations

    def _generate_tags(self, category: EventCategory, price: float) -> List[str]:
        """Generate relevant tags for event."""
        tags = [category.value]

        if price == 0:
            tags.append("free")
        elif price < 20:
            tags.extend(["cheap", "budget", "affordable"])
        elif price > 50:
            tags.append("premium")

        # Add time tags
        tags.extend(random.sample(
            ["evening", "night", "weekend", "late-night", "afternoon"],
            k=random.randint(1, 2)
        ))

        return tags

    def _generate_search_query(self) -> str:
        """Generate realistic search query in multiple languages."""
        queries = {
            "en": [
                "jazz tonight", "free events this weekend", "concerts under 30 euros",
                "what's on tonight", "theater shows amsterdam", "food festivals",
                "art exhibitions opening", "live music bars", "comedy shows this week"
            ],
            "nl": [
                "jazz vanavond", "gratis evenementen dit weekend", "concerten onder 30 euro",
                "wat is er vanavond", "theatervoorstellingen amsterdam", "food festivals",
                "kunsttentoonstellingen opening", "live muziek bars", "comedy shows deze week"
            ],
            "de": [
                "jazz heute abend", "kostenlose veranstaltungen dieses wochenende", "konzerte unter 30 euro",
                "was ist heute abend los", "theatershows amsterdam", "food festivals",
                "kunstausstellungen eröffnung", "live musik bars", "comedy shows diese woche"
            ],
            "it": [
                "jazz stasera", "eventi gratuiti questo weekend", "concerti sotto 30 euro",
                "cosa c'è stasera", "spettacoli teatrali amsterdam", "festival del cibo",
                "mostre d'arte apertura", "bar con musica dal vivo", "spettacoli comici questa settimana"
            ],
            "es": [
                "jazz esta noche", "eventos gratuitos este fin de semana", "conciertos bajo 30 euros",
                "qué hay esta noche", "espectáculos teatrales amsterdam", "festivales de comida",
                "exposiciones de arte apertura", "bares de música en vivo", "espectáculos de comedia esta semana"
            ],
            "fr": [
                "jazz ce soir", "événements gratuits ce weekend", "concerts sous 30 euros",
                "qu'est-ce qui se passe ce soir", "spectacles de théâtre amsterdam", "festivals de nourriture",
                "expositions d'art ouverture", "bars de musique live", "spectacles de comédie cette semaine"
            ],
            "zh": [
                "今晚爵士乐", "这个周末的免费活动", "30欧元以下的音乐会",
                "今晚有什么", "阿姆斯特丹戏剧表演", "美食节",
                "艺术展览开幕", "现场音乐酒吧", "本周喜剧表演"
            ],
            "ru": [
                "джаз сегодня вечером", "бесплатные мероприятия на выходных", "концерты до 30 евро",
                "что сегодня вечером", "театральные шоу амстердам", "фестивали еды",
                "открытие художественных выставок", "бары с живой музыкой", "комедийные шоу на этой неделе"
            ]
        }
        
        # Choose random language and query
        language = random.choice(list(queries.keys()))
        return random.choice(queries[language])
