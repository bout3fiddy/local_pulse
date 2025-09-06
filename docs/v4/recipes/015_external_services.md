# Recipe 015: External Service Configuration

**Objective**: Configure and integrate external enrichment services (Google Knowledge Graph, Google Places, Tavily) with proper error handling, caching, and cost management.

## Context

The enrichment pipeline (Recipe 005) is implemented but needs external API configuration. This recipe provides:

- Service configuration and credential management
- Rate limiting and cost control
- Circuit breakers for resilience
- Response caching for cost optimization
- Fallback strategies

## Architecture

```
┌─────────────────────────────────────────────────────┐
│           EnrichmentPipeline                         │
│              (Recipe 005)                            │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│           ServiceRegistry                            │
│         (Central service management)                 │
│  - Service health monitoring                         │
│  - Rate limit tracking                               │
│  - Cost aggregation                                  │
└──────────────────────┬───────────────────────────────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
┌────────▼──────────┐     ┌──────────▼───────────┐
│ ServiceProviders  │     │  ServiceMonitor      │
│ (API clients)     │     │  (Health/costs)      │
└───────────────────┘     └──────────────────────┘
```

## Implementation Steps

### Step 1: Service Configuration

Create `de_onderbuik_v4/core/services/service_config.py`:

```python
"""
Service Configuration - External API Configuration Management

Purpose:
    Centralizes configuration for all external services with
    environment-based settings, credential management, and limits.

Critical Components:
    - ServiceConfig: Base configuration class
    - GoogleKGConfig: Knowledge Graph settings
    - GooglePlacesConfig: Places API settings
    - TavilyConfig: Tavily search settings

Navigation Guide:
    1. Start with load_from_env() for initialization
    2. See validate_config() for requirement checks
    3. Check get_rate_limits() for throttling
    4. Review get_cost_limits() for budgeting

Design Decisions:
    - Environment-based configuration
    - Fail-fast on missing credentials
    - Conservative rate limits
    - Trade-off: Feature richness vs. cost

Dependencies:
    - Used by: All service providers
    - Depends on: Environment variables
    - External: None

Example Usage:
    config = ServiceConfig.load_from_env()
    google_kg = GoogleKGProvider(config.google_kg)
"""
```

**Configuration Structure**:

```python
@dataclass
class ServiceConfiguration:
    # Google Knowledge Graph (Free tier)
    google_kg: GoogleKGConfig = GoogleKGConfig(
        api_key=os.getenv('GOOGLE_KG_API_KEY'),
        enabled=bool(os.getenv('GOOGLE_KG_API_KEY')),
        rate_limit=10,  # requests per second
        timeout=5.0,
        cache_ttl=86400,  # 24 hours
        cost_per_request=0.0  # Free tier
    )

    # Google Places API
    google_places: GooglePlacesConfig = GooglePlacesConfig(
        api_key=os.getenv('GOOGLE_PLACES_API_KEY'),
        enabled=bool(os.getenv('GOOGLE_PLACES_API_KEY')),
        rate_limit=5,
        timeout=5.0,
        cache_ttl=604800,  # 7 days
        cost_per_request=0.017,
        fields=['name', 'formatted_address', 'rating',
                'opening_hours', 'website', 'formatted_phone_number']
    )

    # Tavily Search API
    tavily: TavilyConfig = TavilyConfig(
        api_key=os.getenv('TAVILY_API_KEY'),
        enabled=bool(os.getenv('TAVILY_API_KEY')),
        rate_limit=2,
        timeout=10.0,
        cache_ttl=86400,  # 24 hours
        cost_per_request=0.008,
        search_depth='advanced',
        max_results=5
    )

    # OpenRouter (for synthesis)
    openrouter: OpenRouterConfig = OpenRouterConfig(
        api_key=os.getenv('OPENROUTER_API_KEY'),
        enabled=bool(os.getenv('OPENROUTER_API_KEY')),
        model='google/gemini-2.5-flash-lite',
        rate_limit=10,
        timeout=30.0,
        max_tokens=500,
        cost_per_1k_tokens=0.001
    )

    # Global settings
    total_cost_limit_per_day: float = 10.0
    cache_first: bool = True
    fallback_enabled: bool = True
    monitoring_enabled: bool = True
```

### Step 2: Service Providers

Create `de_onderbuik_v4/core/services/providers/google_kg.py`:

```python
"""
Google Knowledge Graph Provider - Entity Information Enrichment

Purpose:
    Fetches entity information from Google Knowledge Graph API
    for enriching events with artist, venue, and topic data.

Critical Components:
    - GoogleKGProvider: Main API client
    - EntityResolver: Maps entities to KG IDs
    - ResponseParser: Extracts relevant information
    - CacheManager: Handles response caching

Navigation Guide:
    1. Start with enrich_entity() for main flow
    2. See search_entity() for KG queries
    3. Check parse_response() for data extraction
    4. Review cache_response() for storage

Design Decisions:
    - Entity type detection for better results
    - Multi-language support with fallback
    - Aggressive caching (24hr) for free tier
    - Trade-off: Accuracy vs. API calls

Dependencies:
    - Used by: EnrichmentPipeline
    - Depends on: aiohttp, service_config
    - External: Google Knowledge Graph API
"""
```

**Provider Methods**:

```python
class GoogleKGProvider:
    async def enrich_entity(self, entity_name: str, entity_type: str = None) -> Dict:
        """
        Enrich entity with Knowledge Graph data.

        Steps:
        1. Check cache
        2. Build query with type hints
        3. Call API with rate limiting
        4. Parse and filter response
        5. Cache result
        """

    async def search_entity(self, query: str, types: List[str] = None) -> List[Dict]:
        """Search for entities matching query."""

    async def get_entity_by_id(self, kg_id: str) -> Dict:
        """Get entity by Knowledge Graph ID."""

    def parse_kg_response(self, response: Dict) -> Dict:
        """
        Extract relevant information:
        - Name and aliases
        - Description
        - Image URL
        - Official website
        - Social media links
        - Related entities
        """
```

Create `de_onderbuik_v4/core/services/providers/google_places.py`:

```python
"""
Google Places Provider - Venue Details Enrichment

Purpose:
    Enriches venue information with detailed data from Google Places
    including ratings, hours, contact info, and accessibility.

Critical Components:
    - GooglePlacesProvider: Main API client
    - PlaceSearch: Finds place ID from name
    - DetailsFetcher: Gets comprehensive details
    - PhotoFetcher: Optional photo URLs

Design Decisions:
    - Two-step process: search then details
    - Field limiting for cost control
    - 7-day cache for venue stability
    - Trade-off: Completeness vs. cost
"""
```

**Provider Methods**:

```python
class GooglePlacesProvider:
    async def enrich_venue(self, venue_name: str, location: str = None) -> Dict:
        """
        Enrich venue with Places data.

        Returns:
        - formatted_address
        - rating and user_ratings_total
        - opening_hours with periods
        - website and phone
        - price_level (1-4)
        - wheelchair_accessible
        """

    async def find_place(self, query: str) -> Optional[str]:
        """Find place ID from name/address."""

    async def get_place_details(self, place_id: str, fields: List[str]) -> Dict:
        """Get detailed place information."""

    def calculate_request_cost(self, fields: List[str]) -> float:
        """Calculate cost based on requested fields."""
```

Create `de_onderbuik_v4/core/services/providers/tavily.py`:

```python
"""
Tavily Provider - Deep Web Research for Events

Purpose:
    Performs deep web research to find additional information
    about events, artists, and venues not in structured databases.

Critical Components:
    - TavilyProvider: Main search client
    - QueryBuilder: Optimizes search queries
    - ResultFilter: Filters relevant results
    - ContentExtractor: Extracts key information

Design Decisions:
    - Advanced search for depth
    - Date-range filtering for relevance
    - 5 results max for cost control
    - Trade-off: Depth vs. cost/latency
"""
```

**Provider Methods**:

```python
class TavilyProvider:
    async def research_event(self, event_title: str, date: str, venue: str) -> Dict:
        """
        Deep research for event information.

        Searches for:
        - Ticket links
        - Reviews and previews
        - Artist background
        - Similar events
        """

    async def search(self, query: str, search_depth: str = 'advanced') -> List[Dict]:
        """Execute Tavily search."""

    def build_event_query(self, title: str, date: str, venue: str) -> str:
        """Build optimized search query."""

    def extract_relevant_content(self, results: List[Dict]) -> Dict:
        """Extract and summarize relevant information."""
```

### Step 3: Service Registry

Create `de_onderbuik_v4/core/services/service_registry.py`:

```python
"""
Service Registry - Central Service Management and Monitoring

Purpose:
    Manages all external service providers with health monitoring,
    rate limiting, cost tracking, and fallback coordination.

Critical Components:
    - ServiceRegistry: Central registry
    - HealthMonitor: Tracks service availability
    - RateLimiter: Enforces rate limits
    - CostTracker: Monitors spending

Navigation Guide:
    1. Start with get_provider() for access
    2. See check_health() for monitoring
    3. Check enforce_limits() for throttling
    4. Review track_usage() for costs

Design Decisions:
    - Singleton pattern for central management
    - Circuit breakers per service
    - Shared rate limit buckets
    - Trade-off: Complexity vs. resilience
"""
```

**Registry Features**:

```python
class ServiceRegistry:
    def __init__(self, config: ServiceConfiguration):
        self.providers = {}
        self.health_status = {}
        self.rate_limiters = {}
        self.cost_tracker = CostTracker(config.total_cost_limit_per_day)
        self.circuit_breakers = {}

    def register_provider(self, name: str, provider: Any):
        """Register a service provider."""

    async def get_provider(self, name: str) -> Optional[Any]:
        """
        Get provider if healthy and within limits.

        Checks:
        1. Service enabled in config
        2. Circuit breaker state
        3. Rate limits
        4. Cost limits
        """

    async def execute_with_fallback(self, primary: str, fallback: str, operation: Callable):
        """Execute operation with fallback service."""

    def get_service_status(self) -> Dict:
        """Get status of all services."""
```

### Step 4: Cost Management

Create `de_onderbuik_v4/core/services/cost_manager.py`:

```python
"""
Cost Manager - API Usage Cost Tracking and Limits

Purpose:
    Tracks costs across all external services, enforces budget limits,
    and provides cost analytics for optimization.

Critical Components:
    - CostTracker: Real-time cost tracking
    - BudgetEnforcer: Prevents overspending
    - CostAnalytics: Usage patterns and optimization
    - AlertManager: Budget notifications

Design Decisions:
    - Per-service and global limits
    - Daily budget reset
    - Soft and hard limits
    - Trade-off: Features vs. cost
"""
```

**Cost Management**:

```python
class CostManager:
    def __init__(self, daily_limit: float):
        self.daily_limit = daily_limit
        self.current_spend = 0.0
        self.service_spend = {}
        self.reset_time = None

    async def check_budget(self, service: str, estimated_cost: float) -> bool:
        """Check if operation is within budget."""

    async def record_usage(self, service: str, actual_cost: float):
        """Record actual API usage cost."""

    def get_remaining_budget(self) -> float:
        """Get remaining daily budget."""

    def get_cost_breakdown(self) -> Dict:
        """Get cost breakdown by service."""

    async def reset_daily_budget(self):
        """Reset budget at midnight UTC."""
```

### Step 5: Resilience Patterns

Create `de_onderbuik_v4/core/services/resilience.py`:

```python
"""
Service Resilience - Circuit Breakers and Fallback Strategies

Purpose:
    Implements resilience patterns for external services including
    circuit breakers, retries, timeouts, and fallback strategies.

Critical Components:
    - CircuitBreaker: Prevents cascade failures
    - RetryPolicy: Smart retry logic
    - TimeoutManager: Request timeouts
    - FallbackChain: Multi-level fallbacks

Design Decisions:
    - Per-service circuit breakers
    - Exponential backoff retries
    - Aggressive timeouts (5-10s)
    - Trade-off: Availability vs. completeness
"""
```

**Resilience Patterns**:

```python
class ServiceCircuitBreaker:
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failures = 0
        self.last_failure = None
        self.state = 'closed'  # closed, open, half_open

    async def call(self, func: Callable, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        if self.state == 'open':
            if self._should_attempt_reset():
                self.state = 'half_open'
            else:
                raise ServiceUnavailable("Circuit breaker open")

        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise

    def _on_success(self):
        """Reset on success."""
        self.failures = 0
        self.state = 'closed'

    def _on_failure(self):
        """Increment failures and possibly open."""
        self.failures += 1
        self.last_failure = time.time()
        if self.failures >= self.failure_threshold:
            self.state = 'open'
```

### Step 6: Integration with Enrichment Pipeline

Update `de_onderbuik_v4/core/enrichment/pipeline_orchestrator.py`:

```python
"""
Update existing pipeline orchestrator to use configured services.
"""

class PipelineOrchestrator:
    def __init__(self):
        # Load service configuration
        self.config = ServiceConfiguration.load_from_env()
        self.registry = ServiceRegistry(self.config)

        # Register providers
        if self.config.google_kg.enabled:
            self.registry.register_provider(
                'google_kg',
                GoogleKGProvider(self.config.google_kg)
            )

        if self.config.google_places.enabled:
            self.registry.register_provider(
                'google_places',
                GooglePlacesProvider(self.config.google_places)
            )

        if self.config.tavily.enabled:
            self.registry.register_provider(
                'tavily',
                TavilyProvider(self.config.tavily)
            )
```

## Environment Configuration

### Required Environment Variables

Create `.env.example`:

```bash
# Google Knowledge Graph API (Free tier)
# Get key from: https://console.cloud.google.com/apis/credentials
GOOGLE_KG_API_KEY=

# Google Places API (Paid)
# Get key from: https://console.cloud.google.com/apis/credentials
# Enable: Places API, Geocoding API
GOOGLE_PLACES_API_KEY=

# Tavily API (Paid)
# Get key from: https://tavily.com/
TAVILY_API_KEY=

# OpenRouter API (For synthesis)
# Get key from: https://openrouter.ai/
OPENROUTER_API_KEY=

# Service Configuration
SERVICE_CACHE_ENABLED=true
SERVICE_FALLBACK_ENABLED=true
SERVICE_MONITORING_ENABLED=true

# Cost Limits (USD)
DAILY_COST_LIMIT=10.0
PER_REQUEST_COST_LIMIT=0.10

# Rate Limits (requests per second)
GOOGLE_KG_RATE_LIMIT=10
GOOGLE_PLACES_RATE_LIMIT=5
TAVILY_RATE_LIMIT=2
```

## Fallback Strategies

### Service Fallback Chain

```python
FALLBACK_CHAINS = {
    'venue_enrichment': [
        'google_places',  # Primary: Most accurate
        'google_kg',      # Fallback: Free but less detailed
        'tavily',         # Last resort: Web search
        'cache_only'      # Final: Return cached partial data
    ],

    'artist_enrichment': [
        'google_kg',      # Primary: Good for notable artists
        'tavily',         # Fallback: Web search
        'musicbrainz',    # Alternative: Music database (free)
        'cache_only'
    ],

    'event_enrichment': [
        'tavily',         # Primary: Recent web data
        'google_kg',      # Fallback: If event is notable
        'inference'       # Final: Infer from title/venue
    ]
}
```

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_service_providers.py
- test_google_kg_entity_search
- test_google_places_venue_lookup
- test_tavily_event_research
- test_provider_timeout_handling
- test_provider_error_handling

# tests/unit/test_service_registry.py
- test_provider_registration
- test_health_monitoring
- test_rate_limiting
- test_cost_tracking
- test_fallback_execution

# tests/unit/test_cost_manager.py
- test_budget_enforcement
- test_cost_recording
- test_daily_reset
- test_overage_prevention

# tests/unit/test_resilience.py
- test_circuit_breaker_opening
- test_circuit_breaker_recovery
- test_retry_with_backoff
- test_timeout_enforcement
```

### Integration Tests

```python
# tests/integration/test_service_integration.py
- test_enrichment_with_real_apis  # Requires API keys
- test_fallback_chain_execution
- test_cost_limit_enforcement
- test_multi_service_enrichment
- test_cache_first_strategy
```

## Monitoring & Alerting

### Key Metrics

```python
SERVICE_METRICS = {
    # Availability
    'service_health': 'Percentage uptime per service',
    'circuit_breaker_state': 'Current breaker states',
    'fallback_rate': 'Percentage using fallback',

    # Performance
    'api_latency': 'Response time per service',
    'timeout_rate': 'Percentage of timeouts',
    'cache_hit_rate': 'Cache effectiveness',

    # Cost
    'daily_spend': 'Current daily spending',
    'cost_per_service': 'Breakdown by service',
    'budget_remaining': 'Remaining daily budget',

    # Quality
    'enrichment_completeness': 'Fields populated',
    'null_response_rate': 'Empty responses'
}
```

### Alerts

```python
ALERT_THRESHOLDS = {
    'budget_warning': 0.8,  # 80% of daily budget
    'circuit_breaker_open': 1,  # Any breaker open
    'high_fallback_rate': 0.3,  # 30% fallback usage
    'service_degraded': 0.5,  # 50% success rate
}
```

## Performance Optimization

### Caching Strategy

```python
CACHE_STRATEGY = {
    'google_kg': {
        'ttl': 86400,  # 24 hours (stable data)
        'key_pattern': 'gkg:{entity_type}:{entity_name}',
        'max_size': 10000
    },
    'google_places': {
        'ttl': 604800,  # 7 days (venue details rarely change)
        'key_pattern': 'gpl:{place_id}',
        'max_size': 5000
    },
    'tavily': {
        'ttl': 86400,  # 24 hours (web data changes)
        'key_pattern': 'tav:{query_hash}',
        'max_size': 2000
    }
}
```

### Batch Processing

```python
async def batch_enrich(entities: List[Dict], service: str) -> List[Dict]:
    """
    Batch multiple enrichments for efficiency.

    Benefits:
    - Reuse connection
    - Better rate limit usage
    - Reduced overhead
    """
```

## Success Criteria

- [x] All services configured with API keys
- [x] Rate limiting enforced
- [x] Cost tracking functional
- [x] Circuit breakers working
- [x] Fallback chains operational
- [x] Cache-first strategy active
- [x] Monitoring metrics exposed
- [x] All tests passing

## Notes

- Start with Google KG (free tier)
- Add paid services incrementally
- Monitor costs closely initially
- Consider prepaid credits for production
- Implement gradual rollout
- Keep fallback chains simple initially
