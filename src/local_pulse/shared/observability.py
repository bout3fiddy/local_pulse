"""Provider-agnostic observability protocol and factory."""

from typing import Protocol

from local_pulse.shared.settings import settings


class ObservabilityProvider(Protocol):
    """Protocol for error tracking and APM initialization."""

    def init(self, *, service_name: str) -> None: ...

    def is_initialized(self) -> bool: ...


class NoopObservability:
    """No-op implementation for dev/test or when observability is disabled."""

    def init(self, *, service_name: str) -> None:  # noqa: ARG002
        pass

    def is_initialized(self) -> bool:
        return False


def get_observability_provider() -> ObservabilityProvider:
    """Return the configured observability provider."""
    provider = settings.observability_provider
    if provider == "sentry":
        from local_pulse.shared.providers.sentry_observability import SentryObservability

        return SentryObservability()
    if provider == "noop":
        return NoopObservability()
    raise ValueError(f"Unknown observability provider: {provider!r}")
