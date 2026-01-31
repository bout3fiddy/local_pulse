class AgentError(Exception):
    """Base exception for the agent service."""


class ValidationError(AgentError):
    """Raised when the gateway cannot validate inputs."""


class NotFoundError(AgentError):
    """Raised when a referenced resource does not exist."""


class ExternalToolError(AgentError):
    """Raised when a local external tool (e.g., moondream) fails."""
