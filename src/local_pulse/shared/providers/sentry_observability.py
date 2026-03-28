"""Sentry implementation of ObservabilityProvider."""

import sentry_sdk

from local_pulse.shared.sentry_config import init_sentry


class SentryObservability:
    """Wraps Sentry SDK initialization as an ObservabilityProvider."""

    def init(self, *, service_name: str) -> None:
        init_sentry(service_name, dsn=None)

    def is_initialized(self) -> bool:
        client = sentry_sdk.Hub.current.client
        return client is not None and client.is_active()
