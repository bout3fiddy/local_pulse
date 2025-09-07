# De Onderbuik v4 Issues to Resolve

**Date**: September 7, 2025
**Status**: CRITICAL ENRICHMENT PIPELINE REDESIGN NEEDED
**Priority**: COMPLETE MULTI-AGENT ENRICHMENT ARCHITECTURE

---

## CRITICAL ENRICHMENT PIPELINE ISSUES [BLOCKING]

### 1. INSUFFICIENT POSTER ANALYSIS AGENT [CRITICAL]

**Current Problem**: The poster ingestion model only extracts basic event data but doesn't generate proper search strings for enrichment APIs.

**Impact**:

- Generic searches like "VOGELFREI" match wrong entities (German legal term vs Utrecht venue)
- Hardcoded location context ("Utrecht") makes no sense for global system
- Poor search quality leads to irrelevant enrichment data

**Required Solution - Multi-Output Poster Agent**:

The poster analysis agent should output:

1. **Basic Event Data**: Title, venue, date, time, price, artists (current functionality)
2. **Search Strings for APIs**: Contextual search queries optimized for each enrichment service
3. **Confidence Scores**: How confident the agent is about each extracted field
4. **Disambiguation Context**: Additional context to help distinguish entities

**Example Multi-Output Structure**:

```json
{
  "event_data": {
    "title": "ELEKTRON LONGING RESILIENCE",
    "venue": "VOGELFREI",
    "date": "2023-10-31",
    "artists": ["PLASTIC PERSOON", "BOTERBOTER"]
  },
  "search_strings": {
    "venue_google_places": "VOGELFREI Utrecht event venue",
    "venue_google_kg": "VOGELFREI Utrecht Netherlands venue",
    "venue_tavily": "VOGELFREI Utrecht event space venue booking",
    "artist_searches": [
      "PLASTIC PERSOON Dutch electronic musician",
      "BOTERBOTER Utrecht synth songwriter"
    ],
    "event_tavily": "ELEKTRON LONGING RESILIENCE VOGELFREI Utrecht October 2023"
  },
  "confidence": {
    "venue_name": 0.95,
    "event_title": 0.9,
    "date": 0.85,
    "artists": 0.8
  },
  "disambiguation": {
    "venue_type": "event_venue",
    "location": "Utrecht, Netherlands",
    "genre": "electronic music",
    "event_type": "live_performance"
  }
}
```

### 2. MODEL ARCHITECTURE OVERSIMPLIFICATION [CRITICAL]

**Current Problem**: Using separate vision and text models when one model can handle everything.

**Impact**:

- Unnecessary complexity with two models
- Higher costs for vision processing
- Inconsistent extraction quality

**Required Solution - Single Model Architecture**:

Use **Gemini 2.5 Flash Lite** for everything:

- ✅ **Text extraction** from posters
- ✅ **Search string generation**
- ✅ **Enrichment validation**
- ✅ **Data pruning and filtering**

**Benefits**:

- Consistent model behavior across pipeline
- Lower costs (no vision model premium)
- Simpler configuration and maintenance
- Better integration between pipeline stages

### 3. NO ENRICHMENT VALIDATION AGENT [CRITICAL]

**Current Problem**: No validation of whether enrichment data is relevant to the original event.

**Impact**:

- Irrelevant enrichment data stored (German legal terms vs Utrecht venues)
- No quality control on enriched information
- Users get confusing or wrong information

**Required Solution - Enrichment Validation Agent**:

After enrichment, run a **Gemini 2.5 Flash Lite** validation agent that:

1. **Compares** original event data with enrichment results
2. **Filters out** irrelevant enrichment data
3. **Scores** enrichment relevance and quality
4. **Prunes** enrichment data to only keep relevant information
5. **Flags** low-quality enrichments for human review

**Example Validation Process**:

```json
{
  "original_event": {
    "venue": "VOGELFREI",
    "location": "Utrecht",
    "genre": "electronic music"
  },
  "enrichment_input": {
    "venue_data": {
      "description": "German legal term for outlawry",
      "wikipedia": "https://en.wikipedia.org/wiki/Vogelfrei"
    }
  },
  "validation_result": {
    "relevance_score": 0.1,
    "keep_enrichment": false,
    "reason": "Enrichment is about German legal term, not Utrecht venue",
    "alternative_action": "search_with_different_query"
  }
}
```

### 4. NO HUMAN-IN-THE-LOOP ENRICHMENT [CRITICAL]

**Current Problem**: No collaborative approach to ensure enrichment quality.

**Impact**:

- System makes assumptions without user validation
- No way to correct wrong enrichment data
- Missing human knowledge that could improve results

**Required Solution - Collaborative Enrichment Agent**:

After poster ingestion, engage user in conversation:

1. **Present** extracted event data for user validation
2. **Ask** clarifying questions about venue, artists, genre
3. **Collect** additional human knowledge
4. **Incorporate** user feedback into enrichment process
5. **Learn** from user corrections for future improvements

**Example Collaborative Flow**:

```
Agent: "I extracted this event data from your poster:
- Event: ELEKTRON LONGING RESILIENCE
- Venue: VOGELFREI
- Date: October 31, 2023
- Artists: PLASTIC PERSOON, BOTERBOTER, WILDGROEI

Is this correct? Can you tell me more about:
- What type of venue is VOGELFREI?
- What genre of music is this event?
- Are there any artists I missed or misread?"

User: "Yes, VOGELFREI is an event space in Utrecht. It's electronic/experimental music. You got all the artists right."

Agent: "Thanks! I'll use this to improve the enrichment search."
```

### 5. FINAL DATA CURATION MISSING [OPTIONAL]

**Current Problem**: No final pass to clean and organize enrichment data before storage.

**Impact**:

- Raw enrichment data stored without organization
- Inconsistent data quality in database
- No removal of irrelevant or low-quality information

**Required Solution - Final Curation Agent**:

Before storing in database, run **Gemini 2.5 Flash Lite** curation that:

1. **Organizes** all enrichment data into consistent structure
2. **Removes** irrelevant or low-quality information
3. **Synthesizes** information from multiple sources
4. **Creates** final clean event record
5. **Validates** data completeness and quality

---

## MULTI-AGENT ENRICHMENT ARCHITECTURE [REDESIGN]

### Agent 1: Poster Analysis Agent

**Model**: Gemini 2.5 Flash Lite  
**Input**: Poster image  
**Output**: Event data + optimized search strings + confidence scores + disambiguation context

**Responsibilities**:

- Extract all visible event information
- Generate API-specific search strings
- Provide confidence scores for each field
- Add disambiguation context for entity resolution

### Agent 2: Search String Optimization Agent

**Model**: Gemini 2.5 Flash Lite  
**Input**: Basic event data + user context  
**Output**: API-specific search queries optimized for each service

**Responsibilities**:

- Optimize search strings for Google Places API
- Optimize search strings for Google Knowledge Graph
- Optimize search strings for Tavily research
- Add appropriate context without hardcoding

### Agent 3: Enrichment Validation Agent

**Model**: Gemini 2.5 Flash Lite  
**Input**: Original event data + enrichment results  
**Output**: Filtered/validated enrichment data + quality scores

**Responsibilities**:

- Compare enrichment relevance to original event
- Filter out irrelevant enrichment data
- Score enrichment quality and usefulness
- Flag low-quality enrichments for review

### Agent 4: Collaborative Enhancement Agent

**Model**: Gemini 2.5 Flash Lite  
**Input**: Event data + enrichment results  
**Output**: User questions + feedback integration + improved data

**Responsibilities**:

- Present extracted data for user validation
- Ask clarifying questions about unclear data
- Collect additional human knowledge
- Learn from user corrections

### Agent 5: Final Data Curation Agent

**Model**: Gemini 2.5 Flash Lite  
**Input**: All enrichment data + user feedback  
**Output**: Clean, validated, comprehensive event data for storage

**Responsibilities**:

- Synthesize all enrichment sources
- Remove irrelevant or contradictory data
- Organize data into consistent structure
- Create final event record for database

---

## SPECIFIC TECHNICAL ISSUES TO RESOLVE

### 6. HARDCODED LOCATION CONTEXT [HIGH]

**Problem**:

```python
search_name = f"{entity_name} Utrecht"  # BAD - hardcoded
```

**Solution**:

- Extract location context from poster analysis
- Use dynamic location context based on event data
- Support global venues, not just Utrecht

### 7. WRONG ENTITY MATCHING [HIGH]

**Problem**:

- "VOGELFREI" matches German legal term (kg:/m/0k0w399)
- Should match Utrecht venue from https://www.vogelfrei.nl/

**Solution**:

- Better search string generation with venue context
- Use Google Places API for venue-specific searches
- Implement entity disambiguation logic

### 8. NO ENRICHMENT QUALITY CONTROL [HIGH]

**Problem**:

- System stores irrelevant enrichment data
- No validation of enrichment relevance
- No pruning of low-quality data

**Solution**:

- Implement enrichment validation agent
- Score enrichment relevance automatically
- Filter out irrelevant data before storage

### 9. MISSING COLLABORATIVE FEATURES [HIGH]

**Problem**:

- No user interaction after poster upload
- No way to correct extraction mistakes
- No human knowledge integration

**Solution**:

- Implement conversational enrichment flow
- Add user validation and feedback collection
- Create learning system from user corrections

### 10. COLLABORATIVE ENDPOINTS MISSING FROM MAIN APP [CRITICAL]

**Problem**:

The main app (`main_app.py`) lacks collaborative conversation endpoints despite having basic chat functionality.

**Current State**:

- ✅ Basic `/api/v1/chat` endpoint exists
- ✅ Query processing (`/query`) works
- ✅ Organizer ingestion (`/organizer/ingest`) functional
- ❌ **Missing**: Session-aware conversation management
- ❌ **Missing**: Collaborative organizer enhancement endpoints
- ❌ **Missing**: Context preservation across conversation turns

**Impact**:

- E2E tests bypass the actual API and call components directly
- No real collaborative conversation flow in production app
- Session management exists but isn't integrated into main endpoints
- Manual API call tracking in tests instead of using real endpoints

**Required Solution - Collaborative API Integration**:

Add collaborative endpoints to `main_app.py`:

1. **Session Management Integration**: Make `/api/v1/chat` session-aware
2. **Organizer Conversation Endpoints**: Add collaborative enhancement flow
3. **Context Preservation**: Maintain conversation state across turns
4. **Multi-turn Conversations**: Support pricing/packages/vibe collection

**Example Missing Endpoints**:

```http
POST /api/v1/organizer/session     # Create organizer session
POST /api/v1/organizer/enhance     # Collaborative enhancement conversation
GET  /api/v1/session/{id}/context  # Get conversation context
POST /api/v1/session/{id}/turn     # Add conversation turn
```

### 11. E2E TEST ARCHITECTURE BYPASSES MAIN APP [CRITICAL]

**Problem**:

The E2E test directly calls internal components instead of testing the actual API endpoints.

**Current Test Approach (WRONG)**:

```python
# Direct component calls - bypasses main app
text_extractor = UnifiedExtractor()
enrichment_pipeline = ResilientEnrichmentPipeline()
self.vector_store.add_event()
self.api_calls.append({...})  # Manual tracking
```

**Impact**:

- E2E test doesn't validate actual API behavior
- Manual API call tracking instead of real HTTP requests
- Test complexity due to component-level testing
- No validation of FastAPI endpoint integration

**Required Solution - True E2E API Testing**:

E2E test should use actual HTTP calls to main app:

```python
# Proper E2E test approach (RIGHT)
async with httpx.AsyncClient(app=app, base_url="http://test") as client:
    # 1. Organizer uploads poster via API
    response = await client.post("/organizer/ingest", files={"file": poster})

    # 2. Wait for background processing
    await wait_for_job_completion(client, response.json()["job_id"])

    # 3. Event seeker queries via API
    response = await client.post("/api/v1/chat", json={"message": "romantic dinner"})

    # 4. Verify collaborative features in response
    assert "dinner + show package" in response.json()["response"]
```

**Benefits**:

- Tests actual API behavior end-to-end
- Validates FastAPI integration
- Simpler test structure
- Real HTTP request/response validation

### 12. SESSION MANAGEMENT NOT INTEGRATED [HIGH]

**Problem**:

Session management components exist but aren't integrated into main app endpoints.

**Current State**:

- ✅ `SessionManager` class implemented
- ✅ `ConversationManager` class implemented
- ✅ Session collections in ChromaDB
- ❌ **Missing**: Integration with `/api/v1/chat` endpoint
- ❌ **Missing**: Session creation/retrieval in API calls
- ❌ **Missing**: Context preservation between requests

**Impact**:

- Chat endpoint doesn't maintain conversation history
- No user session tracking
- Context lost between API calls
- Collaborative features can't work without session state

**Required Solution - Session Integration**:

Integrate session management into main app:

1. **Middleware**: Add session middleware to create/retrieve sessions
2. **Chat Endpoint**: Make `/api/v1/chat` session-aware with context
3. **Session Headers**: Support session IDs in request headers
4. **Context Building**: Build conversation context from session history

---

## IMPLEMENTATION ROADMAP

### Sprint 1: Search String Generation [CRITICAL]

**Goal**: Generate proper search strings for each enrichment API

**Tasks**:

1. Modify poster analysis agent to _also_ output search strings
2. Use search string for Google KG and Tavily enrichment processes
3. Create search string optimization logic
4. Remove hardcoded location context
5. Test with various poster types

**Success Criteria**:

- Search strings find correct entities (venues, entities, events)
- No hardcoded assumptions (no f'{} _Utrecht_') (hardcoded city name: that should be inferred by the agent)
- Works for global events, not just Utrecht
- Search strings are not too big. Between num_words_entity + 2 as max (so ABC Labs <insert search string addendum 1> <insert search string addendum 2>)
- Implemented: `search_strings` added to extraction result; optimizer module creates short, provider-specific queries; providers accept explicit `search_query`; real-poster enrichment tests iterate fixed images and validate against human-maintained references.

### Sprint 2: Enrichment Validation [CRITICAL]

**Goal**: Validate enrichment relevance before storage

**Tasks**:

1. Implement enrichment validation agent
2. Create relevance scoring system
3. Add data pruning logic
4. Test with known good/bad enrichments

**Success Criteria**:

- Irrelevant enrichments filtered out
- Quality scores accurately reflect usefulness
- Only relevant data stored in database

### Sprint 3: Collaborative Enhancement [HIGH]

**Goal**: Add human-in-the-loop validation and improvement

**Tasks**:

1. Design conversational enrichment flow
2. Implement user feedback collection
3. Add learning from user corrections
4. Create improvement tracking

**Success Criteria**:

- Users can validate and correct extractions
- System learns from user feedback
- Enrichment quality improves over time

### Sprint 4: Main App Collaborative Integration [CRITICAL]

**Goal**: Integrate collaborative conversation endpoints into main app

**Tasks**:

1. Add session middleware to main app
2. Make `/api/v1/chat` endpoint session-aware
3. Add collaborative organizer enhancement endpoints
4. Implement context preservation across conversation turns
5. Add session management endpoints

**Success Criteria**:

- Chat endpoint maintains conversation history
- Organizer collaborative flow works via API
- Session state preserved between requests
- Context building from session history functional

### Sprint 5: E2E Test Architecture Fix [CRITICAL]

**Goal**: Convert E2E test to use actual API endpoints instead of direct component calls

**Tasks**:

1. Replace direct component calls with HTTP requests
2. Use FastAPI TestClient for API testing
3. Remove manual API call tracking
4. Add proper job completion waiting
5. Test collaborative flow via real endpoints

**Success Criteria**:

- E2E test uses only HTTP API calls
- Tests validate actual FastAPI endpoint behavior
- Simpler test structure with real request/response validation
- No direct component instantiation in tests

### Sprint 6: Session Management Integration [HIGH]

**Goal**: Fully integrate session management into all main app endpoints

**Tasks**:

1. Add session creation/retrieval middleware
2. Update all endpoints to be session-aware
3. Implement conversation context building
4. Add session ID support in request headers
5. Test session persistence across requests

**Success Criteria**:

- All endpoints support session management
- Context preserved between API calls
- Session middleware handles creation/retrieval automatically
- Conversation history accessible via API

### Sprint 7: Model Simplification [MEDIUM]

**Goal**: Simplify to single model architecture

**Tasks**:

1. Migrate vision processing to Gemini 2.5 Flash Lite
2. Remove vision model configuration
3. Optimize costs and performance
4. Update all documentation

**Success Criteria**:

- Single model handles all processing
- Costs reduced by removing vision model
- Consistent behavior across pipeline

---

## SUCCESS METRICS

### Quality Metrics

- **Entity Accuracy**: >95% correct venue/artist identification
- **Enrichment Relevance**: >90% of enriched data is relevant
- **User Validation**: >80% of users confirm enrichment accuracy
- **Data Quality**: <5% irrelevant data in final storage

### Performance Metrics

- **Processing Time**: <15 seconds total pipeline
- **Cost Efficiency**: <$0.03 per poster processing
- **User Engagement**: >70% users complete collaborative validation
- **System Learning**: Enrichment accuracy improves 10% per month

### Technical Metrics

- **API Success Rate**: >95% successful enrichment calls
- **Search Accuracy**: >90% correct entity matching
- **Validation Accuracy**: >95% correct relevance scoring
- **Pipeline Reliability**: <1% failed poster processing

### Architectural Metrics

- **API Integration**: 100% of features accessible via HTTP endpoints
- **Session Management**: >95% session state preservation across requests
- **E2E Test Coverage**: 100% of collaborative flow tested via real API calls
- **Endpoint Completeness**: All collaborative features available via REST API
- **Context Preservation**: >90% conversation context maintained across turns

---

**Bottom Line**: The current system has two critical architectural gaps: (1) The enrichment pipeline works technically but produces poor-quality results due to inadequate search string generation and lack of validation, and (2) The main app lacks collaborative conversation endpoints, forcing E2E tests to bypass the API entirely. We need both a multi-agent enrichment redesign AND proper API integration to create a production-ready system.

**Next Focus**:

1. **Immediate Priority**: Integrate collaborative endpoints into main app and fix E2E test architecture
2. **Concurrent Priority**: Implement multi-agent enrichment with intelligent search string generation and validation

**Critical Path**: API integration must be completed before enrichment improvements, as the current E2E test reveals that collaborative features exist only at the component level, not as accessible API endpoints.
