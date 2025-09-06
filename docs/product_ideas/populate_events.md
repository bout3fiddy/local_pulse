# Universal Event Scraper Implementation Guide

## System Overview

This document outlines the implementation of a venue-agnostic event scraping system using Firecrawl and cost-optimized LLM extraction. The system can process any Utrecht venue website and extract structured event data without maintaining site-specific scrapers.

## Architecture

```
Venue URLs → Firecrawl → Markdown → Chunking → LLM Extraction → Deduplication → PostgreSQL
                                         ↓
                                    Local Cache
```

## Core Components

### 1. URL Discovery and Management

Store venue URLs in a simple PostgreSQL table with metadata for scraping control:

```sql
CREATE TABLE venues (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    category TEXT, -- 'music', 'theater', 'gallery', etc.
    scrape_frequency INTEGER DEFAULT 168, -- hours between scrapes
    last_scraped TIMESTAMP,
    last_success TIMESTAMP,
    consecutive_failures INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_venues_next_scrape ON venues(last_scraped, scrape_frequency);
```

### 2. Firecrawl Integration

Configure Firecrawl for optimal event extraction:

```python
# scraper/firecrawl_client.py

class FirecrawlClient:
    def __init__(self, api_key: str):
        self.client = FirecrawlApp(api_key=api_key)
        self.default_params = {
            'formats': ['markdown'],
            'onlyMainContent': True,
            'removeBase64Images': True,  # Reduce token usage
            'waitFor': 2000,  # Wait for JS rendering
            'headers': {
                'Accept-Language': 'nl-NL,nl;q=0.9,en;q=0.8'
            }
        }

    async def scrape_venue(self, url: str) -> dict:
        """
        Scrape a venue URL and return clean markdown.

        Returns:
            {
                'markdown': str,
                'metadata': dict,
                'scraped_at': datetime
            }
        """
        try:
            result = await self.client.scrape_url(
                url,
                params=self.default_params
            )
            return {
                'markdown': result.get('markdown', ''),
                'metadata': result.get('metadata', {}),
                'scraped_at': datetime.utcnow()
            }
        except Exception as e:
            logger.error(f"Firecrawl error for {url}: {e}")
            raise
```

### 3. Cost-Optimized Extraction Pipeline

The key to keeping costs low is intelligent chunking and caching:

```python
# extraction/cost_optimizer.py

class CostOptimizedExtractor:
    def __init__(self, llm_client):
        self.llm = llm_client
        self.chunk_cache = {}  # In-memory cache for session

    def extract_events(self, markdown: str, venue_name: str) -> List[dict]:
        """
        Extract events using the cheapest possible approach.

        Strategy:
        1. Check cache for identical content
        2. Use pattern matching for obvious events
        3. Chunk intelligently to minimize tokens
        4. Use cheapest model (gemini-2.5-flash-lite or claude-haiku)
        """

        # Step 1: Content hash for caching
        content_hash = hashlib.md5(markdown.encode()).hexdigest()
        if content_hash in self.chunk_cache:
            return self.chunk_cache[content_hash]

        # Step 2: Quick pattern extraction (no LLM needed)
        pattern_events = self.extract_with_patterns(markdown)
        if pattern_events and len(pattern_events) > 5:
            # If patterns found enough events, skip LLM
            return pattern_events

        # Step 3: Smart chunking
        chunks = self.intelligent_chunk(markdown)

        # Step 4: LLM extraction on relevant chunks only
        events = []
        for chunk in chunks:
            if self.looks_like_events(chunk):
                extracted = self.llm_extract(chunk, venue_name)
                events.extend(extracted)

        # Cache and return
        self.chunk_cache[content_hash] = events
        return events
```

### 4. Intelligent Chunking Strategy

```python
# extraction/chunker.py

class IntelligentChunker:
    """
    Minimize token usage by identifying event-relevant sections.
    """

    # Keywords that indicate event information
    EVENT_INDICATORS = [
        'agenda', 'programma', 'evenementen', 'events',
        'januari', 'februari', 'maart', 'april', 'mei', 'juni',
        'juli', 'augustus', 'september', 'oktober', 'november', 'december',
        'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
        'maandag', 'dinsdag', 'woensdag', 'donderdag', 'vrijdag', 'zaterdag', 'zondag',
        '€', 'euro', 'gratis', 'free', 'tickets'
    ]

    def chunk_markdown(self, markdown: str, max_chunk_size: int = 2000) -> List[str]:
        """
        Create overlapping chunks focusing on event-likely sections.
        """
        lines = markdown.split('\n')
        chunks = []
        current_chunk = []
        current_size = 0

        for line in lines:
            # Score line relevance
            relevance = self.calculate_relevance(line)

            if relevance > 0.3:  # Likely contains event info
                current_chunk.append(line)
                current_size += len(line)

                if current_size > max_chunk_size:
                    chunks.append('\n'.join(current_chunk))
                    # Overlap for context
                    current_chunk = current_chunk[-5:]
                    current_size = sum(len(l) for l in current_chunk)

        return chunks

    def calculate_relevance(self, text: str) -> float:
        """Score 0-1 for how likely text contains event info."""
        text_lower = text.lower()
        score = 0.0

        # Check for event indicators
        for indicator in self.EVENT_INDICATORS:
            if indicator in text_lower:
                score += 0.2

        # Check for dates
        if re.search(r'\d{1,2}[-/]\d{1,2}', text):
            score += 0.3

        # Check for times
        if re.search(r'\d{1,2}:\d{2}', text):
            score += 0.2

        return min(score, 1.0)
```

### 5. LLM Extraction with Cost Control

```python
# extraction/llm_extractor.py

class LLMExtractor:
    def __init__(self, model: str = "gemini-2.5-flash-lite-0125"):
        self.model = model  # Cheapest model that works
        self.max_tokens_per_request = 500  # Limit output

    def extract_from_chunk(self, chunk: str, venue_name: str) -> List[dict]:
        """
        Extract events using structured output for consistency.
        """
        prompt = self.build_extraction_prompt(chunk, venue_name)

        # Use JSON mode for structured output
        response = openai.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "Extract event information as JSON."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            max_tokens=self.max_tokens_per_request,
            temperature=0.1  # Low temperature for consistency
        )

        return self.parse_response(response)

    def build_extraction_prompt(self, chunk: str, venue_name: str) -> str:
        return f"""Extract ALL events from this {venue_name} webpage section.

Return JSON array with ONLY these fields:
- title: event name
- date: YYYY-MM-DD format
- time: HH:MM format (24hr)
- price: number or null for free

Content:
{chunk[:1500]}  # Limit input tokens

Output JSON array only. Skip past events."""
```

### 6. Pattern-Based Extraction (No LLM Cost)

```python
# extraction/pattern_extractor.py

class PatternExtractor:
    """
    Extract obvious events without LLM to save costs.
    """

    # Common Dutch/English date patterns
    DATE_PATTERNS = [
        r'(\d{1,2})\s+(januari|februari|maart|april|mei|juni|juli|augustus|september|oktober|november|december)',
        r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})',
        r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s+(\d{1,2})',
    ]

    # Price patterns
    PRICE_PATTERNS = [
        r'€\s*(\d+(?:,\d{2})?)',
        r'(\d+(?:,\d{2})?)\s*euro',
        r'gratis|free'
    ]

    def extract(self, text: str) -> List[dict]:
        """
        Extract events using regex patterns.
        Returns partial data that can be enriched later.
        """
        events = []
        lines = text.split('\n')

        for i, line in enumerate(lines):
            event = {}

            # Find dates
            for pattern in self.DATE_PATTERNS:
                if match := re.search(pattern, line, re.IGNORECASE):
                    event['date_raw'] = match.group(0)
                    break

            # Find prices
            for pattern in self.PRICE_PATTERNS:
                if match := re.search(pattern, line, re.IGNORECASE):
                    if 'gratis' in match.group(0).lower() or 'free' in match.group(0).lower():
                        event['price'] = 0
                    else:
                        event['price'] = self.parse_price(match.group(1))
                    break

            # If we found date or price, look for title nearby
            if event:
                # Title is usually within 2 lines of date/price
                context = lines[max(0, i-2):min(len(lines), i+3)]
                event['title'] = self.extract_title(context)
                events.append(event)

        return events
```

### 7. Deduplication and Storage

```python
# storage/deduplicator.py

class EventDeduplicator:
    """
    Prevent duplicate events across scrapes.
    """

    def deduplicate(self, new_events: List[dict], venue_id: str) -> List[dict]:
        """
        Deduplicate using fuzzy matching on title + date.
        """
        unique_events = []

        for event in new_events:
            event_key = self.generate_key(event)

            # Check if similar event exists
            if not self.exists_similar(event_key, venue_id):
                unique_events.append(event)

        return unique_events

    def generate_key(self, event: dict) -> str:
        """
        Generate a fuzzy-matchable key for an event.
        """
        # Normalize title
        title = re.sub(r'[^\w\s]', '', event.get('title', '').lower())
        title_words = sorted(title.split()[:5])  # First 5 words

        # Include date
        date = event.get('date', '')

        return f"{'-'.join(title_words)}_{date}"
```

## Testing Strategy

### Unit Tests

```python
# tests/test_extraction.py

def test_pattern_extraction():
    """Test that common patterns are extracted without LLM."""
    text = "Zaterdag 15 maart - Jazz Night - €15"
    extractor = PatternExtractor()
    events = extractor.extract(text)

    assert len(events) > 0
    assert events[0]['price'] == 15
    assert 'maart' in events[0]['date_raw']

def test_chunking_efficiency():
    """Test that chunker identifies relevant sections."""
    chunker = IntelligentChunker()
    irrelevant = "About us. Contact. Privacy policy." * 100
    relevant = "Events: Monday 20:00 - Concert"

    chunks = chunker.chunk_markdown(irrelevant + relevant)

    # Should focus on relevant section
    assert len(chunks) == 1
    assert 'Concert' in chunks[0]
```

### Integration Tests

```python
# tests/test_integration.py

@pytest.mark.integration
async def test_full_pipeline():
    """Test complete scraping pipeline with mock data."""
    # Mock Firecrawl response
    mock_markdown = load_fixture('venue_markdown.md')

    # Run pipeline
    extractor = CostOptimizedExtractor()
    events = extractor.extract_events(mock_markdown, "Test Venue")

    # Validate
    assert len(events) > 0
    assert all('title' in e for e in events)
    assert all('date' in e for e in events)
```

## Deployment on Railway

### Configuration

```yaml
# railway.toml
[build]
builder = "DOCKERFILE"

[deploy]
numReplicas = 1
startCommand = "python -m uvicorn main:app --host 0.0.0.0 --port $PORT"

[environment]
FIRECRAWL_API_KEY = "${{ secrets.FIRECRAWL_API_KEY }}"
OPENAI_API_KEY = "${{ secrets.OPENAI_API_KEY }}"
DATABASE_URL = "${{ DATABASE_URL }}"
```

### Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Run scraper on schedule
CMD ["python", "-m", "scraper.scheduler"]
```

### Environment Variables

```bash
# Railway environment variables
FIRECRAWL_API_KEY=fc-xxx
OPENAI_API_KEY=sk-xxx
DATABASE_URL=postgresql://...
REDIS_URL=redis://...
SCRAPE_INTERVAL_HOURS=12
MAX_CONCURRENT_SCRAPES=5
LLM_MODEL=gemini-2.5-flash-lite-0125
```

## Maintenance and Operations

### Adding New Venues

Simply insert into the venues table:

```sql
-- Via SQL
INSERT INTO venues (name, url, category, scrape_frequency)
VALUES ('New Venue', 'https://newvenue.nl/agenda', 'music', 168);

-- Via API endpoint
POST /api/venues
{
    "name": "New Venue",
    "url": "https://newvenue.nl/agenda",
    "category": "music"
}
```

### Monitoring

Track key metrics:

```python
# monitoring/metrics.py

class ScraperMetrics:
    """Track costs and performance."""

    def track_extraction(self, venue: str, events_found: int, tokens_used: int):
        # Log to database
        self.db.execute("""
            INSERT INTO scraper_metrics
            (venue, events_found, tokens_used, cost_usd, timestamp)
            VALUES (%s, %s, %s, %s, NOW())
        """, (venue, events_found, tokens_used, self.calculate_cost(tokens_used)))

    def calculate_cost(self, tokens: int) -> float:
        # gemini-2.5-flash-lite pricing
        return (tokens / 1000) * 0.0005  # $0.50 per 1M tokens
```

### Cost Optimization Strategies

1. **Cache aggressively**: Store extracted events for 24 hours
2. **Use patterns first**: Only use LLM for complex cases
3. **Batch similar venues**: Group venues with similar layouts
4. **Skip unchanged content**: Hash comparison before extraction
5. **Use cheapest models**: gemini-2.5-flash-lite or Claude Haiku

### Error Handling

```python
# scraper/error_handler.py

class ResilientScraper:
    def __init__(self):
        self.max_retries = 3
        self.backoff_base = 2

    async def scrape_with_retry(self, venue: dict):
        for attempt in range(self.max_retries):
            try:
                return await self.scrape_venue(venue)
            except FirecrawlError as e:
                if attempt < self.max_retries - 1:
                    wait = self.backoff_base ** attempt
                    await asyncio.sleep(wait)
                else:
                    # Mark venue as failed
                    await self.mark_venue_failed(venue['id'])
                    raise
```

## Performance Targets

- **Scraping speed**: 10-20 venues per minute
- **Extraction accuracy**: >90% for dates, >85% for full events
- **Cost per venue**: <$0.01 average
- **Total monthly cost**: <$50 for 500 venues scraped weekly
- **Uptime**: 99% (Railway handles infrastructure)

## Scaling Considerations

As the system grows:

1. **Implement queue-based processing** for large venue batches
2. **Add Redis caching** for frequently accessed venues
3. **Use webhook triggers** for on-demand scraping
4. **Implement rate limiting** per domain
5. **Add venue-specific hints** for problematic sites

This architecture provides a robust, cost-effective solution for scraping events from any Utrecht venue website without maintaining site-specific code.
