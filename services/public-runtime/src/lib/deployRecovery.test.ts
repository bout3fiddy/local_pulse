import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  attemptDeployRecovery,
  installDeployRecoveryHandlers,
  isRecoverableDeployFailure,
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

  it('reloads only once per failing URL', () => {
    const reload = vi.fn();

    expect(attemptDeployRecovery('build-a', '/events/e/show', storage, reload)).toBe(true);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(attemptDeployRecovery('build-a', '/events/e/show', storage, reload)).toBe(false);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(attemptDeployRecovery('build-b', '/events/e/show', storage, reload)).toBe(true);
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it('keeps the recovery flag scoped to the build and URL', () => {
    const reload = vi.fn();
    attemptDeployRecovery('build-a', '/events/e/show', storage, reload);

    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/events/e/show":true}',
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

    installDeployRecoveryHandlers('build-a', fakeWindow);
    const errorRegistration = listeners.get('error');

    errorRegistration?.listener(
      new ErrorEvent('error', {
        error: new TypeError('Failed to fetch dynamically imported module'),
        filename: 'https://localpulse.nl/assets/route.abcdef12.js',
      }),
    );

    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe(
      '{"build-a:/auth/callback?state=%2Fprivacy":true}',
    );
  });

  it('does not evict earlier recovery keys when another route fails later', () => {
    const reload = vi.fn();

    expect(attemptDeployRecovery('build-a', '/events/e/show', storage, reload)).toBe(true);
    expect(attemptDeployRecovery('build-a', '/cities/amsterdam/', storage, reload)).toBe(true);
    expect(attemptDeployRecovery('build-a', '/events/e/show', storage, reload)).toBe(false);
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it('installs listeners that trigger one-time reload recovery for hashed asset failures', () => {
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

    const cleanup = installDeployRecoveryHandlers('build-a', fakeWindow);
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

    installDeployRecoveryHandlers('build-a', fakeWindow);
    const rejectionListener = listeners.get('unhandledrejection');

    rejectionListener?.listener(
      {
        reason: new TypeError('Failed to fetch dynamically imported module'),
      } as PromiseRejectionEvent,
    );

    expect(reload).not.toHaveBeenCalled();
  });
});
