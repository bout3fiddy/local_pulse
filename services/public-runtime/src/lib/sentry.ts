/**
 * Frontend Sentry integration. Mirrors the backend setup at
 * `services/backend/src/observability/sentry.ts`:
 *
 * - Same DSN and project as backend (`localpulse-fastapi`).
 * - `runtime: 'frontend'` tag so the project view splits cleanly.
 * - `release: __LP_BUILD_ID__` aligns issue grouping with the backend.
 * - No-op outside production or when DSN is missing.
 *
 * The DSN/environment land in the bundle via Vite `define` constants; see
 * `vite.config.ts` and `env.d.ts`.
 */

import {
  addBreadcrumb,
  captureMessage,
  init,
  isInitialized,
  setTag,
  type SeverityLevel,
} from '@sentry/browser';

import type { RecoveryEvent, RecoveryEventKind } from './deployRecovery';

const PRODUCTION_ENVIRONMENT = 'production';
const RECOVERY_MESSAGE_PREFIX = 'deploy-recovery';
const recoveryMessage = (kind: RecoveryEventKind): string =>
  `${RECOVERY_MESSAGE_PREFIX}: ${kind}`;

let frontendInitialized = false;

export interface InitFrontendSentryOptions {
  readonly buildId: string;
  /** Defaults to the Vite-defined `__LP_SENTRY_DSN__`; overridable for tests. */
  readonly dsn?: string;
  /** Defaults to the Vite-defined `__LP_SENTRY_ENVIRONMENT__`; overridable for tests. */
  readonly environment?: string;
}

export function initFrontendSentry(options: InitFrontendSentryOptions): void {
  if (frontendInitialized) return;
  const dsn = (options.dsn ?? __LP_SENTRY_DSN__ ?? '').trim();
  const environment = (options.environment ?? __LP_SENTRY_ENVIRONMENT__ ?? '')
    .trim()
    .toLowerCase();
  if (environment !== PRODUCTION_ENVIRONMENT) {
    console.info(
      `Sentry disabled for frontend: ENVIRONMENT=${environment || '(unset)'}`,
    );
    return;
  }
  if (!dsn) {
    console.warn(
      'SENTRY_DSN not found in production - Sentry monitoring disabled',
    );
    return;
  }
  init({
    dsn,
    environment,
    release: options.buildId,
    tracesSampleRate: 0,
    sendDefaultPii: false,
  });
  // Split frontend issues from backend issues in the shared project.
  setTag('runtime', 'frontend');
  frontendInitialized = true;
  console.info(
    `Sentry initialized for frontend (environment: ${environment})`,
  );
}

export function isFrontendSentryInitialized(): boolean {
  return frontendInitialized && isInitialized();
}

export function resetFrontendSentryForTesting(): void {
  frontendInitialized = false;
}

export function reportRecoveryEvent(event: RecoveryEvent): void {
  if (!isFrontendSentryInitialized()) return;
  const tags = {
    build_id: event.buildId,
    current_url: event.currentUrl,
    attempt: String(event.attempt),
    deploy_recovery: event.kind,
  };
  const extra = {
    source: event.source ?? null,
    message: event.message ?? null,
  };
  if (event.kind === 'attempted') {
    addBreadcrumb({
      level: 'info',
      category: RECOVERY_MESSAGE_PREFIX,
      message: recoveryMessage(event.kind),
      data: { ...tags, ...extra },
    });
    return;
  }
  const level: SeverityLevel = event.kind === 'hard-reset' ? 'warning' : 'error';
  captureMessage(recoveryMessage(event.kind), { level, tags, extra });
}
