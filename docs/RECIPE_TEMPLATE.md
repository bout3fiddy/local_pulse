# Recipe [XXX]: [Component/Feature Name]

**Objective**: [One sentence describing what this recipe implements and why it's needed]

## Context

[2-3 paragraphs explaining:]

- What problem this recipe solves
- What existing components it builds upon or integrates with
- Any prerequisites or dependencies on other recipes

This recipe provides:

- [Key capability 1]
- [Key capability 2]
- [Key capability 3]
- [Key capability 4]

## Architecture

```
[ASCII art diagram showing the component architecture]
[Include data flow, component relationships, and integration points]

Example format:
┌─────────────────────────────────────────────────────┐
│           [Main Component Name]                      │
│              ([Brief Description])                   │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│           [Sub Component]                            │
│         ([What it does])                             │
│  - [Feature 1]                                       │
│  - [Feature 2]                                       │
│  - [Feature 3]                                       │
└──────────────────────┬───────────────────────────────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
┌────────▼──────────┐     ┌──────────▼───────────┐
│ [Component A]     │     │  [Component B]       │
│ ([Purpose])       │     │  ([Purpose])         │
└───────────────────┘     └──────────────────────┘
```

## Implementation Steps

### Step 1: [Primary Component/Contract]

Create `de_onderbuik_v4/core/[module]/[filename].py`:

```python
"""
[Component Name] - [One-Line Purpose]

Purpose:
    [2-3 lines explaining what this component does and why it exists]

Critical Components:
    - [Main class/function 1]: [What it does]
    - [Main class/function 2]: [What it does]
    - [Main class/function 3]: [What it does]
    - [Main class/function 4]: [What it does]

Navigation Guide:
    1. Start with [main entry point] for [purpose]
    2. See [secondary function] for [purpose]
    3. Check [validation method] for [purpose]
    4. Review [helper function] for [purpose]

Design Decisions:
    - [Key decision 1 and rationale]
    - [Key decision 2 and rationale]
    - [Performance vs. feature trade-off]
    - Trade-off: [What was prioritized] vs. [what was sacrificed]

Dependencies:
    - Used by: [Components that use this]
    - Depends on: [What this needs]
    - External: [External services if any]

Example Usage:
    [component] = [ComponentClass]([params])
    result = await [component].[method]([args])
    # Brief comment on what this returns
"""
```

**[Component Type] Structure**:

```python
from typing import [Appropriate types]
import [necessary imports]

@dataclass
class [ConfigurationClass]:
    """[Brief description of configuration]"""
    [field_1]: [type] = [default_value]  # [What this controls]
    [field_2]: [type] = [default_value]  # [What this controls]
    [field_3]: [type] = [default_value]  # [What this controls]

    def validate(self) -> None:
        """Validate configuration values."""
        # Validation logic
        pass
```

### Step 2: [Core Implementation Component]

Create `de_onderbuik_v4/core/[module]/[implementation].py`:

```python
"""
[Implementation Name] - [Core Functionality Description]

Purpose:
    [Detailed explanation of this component's role in the system]

Critical Components:
    - [MainClass]: [Primary responsibility]
    - [HelperClass]: [Support functionality]
    - [UtilityFunction]: [Specific task]
    - [ValidatorClass]: [Data validation]

Navigation Guide:
    1. Start with [main method] for main flow
    2. See [processing method] for [specific logic]
    3. Check [error handler] for [failure cases]
    4. Review [cache logic] for [optimization]

Design Decisions:
    - [Architectural pattern used and why]
    - [Performance optimization approach]
    - [Error handling strategy]
    - Trade-off: [Speed vs. accuracy/completeness/cost]

Dependencies:
    - Used by: [Upstream components]
    - Depends on: [Required services/modules]
    - External: [Third-party dependencies if any]
"""
```

**[Implementation Pattern]**:

```python
class [MainImplementationClass]:
    """
    [Brief description of class purpose]

    [Additional context about usage patterns]
    """

    def __init__(self, [dependencies]):
        """
        Initialize [component] with [configuration/dependencies].

        @param [param1]: [Description]
        @type [param1]: [Type]
        @param [param2]: [Description]
        @type [param2]: [Type]
        """
        self.[dependency] = [dependency]
        self.[state] = [initial_state]

    async def [main_method](self, [parameters]) -> [ReturnType]:
        """
        [Main functionality description]

        Steps:
        1. [First major step]
        2. [Second major step]
        3. [Third major step]
        4. [Final step]

        @param [param]: [Description]
        @type [param]: [Type]
        @return: [What this returns]
        @rtype: [ReturnType]
        @raises: [ExceptionType] if [condition]
        """
        # Implementation with comments explaining key logic
        pass

    async def [helper_method](self, [parameters]) -> [ReturnType]:
        """[Helper method description]"""
        pass

    def [validation_method](self, [data]) -> bool:
        """
        Validate [data type] for [purpose].

        [Explanation of validation rules]
        """
        pass
```

### Step 3: [Integration/Orchestration Layer]

Create `de_onderbuik_v4/core/[module]/[orchestrator].py`:

```python
"""
[Orchestrator Name] - [Coordination Responsibility]

Purpose:
    [How this ties components together]

Critical Components:
    - [OrchestratorClass]: [Main coordination]
    - [StateManager]: [State handling]
    - [ErrorHandler]: [Failure management]
    - [MetricsCollector]: [Performance tracking]

Design Decisions:
    - [Pattern choice (e.g., pub/sub, chain of responsibility)]
    - [State management approach]
    - [Concurrency strategy]
    - Trade-off: [Complexity vs. flexibility/performance]
"""
```

**Orchestration Pattern**:

```python
class [OrchestrationClass]:
    def __init__(self):
        # Initialize components
        self.[component_1] = [Component1]()
        self.[component_2] = [Component2]()
        self.[registry] = [ComponentRegistry]()

        # Register components
        self._register_components()

    def _register_components(self):
        """Register all components with appropriate configuration."""
        # Registration logic
        pass

    async def [orchestrate_operation](self, [input]) -> [Output]:
        """
        Orchestrate [operation type] across components.

        Flow:
        1. [Preparation step]
        2. [Processing step]
        3. [Aggregation step]
        4. [Finalization step]
        """
        # Orchestration logic
        pass
```

### Step 4: [Supporting Services/Utilities]

Create `de_onderbuik_v4/core/[module]/[support].py`:

```python
"""
[Support Component] - [Utility Purpose]

Purpose:
    [What supporting functionality this provides]

Critical Components:
    - [UtilityClass]: [Utility purpose]
    - [HelperFunction]: [Helper purpose]
    - [Validator]: [Validation purpose]
    - [Formatter]: [Formatting purpose]

Design Decisions:
    - [Utility design pattern]
    - [Performance considerations]
    - [Reusability approach]
    - Trade-off: [Generality vs. optimization]
"""
```

**Utility Patterns**:

```python
class [UtilityClass]:
    """[Utility description and usage]"""

    @staticmethod
    def [utility_method]([params]) -> [ReturnType]:
        """
        [Utility method purpose]

        [Details about algorithm or approach]
        """
        # Implementation
        pass

    @classmethod
    def [factory_method](cls, [params]) -> '[UtilityClass]':
        """Create [utility] with [specific configuration]."""
        # Factory logic
        pass

def [helper_function]([params]) -> [ReturnType]:
    """
    [Standalone helper function purpose]

    [When to use this vs. class method]
    """
    # Implementation
    pass
```

### Step 5: [API/Route Integration] (if applicable)

Update `de_onderbuik_v4/api/routes/[endpoint].py`:

```python
"""
Update existing [endpoint] to integrate [new component].
"""

from [new_module] import [NewComponent]

class [UpdatedEndpoint]:
    def __init__(self):
        # Add new component initialization
        self.[new_component] = [NewComponent]()

    async def [updated_handler](self, request: Request) -> Response:
        """
        Updated handler incorporating [new functionality].

        Changes:
        - [Change 1]
        - [Change 2]
        - [Change 3]
        """
        # Updated implementation
        pass
```

### Step 6: [Error Handling & Resilience]

Create `de_onderbuik_v4/core/[module]/[resilience].py`:

```python
"""
[Resilience Component] - [Error Handling Strategy]

Purpose:
    [How this component handles failures and ensures reliability]

Critical Components:
    - [CircuitBreaker]: [Failure prevention]
    - [RetryPolicy]: [Recovery strategy]
    - [FallbackHandler]: [Degradation approach]
    - [ErrorClassifier]: [Error categorization]

Design Decisions:
    - [Resilience pattern choice]
    - [Timeout strategy]
    - [Retry approach]
    - Trade-off: [Availability vs. consistency/correctness]
"""
```

**Resilience Patterns**:

```python
class [ResilienceHandler]:
    """
    Implements resilience patterns for [component type].

    Patterns implemented:
    - [Pattern 1]: [Purpose]
    - [Pattern 2]: [Purpose]
    - [Pattern 3]: [Purpose]
    """

    async def [execute_with_resilience](self, func: Callable, *args, **kwargs):
        """
        Execute function with resilience patterns applied.

        Applies:
        1. [First protection]
        2. [Second protection]
        3. [Third protection]
        """
        # Resilience implementation
        pass
```

## Configuration Requirements

### Environment Variables

Create or update `.env.example`:

```bash
# [Configuration Category 1]
# [Description of what these control]
[ENV_VAR_1]=[example_value]  # [What this configures]
[ENV_VAR_2]=[example_value]  # [What this configures]

# [Configuration Category 2]
# [Description of what these control]
[ENV_VAR_3]=[example_value]  # [What this configures]
[ENV_VAR_4]=[example_value]  # [What this configures]

# [Performance/Limit Configuration]
[LIMIT_VAR]=[default_value]  # [Unit and purpose]
[TIMEOUT_VAR]=[default_value]  # [Unit and purpose]

# [Feature Flags]
[FEATURE_FLAG_1]=[true/false]  # [What this enables/disables]
[FEATURE_FLAG_2]=[true/false]  # [What this enables/disables]
```

### Configuration Objects

```python
# Example configuration structure
[CONFIG_DICT] = {
    '[category_1]': {
        '[setting_1]': [value],  # [Purpose]
        '[setting_2]': [value],  # [Purpose]
        '[setting_3]': [value]   # [Purpose]
    },
    '[category_2]': {
        '[setting_1]': [value],  # [Purpose]
        '[setting_2]': [value]   # [Purpose]
    }
}
```

## Integration Patterns

### [Pattern Type 1] (e.g., Fallback Chains)

```python
[PATTERN_DEFINITION] = {
    '[scenario_1]': [
        '[primary_approach]',     # [When/why primary]
        '[secondary_approach]',   # [When/why fallback]
        '[tertiary_approach]',    # [Last resort]
        '[final_fallback]'        # [Graceful degradation]
    ],

    '[scenario_2]': [
        '[approach_1]',           # [Primary reason]
        '[approach_2]',           # [Fallback reason]
        '[approach_3]'            # [Final option]
    ]
}
```

### [Pattern Type 2] (e.g., Processing Strategies)

```python
[STRATEGIES] = {
    '[strategy_1]': {
        'handler': [HandlerClass1],
        'cost': [cost_value],
        'latency': [latency_ms],
        'when_to_use': "[Conditions for this strategy]"
    },
    '[strategy_2]': {
        'handler': [HandlerClass2],
        'cost': [cost_value],
        'latency': [latency_ms],
        'when_to_use': "[Conditions for this strategy]"
    }
}
```

## Testing Requirements

### Unit Tests

```python
# tests/unit/[module]/test_[component].py

Test Coverage Requirements:
- [Component 1] Tests:
  - test_[happy_path_scenario]
  - test_[edge_case_1]
  - test_[edge_case_2]
  - test_[error_condition_1]
  - test_[error_condition_2]

- [Component 2] Tests:
  - test_[initialization]
  - test_[main_functionality]
  - test_[validation_logic]
  - test_[error_handling]
  - test_[performance_boundary]

- [Component 3] Tests:
  - test_[integration_point_1]
  - test_[integration_point_2]
  - test_[fallback_behavior]
  - test_[timeout_handling]
  - test_[concurrent_operations]
```

### Integration Tests

```python
# tests/integration/test_[feature]_integration.py

Integration Test Scenarios:
- test_[end_to_end_flow]         # Complete happy path
- test_[component_interaction]    # How components work together
- test_[error_propagation]       # Error handling across components
- test_[performance_scenario]    # Load and latency testing
- test_[fallback_execution]      # Resilience verification
- test_[state_consistency]       # Data consistency checks
```

### Performance Tests

```python
# tests/performance/test_[component]_performance.py

Performance Benchmarks:
- test_[operation]_latency       # Must complete in <[X]ms
- test_[operation]_throughput    # Must handle [X] ops/sec
- test_[memory_usage]            # Must stay under [X]MB
- test_[concurrent_operations]   # Must handle [X] concurrent requests
```

## Monitoring & Observability

### Key Metrics

```python
[COMPONENT]_METRICS = {
    # Availability Metrics
    '[component]_health': '[Description of what this measures]',
    '[component]_uptime': '[Percentage or time measure]',
    '[failure]_rate': '[What failures are tracked]',

    # Performance Metrics
    '[operation]_latency': '[What timing is measured]',
    '[operation]_throughput': '[Operations per time unit]',
    '[cache]_hit_rate': '[Cache effectiveness measure]',

    # Business Metrics
    '[usage]_count': '[What usage is tracked]',
    '[cost]_per_operation': '[Cost tracking approach]',
    '[success]_rate': '[Success criteria]',

    # Quality Metrics
    '[data]_completeness': '[What completeness means]',
    '[accuracy]_score': '[How accuracy is measured]'
}
```

### Alert Thresholds

```python
ALERT_RULES = {
    '[metric]_warning': [threshold_value],   # [When to warn]
    '[metric]_critical': [threshold_value],  # [When to page]
    '[metric]_degraded': [threshold_value],  # [When degraded]
    '[metric]_recovery': [threshold_value]   # [When recovered]
}
```

### Logging Strategy

```python
# Structured logging examples
logger.info(
    "[Operation] started",
    extra={
        "operation": "[operation_name]",
        "input_size": [size],
        "user_id": [user_id],
        "correlation_id": [correlation_id]
    }
)

logger.error(
    "[Operation] failed",
    extra={
        "operation": "[operation_name]",
        "error_type": type(e).__name__,
        "error_message": str(e),
        "retry_count": [count],
        "fallback_used": [True/False]
    }
)
```

## Performance Optimization

### Optimization Strategies

```python
# Strategy 1: [Caching Approach]
[CACHE_CONFIG] = {
    '[cache_level_1]': {
        'ttl': [seconds],           # [Why this TTL]
        'max_size': [entries],      # [Size reasoning]
        'eviction': '[strategy]'    # [LRU/LFU/FIFO]
    },
    '[cache_level_2]': {
        'ttl': [seconds],           # [Why this TTL]
        'max_size': [entries],      # [Size reasoning]
        'eviction': '[strategy]'    # [LRU/LFU/FIFO]
    }
}

# Strategy 2: [Batching Approach]
async def [batch_operation](items: List[Item]) -> List[Result]:
    """
    Process items in batches for efficiency.

    Benefits:
    - [Benefit 1: e.g., Reduced API calls]
    - [Benefit 2: e.g., Better throughput]
    - [Benefit 3: e.g., Lower latency]
    """
    # Batching implementation
    pass

# Strategy 3: [Parallel Processing]
async def [parallel_operation](tasks: List[Task]) -> List[Result]:
    """
    Execute tasks in parallel with controlled concurrency.

    Concurrency limit: [X] (reason for limit)
    """
    # Parallel execution implementation
    pass
```

### Resource Management

```python
# Connection pooling
[CONNECTION_POOL_CONFIG] = {
    'min_connections': [number],    # [Minimum pool size]
    'max_connections': [number],    # [Maximum pool size]
    'connection_timeout': [seconds], # [Timeout reasoning]
    'idle_timeout': [seconds]       # [When to close idle]
}

# Memory management
[MEMORY_LIMITS] = {
    '[component]_cache': '[size]MB',     # [Why this limit]
    '[component]_buffer': '[size]MB',    # [Buffer purpose]
    '[component]_queue': '[max_items]'   # [Queue limit reasoning]
}
```

## Success Criteria

**Implementation Checklist:**

- [ ] All components implemented according to specifications
- [ ] File headers follow documentation standards
- [ ] All files under 300 lines (excluding docs/tests)
- [ ] Comprehensive error handling in place
- [ ] Circuit breakers configured for external dependencies
- [ ] Caching strategy implemented
- [ ] All configuration externalized to environment
- [ ] Monitoring metrics exposed
- [ ] Structured logging throughout

**Testing Checklist:**

- [ ] Unit test coverage >90%
- [ ] Integration tests passing
- [ ] Performance benchmarks met
- [ ] Error scenarios tested
- [ ] Concurrent operations verified
- [ ] Memory usage within limits

**Documentation Checklist:**

- [ ] All files have complete headers
- [ ] Design decisions documented
- [ ] Trade-offs explicitly stated
- [ ] Usage examples provided
- [ ] Configuration documented
- [ ] Monitoring strategy defined

**Integration Checklist:**

- [ ] Integrated with existing components
- [ ] API endpoints updated (if applicable)
- [ ] Background jobs configured (if applicable)
- [ ] Database migrations complete (if applicable)
- [ ] Feature flags configured (if applicable)

## Notes

**Implementation Guidance:**

- [Key implementation consideration 1]
- [Key implementation consideration 2]
- [Key implementation consideration 3]
- [Potential gotcha or complexity to watch for]
- [Recommendation for phased rollout if applicable]

**Performance Considerations:**

- [Expected performance characteristic 1]
- [Expected performance characteristic 2]
- [Scaling consideration]
- [Resource usage expectation]

**Future Enhancements:**

- [Potential future improvement 1]
- [Potential future improvement 2]
- [Known limitation that could be addressed later]

---

**Recipe Metadata:**

- **Complexity**: [Low/Medium/High]
- **Estimated Implementation Time**: [X days/weeks]
- **Dependencies**: [List of other recipes that must be completed first]
- **Impact**: [What this enables in the system]
- **Priority**: [P0/P1/P2]

---

_Template Version: 1.0_
_Last Updated: [Date]_
_Next Review: [After X implementations]_
