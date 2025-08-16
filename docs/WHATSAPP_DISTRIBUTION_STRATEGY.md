# WhatsApp Distribution Strategy - Local Pulse Event Discovery

## 🎯 Overview

This document outlines a comprehensive technical strategy for implementing WhatsApp as a primary distribution channel for the Local Pulse event discovery application. The goal is to create a conversational chatbot that allows users to:

1. **Submit Photos**: Send pictures of event posters for processing
2. **Query Events**: Ask natural language questions about local events
3. **Get Recommendations**: Receive personalized event suggestions
4. **Calendar Integration**: Create calendar invites for events
5. **Filter & Search**: Find events by price, category, date, location

## 🏗️ Technical Architecture

### Current System Integration Points

**Existing Pipeline Capabilities:**
- **Dual AI Provider Architecture**: Hugging Face YOLO + Portkey LLM Gateway
- **Comprehensive Event Data Extraction**: 25+ fields including venue, date, price, contact info
- **Image Processing**: Multi-stage validation, perspective correction, OCR
- **Async Pipeline**: Non-blocking processing with batch support
- **API Endpoints**: FastAPI with structured responses

**Data Models Available:**
```python
EventData:
  - eventName, categories, artists
  - venue: VenueInfo (name, address)
  - date: DateInfo (iso_startDate, iso_endDate, recurrenceRule)
  - time: TimeInfo (rawText, iso_24h)
  - price: PriceInfo (amount, currency, isFree)
  - ticketing: TicketingInfo (platform, url)
  - contactInfo: ContactInfo (website, email, socialMedia)
  - extractionConfidence, detectedLanguage
```

### WhatsApp Integration Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────────┐
│   WhatsApp      │    │  WhatsApp        │    │  Local Pulse        │
│   User          │◄──►│  Chatbot         │◄──►│  Backend            │
│                 │    │  (Webhook)       │    │                     │
└─────────────────┘    └──────────────────┘    └─────────────────────┘
                                │                        │
                                │                        │
                                ▼                        ▼
                       ┌──────────────────┐    ┌─────────────────────┐
                       │  NLP & Intent    │    │  Event Pipeline     │
                       │  Recognition     │    │  (Existing)         │
                       │                  │    │                     │
                       └──────────────────┘    └─────────────────────┘
                                │                        │
                                │                        │
                                ▼                        ▼
                       ┌──────────────────┐    ┌─────────────────────┐
                       │  Event Database  │    │  Calendar           │
                       │  & City Index    │◄──►│  Integration        │
                       │                  │    │  (ICS/Google)       │
                       └──────────────────┘    └─────────────────────┘
```

## 📊 WhatsApp Business API Research

### 1. API Access & Requirements

**WhatsApp Business API Prerequisites:**
- **Meta Business Account**: Verified business account with legal documentation
- **Dedicated Phone Number**: Fresh business number (not previously used)
- **Business Website**: Functional website with business information
- **Business Email**: Dedicated business email address
- **API Application**: Formal application through Meta Business Platform

**Technical Requirements:**
- **Webhook Endpoint**: HTTPS server to receive messages
- **Authentication**: Access tokens and webhook verification
- **Message Templates**: Pre-approved templates for notifications
- **Compliance**: GDPR/CCPA compliance for data handling

### 2. Pricing Structure (2024)

**Message-Based Pricing:**
- **Conversation Window**: 24-hour conversation session
- **User-Initiated**: FREE when user sends first message
- **Business-Initiated**: Requires pre-approved templates
- **Pricing Tiers** (approximate per conversation):
  - Tier 1 (US, Western Europe): $0.005 - $0.009
  - Tier 2 (Other countries): $0.003 - $0.005
  - Template messages: Additional $0.004 - $0.006

**Cost Optimization Strategies:**
- Keep conversations within 24-hour windows
- Use user-initiated flows primarily
- Batch notifications using templates
- Implement conversation state management

### 3. Development Approaches

**Option A: Custom Development**
```python
# Webhook handler architecture
@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: WhatsAppWebhook):
    # Message processing
    # Intent recognition
    # Pipeline integration
    # Response generation
```

**Option B: No-Code Platforms**
- **Tidio**: Drag-and-drop builder, $39-59/month
- **SendPulse**: Visual flow builder, $36-48/month
- **Twilio Studio**: Enterprise-grade, usage-based pricing

**Recommendation**: Custom development for maximum integration with existing pipeline

## 🧠 Conversational AI Design

### 1. Intent Classification System

**Core Intents:**
```python
class UserIntent(Enum):
    SUBMIT_PHOTO = "submit_photo"
    QUERY_TONIGHT = "query_tonight"
    QUERY_PAST_EVENTS = "query_past"
    QUERY_UPCOMING = "query_upcoming"
    FILTER_BY_PRICE = "filter_price"
    FILTER_BY_CATEGORY = "filter_category"
    CREATE_CALENDAR = "create_calendar"
    CHANGE_LOCATION = "change_location"
    GET_RECOMMENDATIONS = "get_recommendations"
```

**NLP Processing Pipeline:**
1. **Message Classification**: Determine user intent
2. **Entity Extraction**: Extract dates, prices, locations, categories
3. **Context Maintenance**: Track conversation state
4. **Response Generation**: Create appropriate responses

### 2. Conversation Flows

**Photo Submission Flow:**
```
User: [sends photo]
Bot: "📸 Processing your event poster... Found 2 events! Would you like me to add them to our event database for your city?"
User: "Yes"
Bot: "✅ Added! The events are now live in the feed. You can search for them anytime!"
```

**Event Query Flow:**
```
User: "What's happening tonight in Berlin?"
Bot: "🌃 Tonight in Berlin (Dec 28):
• Electronic Music Night @ Berghain (€15)
• Comedy Show @ SO36 (€8)
• Art Gallery Opening @ KW Institute (Free)
Would you like details on any of these?"
```

**Calendar Integration Flow:**
```
User: "Create calendar invite for the comedy show"
Bot: "📅 Here's your calendar invite: [calendar_file.ics]
I can also add it directly to Google Calendar if you authorize me!"
```

### 3. Natural Language Processing

**Libraries & Framework Options:**
- **spaCy**: Entity extraction, language detection
- **Transformers**: Intent classification with BERT/RoBERTa
- **Conversation Context Options**: 
  - Custom state management with Redis/database
  - LangChain (if conversation chains are needed)
  - Simple in-memory context tracking
- **Complex Query Handling**: Portkey gateway (leveraging your existing setup)

**Context Management:**
```python
class ConversationContext:
    user_location: str
    preferences: List[str]
    last_query: Dict[str, Any]
    session_events: List[EventData]
    conversation_history: List[Message]
```

## 🗄️ Database Design

### 1. Event Storage Schema

**Extended Event Table:**
```sql
CREATE TABLE events (
    id UUID PRIMARY KEY,
    event_name VARCHAR(255),
    categories TEXT[],
    artists TEXT[],
    venue_name VARCHAR(255),
    venue_address TEXT,
    city VARCHAR(100),
    country VARCHAR(100),
    lat DECIMAL(10, 8),
    lng DECIMAL(11, 8),
    start_date DATE,
    end_date DATE,
    start_time TIME,
    price_amount DECIMAL(10, 2),
    currency VARCHAR(3),
    is_free BOOLEAN,
    detected_language VARCHAR(2),
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    source_image_hash VARCHAR(64)
);

CREATE INDEX idx_events_city_date ON events(city, start_date);
CREATE INDEX idx_events_price ON events(price_amount, is_free);
CREATE INDEX idx_events_categories ON events USING GIN(categories);
```

**User Preferences Table:**
```sql
CREATE TABLE user_preferences (
    phone_number VARCHAR(20) PRIMARY KEY,
    default_city VARCHAR(100),
    preferred_categories TEXT[],
    price_range_max DECIMAL(10, 2),
    language_preference VARCHAR(2),
    timezone VARCHAR(50),
    created_at TIMESTAMP,
    last_active TIMESTAMP
);
```

### 2. City-Based Indexing

**Geospatial Queries:**
```python
# Find events within city boundaries
def get_events_by_city(city: str, date: Optional[str] = None):
    query = """
    SELECT * FROM events 
    WHERE city = %s 
    AND start_date >= CURRENT_DATE
    """
    if date:
        query += " AND start_date = %s"
        params = [city, date]
    else:
        params = [city]
    return execute_query(query, params)
```

**Smart City Detection:**
```python
def detect_user_city(address_or_venue: str) -> str:
    # Use geocoding API to extract city from venue addresses
    # Fallback to user's last known city
    pass
```

## 📅 Calendar Integration

### 1. ICS File Generation

**Event to ICS Conversion:**
```python
from icalendar import Calendar, Event
from datetime import datetime

def create_ics_file(event_data: EventData) -> bytes:
    cal = Calendar()
    cal.add('prodid', '-//Local Pulse//Event Discovery//EN')
    cal.add('version', '2.0')
    
    event = Event()
    event.add('summary', event_data.eventName)
    event.add('dtstart', datetime.fromisoformat(f"{event_data.date.iso_startDate} {event_data.time.iso_24h}"))
    event.add('dtend', datetime.fromisoformat(f"{event_data.date.iso_endDate or event_data.date.iso_startDate} {event_data.time.iso_24h}"))
    event.add('description', f"Artists: {', '.join(event_data.artists)}")
    event.add('location', f"{event_data.venue.name}, {event_data.venue.address}")
    
    if event_data.ticketing.url:
        event.add('url', event_data.ticketing.url)
        
    cal.add_component(event)
    return cal.to_ical()
```

### 2. Google Calendar Integration

**OAuth 2.0 Flow:**
```python
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

class GoogleCalendarIntegration:
    def __init__(self, credentials: Credentials):
        self.service = build('calendar', 'v3', credentials=credentials)
    
    def create_event(self, event_data: EventData) -> str:
        event = {
            'summary': event_data.eventName,
            'location': f"{event_data.venue.name}, {event_data.venue.address}",
            'description': f"Artists: {', '.join(event_data.artists)}",
            'start': {
                'dateTime': f"{event_data.date.iso_startDate}T{event_data.time.iso_24h}:00",
                'timeZone': 'Europe/Berlin',  # Dynamic based on location
            },
            'end': {
                'dateTime': f"{event_data.date.iso_endDate or event_data.date.iso_startDate}T{event_data.time.iso_24h}:00",
                'timeZone': 'Europe/Berlin',
            }
        }
        
        created_event = self.service.events().insert(calendarId='primary', body=event).execute()
        return created_event['htmlLink']
```

## 🛠️ Implementation Roadmap

### Phase 1: Foundation (2-3 weeks)

**Week 1:**
- [ ] Set up WhatsApp Business API access
- [ ] Create webhook endpoint infrastructure
- [ ] Implement basic message handling
- [ ] Design database schema extensions

**Week 2:**
- [ ] Build intent classification system
- [ ] Integrate with existing pipeline for photo processing
- [ ] Create event storage and retrieval system
- [ ] Implement basic conversation flows

**Week 3:**
- [ ] Add natural language query processing
- [ ] Build city-based event indexing
- [ ] Create user preference system
- [ ] Testing and debugging

### Phase 2: Advanced Features (3-4 weeks)

**Week 4-5:**
- [ ] Calendar integration (ICS + Google Calendar)
- [ ] Advanced filtering (price, category, date ranges)
- [ ] Recommendation engine
- [ ] Multi-language support

**Week 6-7:**
- [ ] Conversation state management
- [ ] Batch processing for multiple photos
- [ ] Event notifications system
- [ ] Performance optimization

### Phase 3: Production & Scaling (2 weeks)

**Week 8-9:**
- [ ] Production deployment
- [ ] Monitoring and analytics
- [ ] User onboarding flows
- [ ] Documentation and training

## 💰 Cost Analysis

### Development Costs

**Initial Development (9 weeks):**
- Developer time: $25,000 - $40,000
- Infrastructure setup: $2,000 - $5,000
- Third-party integrations: $1,000 - $3,000
- **Total**: $28,000 - $48,000

### Operational Costs (Monthly)

**WhatsApp API:**
- 10,000 conversations/month: $50 - $90
- Template messages: $40 - $60
- **Subtotal**: $90 - $150

**Infrastructure:**
- Server hosting: $100 - $300
- Database: $50 - $150
- Monitoring: $50 - $100
- **Subtotal**: $200 - $550

**Third-party Services:**
- Google Calendar API: Free (within limits)
- Geocoding API: $50 - $200
- NLP services: $100 - $300
- **Subtotal**: $150 - $500

**Total Monthly**: $440 - $1,200

### Revenue Projections

**Monetization Strategies:**
1. **Premium Features**: Advanced filtering, unlimited calendar integrations ($4.99/month)
2. **Event Promotion**: Sponsored event highlighting ($10-50 per event)
3. **Venue Partnerships**: Commission on ticket sales (2-5%)
4. **City Expansion**: Licensing to other cities ($500-2000/city)

**Break-even Analysis:**
- Monthly costs: $1,000
- Premium users needed: 200 users @ $4.99/month
- Or sponsored events: 20-100 events/month

## 🚀 Technical Implementation Details

### 1. Webhook Handler

```python
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
import hashlib
import hmac

app = FastAPI()

class WhatsAppWebhook(BaseModel):
    object: str
    entry: List[Dict[str, Any]]

@app.get("/webhook/whatsapp")
async def verify_webhook(request: Request):
    """WhatsApp webhook verification"""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    if mode == "subscribe" and token == VERIFY_TOKEN:
        return int(challenge)
    else:
        raise HTTPException(status_code=403, detail="Forbidden")

@app.post("/webhook/whatsapp")
async def handle_whatsapp_message(webhook_data: WhatsAppWebhook):
    """Handle incoming WhatsApp messages"""
    for entry in webhook_data.entry:
        for change in entry.get("changes", []):
            if change.get("field") == "messages":
                messages = change.get("value", {}).get("messages", [])
                for message in messages:
                    await process_whatsapp_message(message)
    
    return {"status": "success"}

async def process_whatsapp_message(message: Dict[str, Any]):
    """Process individual WhatsApp message"""
    phone_number = message["from"]
    message_type = message["type"]
    
    if message_type == "image":
        await handle_image_message(phone_number, message)
    elif message_type == "text":
        await handle_text_message(phone_number, message)
    elif message_type == "interactive":
        await handle_interactive_message(phone_number, message)
```

### 2. Intent Recognition System

```python
from transformers import pipeline
import spacy

class IntentClassifier:
    def __init__(self):
        self.classifier = pipeline("text-classification", 
                                 model="microsoft/DialoGPT-small")
        self.nlp = spacy.load("en_core_web_sm")
    
    def classify_intent(self, text: str) -> Dict[str, Any]:
        """Classify user intent and extract entities"""
        doc = self.nlp(text)
        
        # Extract entities
        entities = {
            "dates": [ent.text for ent in doc.ents if ent.label_ == "DATE"],
            "locations": [ent.text for ent in doc.ents if ent.label_ == "GPE"],
            "money": [ent.text for ent in doc.ents if ent.label_ == "MONEY"],
            "time": [ent.text for ent in doc.ents if ent.label_ == "TIME"]
        }
        
        # Intent classification patterns
        intent_patterns = {
            "query_tonight": ["tonight", "today", "this evening"],
            "query_weekend": ["weekend", "saturday", "sunday"],
            "query_upcoming": ["next week", "upcoming", "coming"],
            "filter_price": ["free", "cheap", "under", "below", "€", "$"],
            "create_calendar": ["calendar", "add to calendar", "remind me"]
        }
        
        # Simple pattern matching (enhance with ML model)
        text_lower = text.lower()
        for intent, patterns in intent_patterns.items():
            if any(pattern in text_lower for pattern in patterns):
                return {
                    "intent": intent,
                    "confidence": 0.8,
                    "entities": entities
                }
        
        return {
            "intent": "unknown",
            "confidence": 0.5,
            "entities": entities
        }
```

### 3. Event Query Engine

```python
from datetime import datetime, timedelta
from typing import Optional, List
import asyncpg

class EventQueryEngine:
    def __init__(self, db_connection: asyncpg.Connection):
        self.db = db_connection
    
    async def query_events(self, 
                         city: str,
                         date_filter: Optional[str] = None,
                         max_price: Optional[float] = None,
                         categories: Optional[List[str]] = None,
                         is_free_only: bool = False) -> List[Dict[str, Any]]:
        """Query events based on filters"""
        
        query = """
        SELECT * FROM events 
        WHERE city = $1 
        AND start_date >= CURRENT_DATE
        """
        params = [city]
        param_count = 1
        
        if date_filter == "tonight":
            query += f" AND start_date = CURRENT_DATE"
        elif date_filter == "weekend":
            query += f" AND EXTRACT(DOW FROM start_date) IN (6, 0)"
        elif date_filter == "next_week":
            query += f" AND start_date BETWEEN CURRENT_DATE + INTERVAL '7 days' AND CURRENT_DATE + INTERVAL '14 days'"
        
        if is_free_only:
            query += f" AND is_free = true"
        elif max_price is not None:
            param_count += 1
            query += f" AND (is_free = true OR price_amount <= ${param_count})"
            params.append(max_price)
        
        if categories:
            param_count += 1
            query += f" AND categories && ${param_count}"
            params.append(categories)
        
        query += " ORDER BY start_date, start_time LIMIT 10"
        
        result = await self.db.fetch(query, *params)
        return [dict(row) for row in result]
```

### 4. Response Generator

```python
class ResponseGenerator:
    def __init__(self):
        self.templates = {
            "events_found": "🎉 Found {count} events for {date} in {city}:\n\n{events}",
            "no_events": "😔 No events found for your criteria in {city}. Try different filters!",
            "event_item": "• {name} @ {venue} ({price})\n  📅 {date} {time}",
            "calendar_created": "📅 Calendar invite created! {download_link}"
        }
    
    def format_events_response(self, events: List[Dict], city: str, date_filter: str) -> str:
        """Format events into WhatsApp message"""
        if not events:
            return self.templates["no_events"].format(city=city)
        
        event_items = []
        for event in events[:5]:  # Limit to 5 events per message
            price = "Free" if event["is_free"] else f"€{event['price_amount']}"
            event_item = self.templates["event_item"].format(
                name=event["event_name"],
                venue=event["venue_name"],
                price=price,
                date=event["start_date"].strftime("%b %d"),
                time=event["start_time"].strftime("%H:%M") if event["start_time"] else "TBA"
            )
            event_items.append(event_item)
        
        events_text = "\n\n".join(event_items)
        
        return self.templates["events_found"].format(
            count=len(events),
            date=date_filter,
            city=city,
            events=events_text
        )
```

## 🔒 Security & Compliance

### 1. Data Protection
- **Encryption**: All messages encrypted in transit and at rest
- **Retention**: Auto-delete conversation data after 30 days
- **Consent**: Explicit opt-in for data collection
- **GDPR**: Right to deletion and data portability

### 2. User Privacy
- **Phone Number Protection**: Hash phone numbers for internal storage
- **Location Data**: City-level granularity only
- **Photo Processing**: Auto-delete uploaded images after processing

### 3. Rate Limiting
```python
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)

@app.post("/webhook/whatsapp")
@limiter.limit("60/minute")  # 60 messages per minute per user
async def handle_whatsapp_message(request: Request, webhook_data: WhatsAppWebhook):
    # Message handling logic
    pass
```

## 📈 Analytics & Monitoring

### 1. Key Metrics
- **User Engagement**: Messages per user, session length
- **Event Discovery**: Photos processed, events extracted
- **Query Patterns**: Most common queries, city preferences
- **Conversion**: Calendar invites created, tickets clicked

### 2. Monitoring Stack
```python
import logging
from prometheus_client import Counter, Histogram, Gauge

# Metrics
message_counter = Counter('whatsapp_messages_total', 'Total messages processed', ['type'])
processing_time = Histogram('event_processing_duration_seconds', 'Event processing time')
active_users = Gauge('active_users', 'Number of active users')

@app.middleware("http")
async def add_monitoring(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    processing_time.observe(time.time() - start_time)
    return response
```

## 🎯 Next Steps & Todos

### Immediate Actions (Week 1)
- [ ] Apply for WhatsApp Business API access
- [ ] Set up development environment and webhook infrastructure  
- [ ] Create basic message handling and intent classification system
- [ ] Design extended database schema for city-based event storage

### Development Phase (Week 2-4)
- [ ] Build conversation flow manager with state persistence
- [ ] Integrate photo processing with existing pipeline
- [ ] Implement natural language query processing
- [ ] Create event recommendation engine

### Advanced Features (Week 5-7)
- [ ] Calendar integration (ICS files + Google Calendar OAuth)
- [ ] Multi-language support and localization
- [ ] Advanced filtering and search capabilities
- [ ] User preference learning system

### Production Readiness (Week 8-9)
- [ ] Performance optimization and load testing
- [ ] Security audit and compliance verification
- [ ] Monitoring and analytics implementation
- [ ] User onboarding and help system

This comprehensive strategy provides a roadmap for transforming Local Pulse into a conversational, WhatsApp-based event discovery platform while leveraging the existing AI pipeline infrastructure.