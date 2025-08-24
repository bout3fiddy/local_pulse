# De Onderbuik - Agent System Refactoring

A refactored agent system with foundational communication protocols and error handling framework.

## Structure

```
de_onderbuik/
├── agent/
│   └── core/
│       ├── protocols.py   # Core data structures and protocols
│       └── exceptions.py  # Error handling framework
└── tests/
    └── unit/
        └── agent/
            └── core/
                ├── test_protocols.py   # Protocol tests
                └── test_exceptions.py  # Exception tests
```

## Core Components

### Protocols (`agent/core/protocols.py`)

- **`TaskStatus`**: Enum defining task execution states (SUCCESS, FAILURE, PARTIAL, TIMEOUT, RETRY)
- **`RequestType`**: Enum for request types (IMAGE_PROCESSING, CONVERSATIONAL_QUERY, ENRICHMENT_REQUEST)
- **`AgentTask`**: Dataclass representing a task to be executed by an agent
- **`AgentResult`**: Dataclass representing the result of agent task execution
- **`OrchestratorRequest`**: Dataclass for orchestrator requests from various sources
- **`BaseAgentState`**: TypedDict defining state structure for LangGraph agents

### Exceptions (`agent/core/exceptions.py`)

Comprehensive error hierarchy:

- **`AgentError`**: Base exception class for all agent-related errors
- **`RetryableError`**: Base class for errors that can be retried
- **`TimeoutError`**: Raised when task exceeds timeout limit
- **`ValidationError`**: Raised when input validation fails
- **`ResourceUnavailableError`**: Raised when required resource is temporarily unavailable (retryable)
- **`TokenLimitExceededError`**: Raised when token usage exceeds specified limit

## Testing

Run tests using Poetry:

```bash
cd de_onderbuik
poetry run pytest tests/unit/agent/core/ -v
```

All 51 tests are currently passing with 100% coverage of the defined components.

## Type Checking

Run type checking with mypy:

```bash
poetry run mypy de_onderbuik/agent/core/
```

## Key Features

- **Robust Error Handling**: Comprehensive exception hierarchy with retry capabilities
- **Type Safety**: Full type hints and TypedDict for state management
- **Serialization Support**: All dataclasses support JSON serialization
- **LangGraph Ready**: BaseAgentState TypedDict designed for LangGraph integration
- **Comprehensive Testing**: 51 unit tests covering all components
- **Clean Architecture**: Clear separation of concerns between protocols and exceptions
