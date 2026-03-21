import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  attemptDeployRecovery,
  clearDeployRecoveryFlag,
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
    expect(isRecoverableDeployFailure(new Error('Failed to fetch dynamically imported module'))).toBe(true);
    expect(isRecoverableDeployFailure(new Error('ChunkLoadError: Loading chunk 42 failed.'))).toBe(true);
    expect(isRecoverableDeployFailure(new Error('Network request failed'))).toBe(false);
  });

  it('reloads only once per failing URL', () => {
    const reload = vi.fn();

    expect(attemptDeployRecovery('/events/e/show', storage, reload)).toBe(true);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(attemptDeployRecovery('/events/e/show', storage, reload)).toBe(false);
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it('clears the recovery flag after a successful bootstrap', () => {
    const reload = vi.fn();
    attemptDeployRecovery('/events/e/show', storage, reload);

    clearDeployRecoveryFlag(storage);

    expect(storage.getItem('localpulse.deploy-recovery-url')).toBeNull();
  });

  it('installs listeners that trigger one-time reload recovery', () => {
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

    const cleanup = installDeployRecoveryHandlers(fakeWindow);
    const errorListener = listeners.get('error');

    expect(errorListener).toBeTypeOf('function');

    errorListener?.(
      new ErrorEvent('error', { error: new Error('Failed to fetch dynamically imported module') }),
    );

    expect(reload).toHaveBeenCalledTimes(1);

    cleanup();
    expect(listeners.size).toBe(0);
  });
});
