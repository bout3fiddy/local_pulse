# Claude Code Guidelines for Local Pulse

This file defines the coding standards Claude must enforce when reviewing code or making changes.

## Critical Rules (MUST enforce - block PRs for violations)

### 1. No Code Bloat

**Detect and flag:**
- Functions longer than 50 lines
- Files with multiple unrelated responsibilities
- Deep nesting (>3 levels of indentation)
- God classes/modules that handle too many concerns
- Unused imports, variables, or dead code
- Overly complex conditionals that could be simplified
- Redundant null checks or defensive code for impossible scenarios

### 2. DRY Principle (Don't Repeat Yourself)

**Flag any:**
- Duplicated validation logic across functions
- Copy-pasted code blocks with minor variations
- Similar error handling patterns not abstracted into utilities
- Repeated API call patterns without a shared utility function

**Require:**
- Extract common logic into reusable functions
- Use shared utilities for repeated patterns
- Abstract validation into dedicated validator functions

### 3. SOLID Principles

**Single Responsibility (SRP):**
- Each function/class should do ONE thing
- Flag classes with multiple unrelated methods

**Open/Closed (OCP):**
- Code should be extendable without modification
- Flag if/elif chains that require modification to add new types
- Recommend using polymorphism or strategy pattern

**Liskov Substitution (LSP):**
- Subtypes must be substitutable for base types
- Flag methods that raise NotImplementedError in subclasses

**Interface Segregation (ISP):**
- Prefer small, focused interfaces
- Flag large interfaces forcing implementation of unused methods

**Dependency Inversion (DIP):**
- Depend on abstractions, not concretions
- Flag direct instantiation of dependencies (use injection)

### 4. Type Hints Required (Python)

All Python functions MUST have complete type hints:
```python
# Required format
def process_event(event_id: str, data: dict[str, Any]) -> Event:
    ...

# NOT acceptable
def process_event(event_id, data):
    ...
```

### 5. No Silent Exception Swallowing

Every `except` block MUST either:
1. Log the error AND re-raise, OR
2. Have an explicit comment explaining why it's safe to continue

```python
# BAD - silent swallow
try:
    risky_operation()
except Exception:
    pass

# GOOD - log and re-raise
try:
    risky_operation()
except Exception as e:
    logger.error(f"Operation failed: {e}")
    raise
```

### 6. No Defensive Coding for Impossible Scenarios

```python
# BAD - required dependency can't be None
if required_library:
    required_library.do_something()

# GOOD - use directly
required_library.do_something()
```

### 7. No Unbounded Database Queries

Every SELECT query MUST have a LIMIT or equivalent constraint:
```python
# BAD
await conn.fetch("SELECT * FROM events")

# GOOD
await conn.fetch("SELECT * FROM events LIMIT 100")
```

### 8. No Hardcoded Values

No magic numbers, URLs, timeouts, or configuration values in code:
```python
# BAD
await asyncio.sleep(30)

# GOOD
RETRY_DELAY_SECONDS = 30
await asyncio.sleep(RETRY_DELAY_SECONDS)
```

### 9. Centralized Settings Only

All configuration and environment variables MUST be defined in `apps/shared/settings.py`. Never scatter `os.getenv()` or `os.environ` calls across the codebase.

```python
# BAD - scattered env access
api_key = os.getenv("OPENROUTER_API_KEY")
timeout = int(os.getenv("TIMEOUT", "30"))

# GOOD - use centralized settings
from apps.shared.settings import settings
api_key = settings.openrouter_api_key
timeout = settings.my_timeout_seconds
```

**Required pattern:**
1. Add new settings to `apps/shared/settings.py` with type, default, and description
2. Import and use `from apps.shared.settings import settings`
3. For secrets, use `default_factory=lambda: get_secret("KEY")`

**Exceptions:** Test files mocking env vars, scripts with `--prod` flags.

## High Priority Rules

### 10. No Client-Side Console Logging (JavaScript)

Never add `console.log`, `console.warn`, `console.error` to client-side JavaScript.

### 11. Input Validation at Boundaries

All external input MUST be validated using Pydantic models or equivalent:
```python
# Required for API endpoints
class CreateUserRequest(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=100)
```

### 12. No Circular Imports

Structure code with clear, one-directional dependencies:
- routes → services → repositories → models
- Never import from a module that imports from you

### 13. Async Consistency

If a function is async, ALL I/O within it must be async:
```python
# BAD - blocking call in async function
async def fetch_data(url: str):
    response = requests.get(url)  # BLOCKS!

# GOOD
async def fetch_data(url: str):
    async with httpx.AsyncClient() as client:
        response = await client.get(url)
```

### 14. Race Condition Prevention

Always ask: "What happens if two requests execute this simultaneously?"
- Use database constraints and ON CONFLICT clauses
- Use transactions for multi-step operations
- Prefer atomic database operations

### 15. Bug Fix Testing Required

Every bug fix MUST include a test that:
1. Reproduces the original bug (would fail before the fix)
2. Passes after the fix is applied

## Project Structure

- `apps/` - Application modules
- `apps/frontend/` - Frontend (Jinja2 + SolidJS + Tailwind)
- `apps/shared/` - Shared utilities
- `.cursor/rules/` - Detailed coding standards (reference these for specifics)

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, asyncpg, Pydantic
- **Frontend**: Jinja2 templates, SolidJS, Tailwind CSS
- **Database**: PostgreSQL with pgvector
- **Infrastructure**: Google Cloud Platform

## Review Behavior

When reviewing PRs:
1. Focus on changed files only
2. Be specific with file paths and line numbers
3. Categorize issues: CRITICAL (block), WARNING (should fix), SUGGESTION (nice to have)
4. Provide concrete fix recommendations
5. Acknowledge good practices when code is clean
