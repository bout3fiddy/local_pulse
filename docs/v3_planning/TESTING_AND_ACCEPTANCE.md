## Testing Strategy & Acceptance Criteria — Context-First Architecture

### Core Testing Philosophy

Test **context quality and retrieval** rather than schema compliance. No JSON validation, no field checking - just verify that contexts are rich, searchable, and useful.

### Test Categories

#### 1. Context Generation Tests

```python
@pytest.mark.asyncio
async def test_poster_to_context():
    """Test that posters generate rich natural language contexts."""

    context = await generate_poster_context(test_poster_image)

    # Context should be natural language, not JSON
    assert isinstance(context, str)
    assert len(context) > 200  # Meaningful description

    # Should contain key information (but no strict structure)
    assert any(word in context.lower() for word in ["event", "concert", "show"])
    assert any(char in context for char in ["€", "$"])  # Has pricing

    # Should NOT be JSON
    assert not context.startswith("{")
    assert "venue_id" not in context  # No structured fields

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
async def test_no_structured_queries():
    """Ensure we're not using SQL-like queries."""

    # This should NOT work anymore
    with pytest.raises(AttributeError):
        firestore.collection("events").where("venue.city", "==", "Amsterdam")

    # This is how we search now
    results = await search_contexts("events in Amsterdam")
    assert len(results) > 0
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
async def test_llm_understands_contexts():
    """Test that LLMs can work with our contexts directly."""

    context = """
    Electronic music night at Paradiso Amsterdam on March 15, 2024.
    Features DJ Koze known for eclectic house music. Doors at 22:00.
    Tickets €30 online, €35 at door. Venue is a converted church.
    """

    # LLM should understand without parsing
    response = await llm.complete(
        f"Context: {context}\n\nQuestion: What time does it start?"
    )

    assert "22:00" in response or "10" in response

    # No JSON parsing needed
    assert "json.loads" not in str(llm.complete.__code__)
```

#### 6. Migration Tests

```python
@pytest.mark.asyncio
async def test_structured_to_context_migration():
    """Test migration from structured data to contexts."""

    # Old structured format
    old_data = {
        "event_name": "Techno Night",
        "venue": {"name": "Paradiso", "city": "Amsterdam"},
        "date": "2024-03-15T22:00:00",
        "price": {"amount": 30, "currency": "EUR"}
    }

    # Convert to context
    context = await migrate_to_context(old_data)

    # Should be natural language
    assert "Techno Night" in context
    assert "Paradiso" in context
    assert "Amsterdam" in context
    assert "€30" in context or "30 EUR" in context

    # Should NOT contain JSON structure
    assert "venue_id" not in context
    assert "{" not in context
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

✅ **Context Generation**: Posters → natural language contexts (200+ words)  
✅ **Semantic Search**: Find contexts by meaning (>0.7 relevance score)  
✅ **Duplicate Detection**: Identify similar contexts (>0.85 similarity)  
✅ **Enrichment**: Contexts grow richer over time (+50% content)  
✅ **No JSON**: Zero JSON parsing in main flow  
✅ **Flexibility**: New entity types work without code changes

#### Performance

✅ Context generation < 2s  
✅ Semantic search < 500ms  
✅ Context assembly < 100ms  
✅ Response streaming starts < 1s  
✅ Cache hit rate > 60%

#### Quality

✅ Average context length > 300 words after enrichment  
✅ Search relevance score > 0.75 average  
✅ Context completeness > 0.7 average  
✅ No schema validation errors (because no schema!)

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
