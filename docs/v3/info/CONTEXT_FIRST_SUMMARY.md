# De Onderbuik v3: Context-First Architecture Summary

## The Paradigm Shift

We've fundamentally reimagined how De Onderbuik stores and retrieves information. Instead of rigid JSON schemas with predefined fields, **everything is now stored as natural language context** that LLMs can directly interpret.

## Core Concept: Context Documents

A context document is simply a rich, descriptive text about an entity (event, venue, artist, etc.) paired with vector embeddings for semantic search.

### Example Context Document

```text
Electronic music showcase at Paradiso Amsterdam on March 15, 2024.
The event runs from 22:00 to 04:00 featuring German composer and pianist
Nils Frahm, known for blending classical piano with electronic elements.
Frahm has 2.5 million monthly Spotify listeners and regularly sells out
venues across Europe.

The venue is a converted church that has become Amsterdam's premier
music venue with a capacity of 1500. The intimate atmosphere and
exceptional acoustics make it perfect for Frahm's emotional performances.

Tickets are €35 for early bird and €45 at the door. The event includes
live visual projections synchronized with the music. Previous shows by
this artist at this venue have sold out weeks in advance.

Additional information: The artist also conducts masterclasses and has
a custom-built studio in Berlin where he designs unique instruments.
Recent album "Music for Animals" explores ambient soundscapes over three hours.
```

## Why This Changes Everything

### 1. Infinite Flexibility

**Old Way**: Define schema for every entity type

```javascript
// Need different schemas for each type
ArtistSchema = { spotify_url, soundcloud_url, genres };
SpeakerSchema = { linkedin_url, topics, publications };
VenueSchema = { capacity, opening_hours, menu_url };
// Adding new types requires code changes
```

**New Way**: Just describe it naturally

```text
"This performer creates AI-generated music using custom algorithms..."
// Works immediately, no schema needed
```

### 2. Semantic Search vs SQL Queries

**Old Way**: Exact field matching

```sql
SELECT * FROM events
WHERE venue.city = 'Amsterdam'
AND date >= '2024-03-15'
```

**New Way**: Search by meaning

```python
search("intimate jazz venues in Amsterdam")
# Finds venues described as cozy, small, atmospheric, etc.
```

### 3. No Schema Changes

**Old Way**: Schema changes require complex updates

```python
# V1: event.price (number)
# V2: event.price (object with amount, currency)
# V3: event.pricing (array of tier objects)
# Each change needs schema updates
```

**New Way**: Just append information

```text
Original: "Tickets cost €30"
Enhanced: "Tickets cost €30. VIP packages available for €75 including meet-and-greet"
# No schema changes needed
```

## Technical Implementation

### Storage Layers

1. **Pinecone** (Vector Database)

   - Stores embeddings for semantic search
   - Enables similarity detection
   - Scales to millions of contexts

2. **Firestore** (Metadata & Full Text)

   - Stores complete context text (no size limits)
   - Minimal operational metadata
   - User/session management

3. **Redis** (Cache)
   - Hot context caching
   - Query result caching
   - Embedding cache

### Data Flow

```
1. Input (poster/text)
   ↓
2. Generate natural language context
   ↓
3. Create embeddings (768-dim vectors)
   ↓
4. Store in vector DB + Firestore
   ↓
5. Background enrichment appends details
   ↓
6. Semantic search retrieves relevant contexts
   ↓
7. LLM uses contexts to answer queries
```

## Benefits Realized

### For Development

- **No schema design debates**: Just write what you see
- **No JSON parsing errors**: Text in, text out
- **No schema updates**: Append-only evolution
- **No type hierarchies**: Everything is context

### For Users

- **Natural queries**: "What's happening tonight?" just works
- **Better results**: Semantic search understands intent
- **Richer information**: Contexts grow over time
- **No rigid categories**: A DJ who teaches is both, naturally

### For Maintenance

- **Future-proof**: New entity types need zero code
- **Self-documenting**: Contexts explain themselves
- **Debugging simplicity**: Read the context, understand the data
- **LLM-native**: Models work with text, not JSON

## Key Principles

1. **Store narrative, not data**: Tell the story of the event/venue/artist
2. **Search by meaning**: Let embeddings handle similarity
3. **Enhance by appending**: Add new information to existing context
4. **Trust the LLM**: No parsing, let models interpret naturally
5. **Embrace flexibility**: Unknown fields become part of the narrative

## Data Structure Example

Converting structured data to context-first:

```python
# Traditional structured data
{
  "event_name": "Jazz Night",
  "venue": {"id": "123", "name": "Bimhuis"},
  "date": "2024-03-20T20:30:00"
}

# Becomes natural context
"""
Jazz Night at Bimhuis on March 20, 2024 at 8:30 PM.
Bimhuis is Amsterdam's premier jazz venue located on the IJ river
with stunning views and exceptional acoustics.
"""
```

## Success Metrics

- **Zero schema errors**: Can't have schema errors without schemas
- **Infinite entity types**: Support any new concept without code
- **Rich contexts**: Average 500+ words after enrichment
- **Fast search**: < 500ms semantic retrieval
- **High relevance**: > 0.75 average similarity scores

## Conclusion

The context-first architecture represents a fundamental shift in thinking about data. Instead of forcing information into rigid structures, we preserve its natural richness and let LLMs interpret it as needed.

This approach aligns perfectly with how LLMs work - they're designed to understand natural language, not parse JSON. By storing information as context, we're working with the grain of the technology rather than against it.

The result is a system that's more flexible, more maintainable, and more capable than any schema-based approach could be.
