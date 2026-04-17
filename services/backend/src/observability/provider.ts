/**
 * Observability provider selector. Port of `shared/observability.py`.
 *
 * `OBSERVABILITY_PROVIDER=sentry` → `initSentry()`.
 * `OBSERVABILITY_PROVIDER=noop`   → no-op (test default).
 */

import { getSettings } from "../config/env";
import { initSentry, isSentryInitialized } from "./sentry";

export interface ObservabilityProvider {
  init(options: { serviceName: string }): void;
  isInitialized(): boolean;
}

class NoopObservability implements ObservabilityProvider {
  init(): void {
    /* no-op */
  }
  isInitialized(): boolean {
    return false;
  }
}

class SentryProvider implements ObservabilityProvider {
  init(options: { serviceName: string }): void {
    initSentry(options);
  }
  isInitialized(): boolean {
    return isSentryInitialized();
  }
}

export function getObservabilityProvider(): ObservabilityProvider {
  const provider = getSettings().observabilityProvider;
  if (provider === "sentry") return new SentryProvider();
  return new NoopObservability();
}
