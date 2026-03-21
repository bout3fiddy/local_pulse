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
    expect(isRecoverableDeployFailure(new Error('ChunkLoadError: Loading chunk 42 failed.'))).toBe(true);
    expect(
      isRecoverableDeployFailure(
        new TypeError('Failed to fetch dynamically imported module: https://localpulse.nl/assets/app.abcdef12.js'),
      ),
    ).toBe(true);
    expect(isRecoverableDeployFailure(new Error('Failed to fetch dynamically imported module'))).toBe(false);
    expect(isRecoverableDeployFailure(new Error('Network request failed'))).toBe(false);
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

    expect(storage.getItem('localpulse.deploy-recovery-url')).toBe('build-a:/events/e/show');
  });

  it('installs listeners that trigger one-time reload recovery for hashed asset failures', () => {
    const listeners = new Map<string, EventListener>();
    const reload = vi.fn();
    const fakeWindow = {
      location: { pathname: '/events/e/show', search: '', hash: '', reload },
      sessionStorage: storage,
      addEventListener: (type: string, listener: EventListener) => {
        listeners.set(type, listener);
      },
      removeEventListener: (type: string) => {
        listeners.delete(type);
      },
    } as unknown as Window;

    const cleanup = installDeployRecoveryHandlers('build-a', fakeWindow);
    const errorListener = listeners.get('error');

    expect(errorListener).toBeTypeOf('function');

    errorListener?.(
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
    const listeners = new Map<string, EventListener>();
    const reload = vi.fn();
    const fakeWindow = {
      location: { pathname: '/events/e/show', search: '', hash: '', reload },
      sessionStorage: storage,
      addEventListener: (type: string, listener: EventListener) => {
        listeners.set(type, listener);
      },
      removeEventListener: (type: string) => {
        listeners.delete(type);
      },
    } as unknown as Window;

    installDeployRecoveryHandlers('build-a', fakeWindow);
    const rejectionListener = listeners.get('unhandledrejection');

    rejectionListener?.(
      {
        reason: new TypeError('Failed to fetch dynamically imported module'),
      } as PromiseRejectionEvent,
    );

    expect(reload).not.toHaveBeenCalled();
  });
});
