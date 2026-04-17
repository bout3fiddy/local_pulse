/**
 * Sentry initialization. Port of `shared/sentry_config.py`.
 *
 * - Initializes only when `ENVIRONMENT=production` (matches Python).
 * - Release defaults to `RAILWAY_GIT_COMMIT_SHA` / `SENTRY_RELEASE`.
 * - Drops `/health` transactions (Python `_before_send_transaction`).
 * - `sendDefaultPii: false`.
 */

import * as Sentry from "@sentry/node";

import { getSettings } from "../config/env";

const PRODUCTION_ENVIRONMENT = "production";
const HEALTH_TRANSACTION_PATH = "/health";

export interface SentryInitOptions {
  readonly serviceName: string;
}

let initialized = false;

type TransactionEvent = Sentry.Event & { type: "transaction" };

function beforeSendTransaction(event: TransactionEvent): TransactionEvent | null {
  if (event.transaction === HEALTH_TRANSACTION_PATH) {
    return null;
  }
  return event;
}

/** Initialize Sentry. No-op outside production or when DSN is missing. */
export function initSentry(options: SentryInitOptions): void {
  if (initialized) return;
  const settings = getSettings();
  const environment = settings.runtime.environment.trim().toLowerCase();
  if (environment !== PRODUCTION_ENVIRONMENT) {
    console.info(
      `Sentry disabled for ${options.serviceName}: ENVIRONMENT=${environment}`,
    );
    return;
  }
  const dsn = settings.sentry.dsn?.trim();
  if (!dsn) {
    console.warn(
      "SENTRY_DSN not found in production - Sentry monitoring disabled",
    );
    return;
  }
  Sentry.init({
    dsn,
    environment,
    release: settings.sentry.release ?? settings.runtime.sentryRelease,
    serverName: options.serviceName,
    tracesSampleRate: settings.sentry.tracesSampleRate,
    profilesSampleRate: settings.sentry.profilesSampleRate,
    sendDefaultPii: false,
    beforeSendTransaction,
  });
  initialized = true;
  console.info(
    `Sentry initialized for ${options.serviceName} (environment: ${environment})`,
  );
}

export function isSentryInitialized(): boolean {
  return initialized;
}

export function resetSentryForTesting(): void {
  initialized = false;
}
