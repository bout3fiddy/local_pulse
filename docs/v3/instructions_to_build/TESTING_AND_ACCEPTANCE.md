## Testing Strategy & Acceptance Criteria — Context-First Architecture

### Core Testing Philosophy

Test the **hybrid approach**: context quality for semantic search AND metadata accuracy for precise filtering. Verify that:

1. Contexts are rich and LLM-consumable
2. Metadata extraction is accurate with source grounding
3. Hybrid search combines both effectively

### Test Categories

#### 1. Context Generation Tests

```python
@pytest.mark.asyncio
async def test_hybrid_extraction():
    """Test parallel context generation and metadata extraction."""

    # Run hybrid extraction
    context, metadata = await hybrid_extract(test_poster_image)

    # Context should be natural language
    assert isinstance(context, str)
    assert len(context) > 200  # Meaningful description
    assert not context.startswith("{")
    assert "venue_id" not in context  # No structured fields

    # Metadata should be structured with groundings
    assert "fields" in metadata
    assert "groundings" in metadata
    assert "confidence" in metadata

    # Check extracted fields
    fields = metadata["fields"]
    assert "city" in fields
    assert "venue_name" in fields
    assert "event_date" in fields

    # Check source grounding
    groundings = metadata["groundings"]
    assert "city" in groundings
    assert "source" in groundings["city"]
    assert "confidence" in groundings["city"]
    assert groundings["city"]["confidence"] > 0.8

@pytest.mark.asyncio
async def test_langextract_accuracy():
    """Test LangExtract extraction accuracy."""

    test_text = "DJ Koze at Paradiso Amsterdam on March 15, 2024. Tickets €35-45."

    metadata = await lang_extract.extract(test_text)

    # Verify accurate extraction
    assert metadata["fields"]["artist_names"] == ["DJ Koze"]
    assert metadata["fields"]["venue_name"] == "Paradiso"
    assert metadata["fields"]["city"] == "Amsterdam"
    assert metadata["fields"]["event_date"] == "2024-03-15"
    assert metadata["fields"]["price_min"] == 35.0
    assert metadata["fields"]["price_max"] == 45.0

    # Verify source grounding
    assert "chars 0-7" in metadata["groundings"]["artist_names"]["source"]

@pytest.mark.asyncio
async def test_context_enrichment():
    """Test that enrichment enhances contexts naturally."""

    original = "DJ Koze performs at Paradiso Amsterdam on March 15."
    enriched = await enrich_context(original)

    # Should be longer and more detailed
    assert len(enriched) > len(original)

    # Should preserve original info
    assert "DJ Koze" in enriched
    assert "Paradiso" in enriched

    # Should add new information naturally
    assert enriched.count(".") > original.count(".")  # More sentences
```

#### 2. Embedding & Search Tests

```python
@pytest.mark.asyncio
async def test_semantic_search():
    """Test that semantic search finds relevant contexts."""

    # Store test contexts
    contexts = [
        "Electronic music festival at ADE featuring techno and house DJs.",
        "Classical concert at Concertgebouw with symphony orchestra.",
        "Jazz evening at Bimhuis with experimental improvisations."
    ]

    for ctx in contexts:
        await store_context(ctx)

    # Search semantically (not by keywords)
    results = await search_contexts("EDM party")

    # Should find electronic music even without exact match
    assert "electronic" in results[0].content.lower()

    # Should rank by relevance
    query_embedding = await generate_embeddings("intimate jazz")
    results = await vector_store.search(query_embedding, top_k=3)
    assert "jazz" in results[0].content.lower()

@pytest.mark.asyncio
async def test_hybrid_search_capabilities():
    """Test that hybrid search combines semantic and structured queries."""

    # Pure semantic search
    semantic_results = await search_contexts("cozy jazz bars with intimate atmosphere")
    assert len(semantic_results) > 0

    # Precise metadata filtering
    filtered_results = await search_with_filters(
        city="Amsterdam",
        date_range=("2024-03-15", "2024-03-17"),
        price_max=50
    )
    assert all(r.metadata["city"] == "Amsterdam" for r in filtered_results)
    assert all(r.metadata["price_max"] <= 50 for r in filtered_results)

    # Hybrid: semantic + filters
    hybrid_results = await hybrid_search(
        query="electronic music with good sound system",
        filters={"city": "Amsterdam", "venue_name": "Paradiso"}
    )
    assert len(hybrid_results) > 0
    assert all(r.metadata["venue_name"] == "Paradiso" for r in hybrid_results)
```

#### 3. Duplicate Detection Tests

```python
@pytest.mark.asyncio
async def test_context_similarity_detection():
    """Test duplicate detection via embedding similarity."""

    context1 = "Rock concert at Melkweg on April 1st featuring The National."
    context2 = "The National performs at Melkweg Amsterdam on April 1."  # Same event, different wording
    context3 = "Jazz night at Bimhuis on April 1st."  # Different event

    emb1 = await generate_embeddings(context1)
    emb2 = await generate_embeddings(context2)
    emb3 = await generate_embeddings(context3)

    # Similar contexts should have high similarity
    similarity_1_2 = cosine_similarity(emb1, emb2)
    assert similarity_1_2 > 0.85  # Same event

    # Different contexts should have lower similarity
    similarity_1_3 = cosine_similarity(emb1, emb3)
    assert similarity_1_3 < 0.7  # Different events
```

#### 4. Context Assembly Tests

```python
@pytest.mark.asyncio
async def test_context_assembly_under_limit():
    """Test that assembled contexts stay under 40% window."""

    # Create large context collection
    contexts = ["Long context " * 100 for _ in range(10)]

    assembled = await assemble_contexts(
        retrieved_contexts=contexts,
        user_context="User preferences...",
        session_context="Previous conversation...",
        max_tokens=3200  # 40% of 8k
    )

    token_count = estimate_tokens(assembled)
    assert token_count <= 3200

    # Should compress if needed
    assert "..." in assembled or len(assembled) < sum(len(c) for c in contexts)
```

#### 5. LLM Integration Tests

```python
@pytest.mark.asyncio
async def test_llm_with_filtered_contexts():
    """Test that LLMs work with contexts retrieved via hybrid search."""

    # User asks for specific event
    query = "What electronic events are happening in Amsterdam on March 15?"

    # System uses hybrid search
    contexts = await hybrid_search(
        query="electronic events",
        filters={
            "city": "Amsterdam",
            "event_date": "2024-03-15"
        }
    )

    # LLM consumes the narrative contexts directly
    full_context = "\n\n".join([c.content for c in contexts])
    response = await llm.complete(
        f"Contexts:\n{full_context}\n\nQuestion: {query}"
    )

    # Response should be accurate based on filtered results
    assert "Amsterdam" in response
    assert "March 15" in response or "15/03" in response

    # No JSON parsing in the LLM flow
    assert "json.loads" not in str(llm.complete.__code__)

@pytest.mark.asyncio
async def test_metadata_filter_precision():
    """Test that metadata filters are precise."""

    # Insert test data with specific metadata
    await store_context_with_metadata(
        context="Jazz night at Bimhuis Amsterdam on March 14",
        metadata={"city": "Amsterdam", "event_date": "2024-03-14", "venue_name": "Bimhuis"}
    )
    await store_context_with_metadata(
        context="Electronic festival at Paradiso Amsterdam on March 15",
        metadata={"city": "Amsterdam", "event_date": "2024-03-15", "venue_name": "Paradiso"}
    )

    # Query for specific date
    results = await search_with_filters(event_date="2024-03-15")

    # Should only return March 15 events
    assert len(results) == 1
    assert "Paradiso" in results[0].content
    assert "March 15" in results[0].content
```

#### 6. Context Generation Tests

```python
@pytest.mark.asyncio
async def test_context_generation_quality():
    """Test quality of generated contexts from raw data."""

    # Sample event data
    event_data = {
        "event_name": "Techno Night",
        "venue": {"name": "Paradiso", "city": "Amsterdam"},
        "date": "2024-03-15T22:00:00",
        "price": {"amount": 30, "currency": "EUR"}
    }

    # Generate context
    context = await generate_context_from_data(event_data)

    # Should be natural language
    assert "Techno Night" in context
    assert "Paradiso" in context
    assert "Amsterdam" in context
    assert "€30" in context or "30 EUR" in context

    # Should NOT contain JSON structure
    assert "venue_id" not in context
    assert "{" not in context

    # Should be descriptive narrative
    assert len(context) > 100
    assert context.count(".") >= 2  # Multiple sentences
```

### Performance Tests

```python
@pytest.mark.benchmark
async def test_context_retrieval_speed():
    """Test semantic search performance."""

    # Pre-load 10,000 contexts
    await load_test_contexts(10000)

    # Search should be fast
    start = time.time()
    results = await search_contexts("electronic music amsterdam")
    duration = time.time() - start

    assert duration < 0.5  # Under 500ms
    assert len(results) > 0

@pytest.mark.benchmark
async def test_embedding_cache_performance():
    """Test that embedding cache improves performance."""

    text = "Test context for embedding generation"

    # First call - generates embeddings
    start = time.time()
    emb1 = await generate_embeddings(text)
    first_duration = time.time() - start

    # Second call - from cache
    start = time.time()
    emb2 = await generate_embeddings(text)
    cached_duration = time.time() - start

    assert cached_duration < first_duration * 0.1  # 10x faster
    assert emb1 == emb2  # Same result
```

### Quality Tests

```python
async def test_context_quality_metrics():
    """Test context quality assessment."""

    good_context = """
    Jazz concert at North Sea Jazz Festival on July 15, 2024.
    Features Kamasi Washington, known for cosmic jazz and spiritual
    compositions. Show starts at 20:00 at Ahoy Rotterdam.
    Tickets range from €65 to €120 depending on seating.
    """

    poor_context = "Event happening. Music. Come."

    good_quality = await assess_context_quality(good_context)
    poor_quality = await assess_context_quality(poor_context)

    assert good_quality["completeness"] > 0.8
    assert good_quality["length"] > 50
    assert good_quality["has_date"] == True
    assert good_quality["has_venue"] == True
    assert good_quality["has_price"] == True

    assert poor_quality["completeness"] < 0.3
    assert poor_quality["length"] < 20
```

### Acceptance Criteria

#### Core Functionality

✅ **Hybrid Extraction**: Posters → narrative context + structured metadata  
✅ **Context Quality**: Natural language narratives (200+ words)  
✅ **Metadata Accuracy**: LangExtract extraction >90% accurate  
✅ **Source Grounding**: Every field traced to source location  
✅ **Semantic Search**: Find contexts by meaning (>0.7 relevance)  
✅ **Precise Filtering**: Exact matches on city, date, venue, price  
✅ **Hybrid Search**: Combine semantic + metadata filters  
✅ **Duplicate Detection**: Identify similar contexts (>0.85 similarity)  
✅ **Enrichment**: Contexts grow richer over time (+50% content)  
✅ **No Manual Parsing**: LangExtract handles structure extraction  
✅ **Flexibility**: New entities just need schema update

#### Performance

✅ Parallel extraction (context + metadata) < 2s  
✅ LangExtract extraction < 1s  
✅ Semantic search < 500ms  
✅ Metadata filtering < 100ms  
✅ Hybrid search < 600ms  
✅ Context assembly < 100ms  
✅ Response streaming starts < 1s  
✅ Cache hit rate > 60%

#### Quality

✅ Average context length > 300 words after enrichment  
✅ Search relevance score > 0.75 average  
✅ Context completeness > 0.7 average  
✅ Metadata extraction accuracy > 90%  
✅ Source grounding confidence > 0.85 average  
✅ Filter precision = 100% (exact matches)  
✅ No legacy collections in Firestore

### Test Fixtures

```python
# tests/fixtures/contexts.py

@pytest.fixture
def sample_contexts():
    """Rich context examples for testing."""
    return [
        """
        Electronic music showcase at Paradiso Amsterdam on March 15, 2024.
        The event runs from 22:00 to 04:00 featuring German composer Nils Frahm,
        known for blending classical piano with electronic elements.
        The venue is a historic church converted to a music venue with capacity
        for 1500 people. Tickets are €35 for early bird, €45 at the door.
        """,
        """
        Contemporary art exhibition "Future Visions" at Stedelijk Museum.
        Running from March 1 to May 31, 2024. Features AI-generated artworks
        and interactive installations exploring technology's impact on creativity.
        Entry €18.50, students €9. Open Tuesday-Sunday 10:00-18:00.
        """
    ]

@pytest.fixture
def mock_vector_store():
    """In-memory vector store for testing."""

    class MockVectorStore:
        def __init__(self):
            self.contexts = {}

        async def store(self, id, content, embeddings):
            self.contexts[id] = {
                "content": content,
                "embeddings": embeddings
            }

        async def search(self, query_embedding, top_k=5):
            # Simple similarity search
            results = []
            for id, doc in self.contexts.items():
                similarity = cosine_similarity(
                    query_embedding,
                    doc["embeddings"]
                )
                results.append((similarity, doc))

            results.sort(reverse=True)
            return [doc for _, doc in results[:top_k]]

    return MockVectorStore()
```

### CI/CD Integration

```yaml
name: Context-First Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v3

      - name: Install Poetry
        run: pip install poetry

      - name: Install dependencies
        run: poetry install

      - name: Test context generation
        run: poetry run pytest tests/test_context_generation.py

      - name: Test semantic search
        run: poetry run pytest tests/test_search.py

      - name: Test enrichment
        run: poetry run pytest tests/test_enrichment.py

      - name: Test performance
        run: poetry run pytest tests/test_performance.py -m benchmark

      - name: Check context quality
        run: poetry run python scripts/assess_context_quality.py

      - name: Verify no JSON schemas
        run: |
          ! grep -r "TypedDict\|BaseModel.*venue\|entity" de_onderbuik_v3/
          ! grep -r "json.loads\|json.dumps" de_onderbuik_v3/graphs/
```

### Success Metrics

- **Zero schema errors**: Not possible when there's no schema!
- **Infinite flexibility**: Add "hologram performer" without touching code
- **Natural search**: "cozy jazz bars" finds relevant venues
- **Rich contexts**: Average 500+ words after enrichment
- **Fast retrieval**: p95 < 1s for any query
- **Happy LLMs**: Direct context consumption, no parsing
