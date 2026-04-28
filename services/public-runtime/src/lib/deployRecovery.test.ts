import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  attemptDeployRecovery,
  installDeployRecoveryHandlers,
  isRecoverableDeployFailure,
  type DeployRecoveryHooks,
  type RecoveryEvent,
} from './deployRecovery';

function createStorageMock() {
  const values = new Map<string, string>();
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => {
      values.set(key, value);
    },
    removeItem: (key: string) => {
      values.delete(key);
    },
  };
}

function flushMicrotasks(): Promise<void> {
  return new Promise((resolve) => {
    queueMicrotask(resolve);
  });
}

describe('deployRecovery', () => {
  let storage: ReturnType<typeof createStorageMock>;

  beforeEach(() => {
    storage = createStorageMock();
    vi.restoreAllMocks();
  });

  it('detects stale deploy chunk-load failures', () => {
    expect(
      isRecoverableDeployFailure(new Error('ChunkLoadError: Loading chunk 42 failed.'), {
        source: 'https://localpulse.nl/assets/chunk-REFQX4J5.js',
      }),
    ).toBe(true);
    expect(
      isRecoverableDeployFailure(
        new TypeError('Failed to fetch dynamically imported module: https://localpulse.nl/assets/app.abcdef12.js'),
      ),
    ).toBe(true);
    expect(
      isRecoverableDeployFailure(
        new TypeError('Failed to fetch dynamically imported module: https://localpulse.nl/assets/chunk-REFQX4J5.js'),
      ),
    ).toBe(true);
    expect(isRecoverableDeployFailure(new Error('ChunkLoadError: Loading chunk 42 failed.'))).toBe(false);
    expect(isRecoverableDeployFailure(new Error('Failed to fetch dynamically imported module'))).toBe(false);
    expect(isRecoverableDeployFailure(new Error('Network request failed'))).toBe(false);
  });

  it('treats source-only hashed asset failures as recoverable deploy drift', () => {
    expect(
      isRecoverableDeployFailure(undefined, {
        source: 'https://localpulse.nl/assets/route.abcdef12.js',
      }),
    ).toBe(true);
    expect(
      isRecoverableDeployFailure(undefined, {
        source: 'https://localpulse.nl/assets/chunk-A_B-C123.js',
      }),
    ).toBe(true);
  });

  it('does not treat ordinary runtime errors from hashed bundles as deploy drift', () => {
    expect(
      isRecoverableDeployFailure(new TypeError('Cannot read properties of undefined'), {
        source: 'https://localpulse.nl/assets/app.abcdef12.js',
      }),
    ).toBe(false);
  });

  it('does not treat importer stacks as deploy evidence for generic module fetch errors', () => {
    const error = new TypeError('Failed to fetch dynamically imported module');
    Object.assign(error, {
      stack: 'TypeError: Failed to fetch dynamically imported module\n    at https://localpulse.nl/assets/app.abcdef12.js:1:1',
    });

    expect(isRecoverableDeployFailure(error)).toBe(false);
  });

  it('first attempt reloads and records count=1', () => {
    const reload = vi.fn();

    expect(attemptDeployRecovery('build-a', '/events/e/show', storage, reload)).toBe(true);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/events/e/show":1}',
    );
  });

  it('second attempt for the same key runs the hard reset, then reloads', async () => {
    const reload = vi.fn();
    const resetServiceWorker = vi.fn().mockResolvedValue(undefined);
    const onRecoveryEvent = vi.fn<(event: RecoveryEvent) => void>();
    const hooks: DeployRecoveryHooks = { resetServiceWorker, onRecoveryEvent };

    attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(onRecoveryEvent).toHaveBeenCalledWith(
      expect.objectContaining({ kind: 'attempted', attempt: 1 }),
    );

    expect(
      attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks),
    ).toBe(true);
    expect(resetServiceWorker).toHaveBeenCalledOnce();
    expect(onRecoveryEvent).toHaveBeenCalledWith(
      expect.objectContaining({ kind: 'hard-reset', attempt: 2 }),
    );
    // Second reload is scheduled in `.finally()` — flush microtasks before asserting.
    await flushMicrotasks();
    await flushMicrotasks();
    expect(reload).toHaveBeenCalledTimes(2);
    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/events/e/show":2}',
    );
  });

  it('third attempt gives up: emits gave-up event and does not reload', async () => {
    const reload = vi.fn();
    const onRecoveryEvent = vi.fn<(event: RecoveryEvent) => void>();
    const hooks: DeployRecoveryHooks = {
      onRecoveryEvent,
      resetServiceWorker: () => Promise.resolve(),
    };

    attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks);
    attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks);
    await flushMicrotasks();
    await flushMicrotasks();

    onRecoveryEvent.mockClear();
    reload.mockClear();

    expect(
      attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks),
    ).toBe(false);
    expect(reload).not.toHaveBeenCalled();
    expect(onRecoveryEvent).toHaveBeenCalledOnce();
    expect(onRecoveryEvent.mock.calls[0][0]).toMatchObject({
      kind: 'gave-up',
      attempt: 3,
    });
  });

  it('emits gave-up only once per (buildId, currentUrl); subsequent failures stay silent', async () => {
    const reload = vi.fn();
    const onRecoveryEvent = vi.fn<(event: RecoveryEvent) => void>();
    const hooks: DeployRecoveryHooks = {
      onRecoveryEvent,
      resetServiceWorker: () => Promise.resolve(),
    };

    // Drive past the retry limit (1 attempted + 1 hard-reset + 1 gave-up).
    attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks);
    attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks);
    await flushMicrotasks();
    await flushMicrotasks();
    attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks);
    expect(onRecoveryEvent).toHaveBeenCalledTimes(3);

    onRecoveryEvent.mockClear();

    // Two further failures for the same key must not re-emit gave-up.
    expect(
      attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks),
    ).toBe(false);
    expect(
      attemptDeployRecovery('build-a', '/events/e/show', storage, reload, hooks),
    ).toBe(false);
    expect(onRecoveryEvent).not.toHaveBeenCalled();
  });

  it('legacy storage entries written as `true` migrate to a single attempt', async () => {
    storage.setItem(
      'localpulse.deploy-recovery-url',
      '{"build-a:/events/e/show":true}',
    );
    const reload = vi.fn();
    const resetServiceWorker = vi.fn().mockResolvedValue(undefined);

    expect(
      attemptDeployRecovery(
        'build-a',
        '/events/e/show',
        storage,
        reload,
        { resetServiceWorker },
      ),
    ).toBe(true);
    expect(resetServiceWorker).toHaveBeenCalledOnce();
    await flushMicrotasks();
    await flushMicrotasks();
    expect(reload).toHaveBeenCalledTimes(1);
    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/events/e/show":2}',
    );
  });

  it('keeps the recovery counter scoped to the build and URL', () => {
    const reload = vi.fn();
    attemptDeployRecovery('build-a', '/events/e/show', storage, reload);

    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/events/e/show":1}',
    );
  });

  it('does not include hashes in recovery keys', () => {
    const listeners = new Map<string, { listener: EventListener; capture?: boolean }>();
    const reload = vi.fn();
    const fakeWindow = {
      location: { pathname: '/auth/callback', search: '?state=%2Fprivacy', hash: '#access_token=secret', reload },
      sessionStorage: storage,
      addEventListener: (type: string, listener: EventListener, capture?: boolean) => {
        listeners.set(type, { listener, capture });
      },
      removeEventListener: (type: string) => {
        listeners.delete(type);
      },
    } as unknown as Window;

    installDeployRecoveryHandlers('build-a', { window: fakeWindow });
    const errorRegistration = listeners.get('error');

    errorRegistration?.listener(
      new ErrorEvent('error', {
        error: new TypeError('Failed to fetch dynamically imported module'),
        filename: 'https://localpulse.nl/assets/route.abcdef12.js',
      }),
    );

    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/auth/callback?state=%2Fprivacy":1}',
    );
  });

  it('does not evict earlier recovery counts when another route fails later', () => {
    const reload = vi.fn();

    expect(attemptDeployRecovery('build-a', '/events/e/show', storage, reload)).toBe(true);
    expect(attemptDeployRecovery('build-a', '/cities/amsterdam/', storage, reload)).toBe(true);
    expect(reload).toHaveBeenCalledTimes(2);
    expect(JSON.parse(storage.getItem('localpulse.deploy-recovery-url') ?? '{}')).toEqual({
      'build-a:/events/e/show': 1,
      'build-a:/cities/amsterdam/': 1,
    });
  });

  it('installs listeners that trigger recovery for hashed asset failures', () => {
    const listeners = new Map<string, { listener: EventListener; capture?: boolean }>();
    const reload = vi.fn();
    const fakeWindow = {
      location: { pathname: '/events/e/show', search: '', hash: '', reload },
      sessionStorage: storage,
      addEventListener: (type: string, listener: EventListener, capture?: boolean) => {
        listeners.set(type, { listener, capture });
      },
      removeEventListener: (type: string) => {
        listeners.delete(type);
      },
    } as unknown as Window;

    const cleanup = installDeployRecoveryHandlers('build-a', { window: fakeWindow });
    const errorRegistration = listeners.get('error');

    expect(errorRegistration?.listener).toBeTypeOf('function');
    expect(errorRegistration?.capture).toBe(true);

    errorRegistration?.listener(
      new ErrorEvent('error', {
        error: new TypeError('Failed to fetch dynamically imported module'),
        filename: 'https://localpulse.nl/assets/route.abcdef12.js',
      }),
    );

    expect(reload).toHaveBeenCalledTimes(1);

    cleanup();
    expect(listeners.size).toBe(0);
  });

  it('forwards source + message to the recovery event when fired from the error handler', () => {
    const listeners = new Map<string, { listener: EventListener; capture?: boolean }>();
    const reload = vi.fn();
    const onRecoveryEvent = vi.fn<(event: RecoveryEvent) => void>();
    const fakeWindow = {
      location: { pathname: '/events/e/show', search: '', hash: '', reload },
      sessionStorage: storage,
      addEventListener: (type: string, listener: EventListener, capture?: boolean) => {
        listeners.set(type, { listener, capture });
      },
      removeEventListener: (type: string) => {
        listeners.delete(type);
      },
    } as unknown as Window;

    installDeployRecoveryHandlers('build-a', { window: fakeWindow, onRecoveryEvent });
    listeners.get('error')?.listener(
      new ErrorEvent('error', {
        error: new TypeError('Importing a module script failed'),
        filename: 'https://localpulse.nl/assets/route.abcdef12.js',
        message: 'Importing a module script failed',
      }),
    );

    expect(onRecoveryEvent).toHaveBeenCalledOnce();
    expect(onRecoveryEvent.mock.calls[0][0]).toMatchObject({
      kind: 'attempted',
      buildId: 'build-a',
      currentUrl: '/events/e/show',
      attempt: 1,
      source: 'https://localpulse.nl/assets/route.abcdef12.js',
      message: 'Importing a module script failed',
    });
  });

  it('dedupes duplicate browser signals from one incident: error + unhandledrejection consume only one retry', () => {
    const listeners = new Map<string, { listener: EventListener; capture?: boolean }>();
    const reload = vi.fn();
    const fakeWindow = {
      location: { pathname: '/events/e/show', search: '', hash: '', reload },
      sessionStorage: storage,
      addEventListener: (type: string, listener: EventListener, capture?: boolean) => {
        listeners.set(type, { listener, capture });
      },
      removeEventListener: (type: string) => {
        listeners.delete(type);
      },
    } as unknown as Window;

    installDeployRecoveryHandlers('build-a', { window: fakeWindow });

    // A single chunk-load can fire both `error` (script tag) and
    // `unhandledrejection` (dynamic-import promise). Build a rejection reason
    // that ALSO clears `isRecoverableDeployFailure` (hashed-asset signal in
    // the message) so we'd otherwise count it as a second retry.
    const hashedSourceUrl = 'https://localpulse.nl/assets/route.abcdef12.js';
    const rejection = new TypeError(
      `Failed to fetch dynamically imported module: ${hashedSourceUrl}`,
    );

    listeners.get('error')?.listener(
      new ErrorEvent('error', {
        error: new TypeError('Failed to fetch dynamically imported module'),
        filename: hashedSourceUrl,
      }),
    );
    listeners.get('unhandledrejection')?.listener({
      reason: rejection,
    } as PromiseRejectionEvent);

    expect(reload).toHaveBeenCalledTimes(1);
    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/events/e/show":1}',
    );
  });

  it('ignores generic module fetch errors without deploy-specific asset evidence', () => {
    const listeners = new Map<string, { listener: EventListener; capture?: boolean }>();
    const reload = vi.fn();
    const fakeWindow = {
      location: { pathname: '/events/e/show', search: '', hash: '', reload },
      sessionStorage: storage,
      addEventListener: (type: string, listener: EventListener, capture?: boolean) => {
        listeners.set(type, { listener, capture });
      },
      removeEventListener: (type: string) => {
        listeners.delete(type);
      },
    } as unknown as Window;

    installDeployRecoveryHandlers('build-a', { window: fakeWindow });
    const rejectionListener = listeners.get('unhandledrejection');

    rejectionListener?.listener(
      {
        reason: new TypeError('Failed to fetch dynamically imported module'),
      } as PromiseRejectionEvent,
    );

    expect(reload).not.toHaveBeenCalled();
  });
});
