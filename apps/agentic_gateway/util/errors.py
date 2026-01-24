class AgenticGatewayError(Exception):
    """Base exception for the agentic gateway."""


class ValidationError(AgenticGatewayError):
    """Raised when the gateway cannot validate inputs."""


class NotFoundError(AgenticGatewayError):
    """Raised when a referenced resource does not exist."""


class ExternalToolError(AgenticGatewayError):
    """Raised when a local external tool (e.g., moondream) fails."""
