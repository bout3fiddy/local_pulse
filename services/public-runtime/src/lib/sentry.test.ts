import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';

const sentryMocks = vi.hoisted(() => ({
  init: vi.fn(),
  setTag: vi.fn(),
  isInitialized: vi.fn(),
  captureMessage: vi.fn(),
  addBreadcrumb: vi.fn(),
}));

vi.mock('@sentry/browser', () => ({
  init: sentryMocks.init,
  setTag: sentryMocks.setTag,
  isInitialized: sentryMocks.isInitialized,
  captureMessage: sentryMocks.captureMessage,
  addBreadcrumb: sentryMocks.addBreadcrumb,
}));

const {
  init: initMock,
  setTag: setTagMock,
  isInitialized: isInitializedMock,
  captureMessage: captureMessageMock,
  addBreadcrumb: addBreadcrumbMock,
} = sentryMocks;

import {
  initFrontendSentry,
  isFrontendSentryInitialized,
  reportRecoveryEvent,
  resetFrontendSentryForTesting,
} from './sentry';
import type { RecoveryEvent } from './deployRecovery';

const BUILD_ID = 'build-abc123';

beforeEach(() => {
  initMock.mockClear();
  setTagMock.mockClear();
  isInitializedMock.mockReset().mockReturnValue(true);
  captureMessageMock.mockClear();
  addBreadcrumbMock.mockClear();
  resetFrontendSentryForTesting();
  vi.spyOn(console, 'info').mockImplementation(() => undefined);
  vi.spyOn(console, 'warn').mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('initFrontendSentry', () => {
  test('initializes with frontend tag when DSN + production env present', () => {
    initFrontendSentry({
      buildId: BUILD_ID,
      dsn: 'https://key@ingest.sentry.io/1',
      environment: 'production',
    });

    expect(initMock).toHaveBeenCalledOnce();
    const config = initMock.mock.calls[0][0];
    expect(config).toMatchObject({
      dsn: 'https://key@ingest.sentry.io/1',
      environment: 'production',
      release: BUILD_ID,
      tracesSampleRate: 0,
      sendDefaultPii: false,
    });
    expect(setTagMock).toHaveBeenCalledWith('runtime', 'frontend');
  });

  test('skips init when DSN is empty', () => {
    initFrontendSentry({ buildId: BUILD_ID, dsn: '', environment: 'production' });
    expect(initMock).not.toHaveBeenCalled();
  });

  test('skips init when DSN is whitespace only', () => {
    initFrontendSentry({
      buildId: BUILD_ID,
      dsn: '   ',
      environment: 'production',
    });
    expect(initMock).not.toHaveBeenCalled();
  });

  test('skips init outside production', () => {
    initFrontendSentry({
      buildId: BUILD_ID,
      dsn: 'https://key@ingest.sentry.io/1',
      environment: 'development',
    });
    expect(initMock).not.toHaveBeenCalled();
  });

  test('is idempotent', () => {
    initFrontendSentry({
      buildId: BUILD_ID,
      dsn: 'https://key@ingest.sentry.io/1',
      environment: 'production',
    });
    initFrontendSentry({
      buildId: BUILD_ID,
      dsn: 'https://key@ingest.sentry.io/1',
      environment: 'production',
    });
    expect(initMock).toHaveBeenCalledOnce();
  });
});

describe('reportRecoveryEvent', () => {
  function arm(): void {
    initFrontendSentry({
      buildId: BUILD_ID,
      dsn: 'https://key@ingest.sentry.io/1',
      environment: 'production',
    });
  }

  function recoveryEvent(overrides: Partial<RecoveryEvent>): RecoveryEvent {
    return {
      kind: 'attempted',
      buildId: BUILD_ID,
      currentUrl: '/',
      attempt: 1,
      source: '/assets/Landing-DEAD12345.js',
      message: 'Importing a module script failed',
      ...overrides,
    };
  }

  test('attempted → addBreadcrumb at info level, no captureMessage', () => {
    arm();
    reportRecoveryEvent(recoveryEvent({ kind: 'attempted', attempt: 1 }));
    expect(addBreadcrumbMock).toHaveBeenCalledOnce();
    expect(captureMessageMock).not.toHaveBeenCalled();
    const crumb = addBreadcrumbMock.mock.calls[0][0];
    expect(crumb.level).toBe('info');
    expect(crumb.category).toBe('deploy-recovery');
    expect(crumb.data.deploy_recovery).toBe('attempted');
    expect(crumb.data.attempt).toBe('1');
  });

  test('hard-reset → captureMessage at warning level with structured tags', () => {
    arm();
    reportRecoveryEvent(recoveryEvent({ kind: 'hard-reset', attempt: 2 }));
    expect(captureMessageMock).toHaveBeenCalledOnce();
    const [msg, opts] = captureMessageMock.mock.calls[0];
    expect(msg).toBe('deploy-recovery: hard-reset');
    expect(opts.level).toBe('warning');
    expect(opts.tags.deploy_recovery).toBe('hard-reset');
    expect(opts.tags.attempt).toBe('2');
    expect(opts.extra.source).toBe('/assets/Landing-DEAD12345.js');
  });

  test('gave-up → captureMessage at error level', () => {
    arm();
    reportRecoveryEvent(recoveryEvent({ kind: 'gave-up', attempt: 3 }));
    expect(captureMessageMock).toHaveBeenCalledOnce();
    const [msg, opts] = captureMessageMock.mock.calls[0];
    expect(msg).toBe('deploy-recovery: gave-up');
    expect(opts.level).toBe('error');
  });

  test('no-ops when Sentry is not initialized', () => {
    reportRecoveryEvent(recoveryEvent({ kind: 'gave-up' }));
    expect(captureMessageMock).not.toHaveBeenCalled();
    expect(addBreadcrumbMock).not.toHaveBeenCalled();
  });

  test('no-ops when frontend init guard is set but Sentry core reports uninitialized', () => {
    arm();
    isInitializedMock.mockReturnValue(false);
    expect(isFrontendSentryInitialized()).toBe(false);
    reportRecoveryEvent(recoveryEvent({ kind: 'hard-reset' }));
    expect(captureMessageMock).not.toHaveBeenCalled();
  });
});
