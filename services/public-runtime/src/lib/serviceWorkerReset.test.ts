import { describe, expect, test, vi } from 'vitest';

import {
  hardResetPwaShell,
  type ServiceWorkerResetEnv,
} from './serviceWorkerReset';

function makeRegistration(scope: string) {
  return {
    scope,
    unregister: vi.fn().mockResolvedValue(true),
  };
}

function makeEnv(overrides: Partial<ServiceWorkerResetEnv> = {}): {
  env: ServiceWorkerResetEnv;
  swGetRegistrations: ReturnType<typeof vi.fn>;
  cacheKeys: ReturnType<typeof vi.fn>;
  cacheDelete: ReturnType<typeof vi.fn>;
  registrations: ReturnType<typeof makeRegistration>[];
} {
  const registrations = [makeRegistration('https://example.test/')];
  const swGetRegistrations = vi.fn().mockResolvedValue(registrations);
  const cacheKeys = vi.fn().mockResolvedValue(['static-old', 'static-new']);
  const cacheDelete = vi.fn().mockResolvedValue(true);

  const env: ServiceWorkerResetEnv = {
    serviceWorker: {
      getRegistrations: swGetRegistrations,
    } as unknown as ServiceWorkerContainer,
    cacheStorage: {
      keys: cacheKeys,
      delete: cacheDelete,
    } as unknown as CacheStorage,
    ...overrides,
  };

  return { env, swGetRegistrations, cacheKeys, cacheDelete, registrations };
}

describe('hardResetPwaShell', () => {
  test('unregisters every service worker and deletes every cache', async () => {
    const { env, swGetRegistrations, cacheKeys, cacheDelete, registrations } =
      makeEnv();

    await hardResetPwaShell(env);

    expect(swGetRegistrations).toHaveBeenCalledOnce();
    expect(registrations[0].unregister).toHaveBeenCalledOnce();
    expect(cacheKeys).toHaveBeenCalledOnce();
    expect(cacheDelete).toHaveBeenCalledTimes(2);
    expect(cacheDelete).toHaveBeenCalledWith('static-old');
    expect(cacheDelete).toHaveBeenCalledWith('static-new');
  });

  test('no-ops when service worker container is unavailable', async () => {
    const { env, cacheKeys, cacheDelete } = makeEnv({ serviceWorker: null });

    await hardResetPwaShell(env);

    expect(cacheKeys).toHaveBeenCalledOnce();
    expect(cacheDelete).toHaveBeenCalledTimes(2);
  });

  test('no-ops when cache storage is unavailable', async () => {
    const { env, swGetRegistrations, registrations } = makeEnv({
      cacheStorage: null,
    });

    await hardResetPwaShell(env);

    expect(swGetRegistrations).toHaveBeenCalledOnce();
    expect(registrations[0].unregister).toHaveBeenCalledOnce();
  });

  test('a failing unregister does not block cache cleanup', async () => {
    const failingReg = {
      scope: 'https://example.test/',
      unregister: vi.fn().mockRejectedValue(new Error('boom')),
    };
    const cacheDelete = vi.fn().mockResolvedValue(true);
    const env: ServiceWorkerResetEnv = {
      serviceWorker: {
        getRegistrations: vi.fn().mockResolvedValue([failingReg]),
      } as unknown as ServiceWorkerContainer,
      cacheStorage: {
        keys: vi.fn().mockResolvedValue(['static-1']),
        delete: cacheDelete,
      } as unknown as CacheStorage,
    };

    await expect(hardResetPwaShell(env)).resolves.toBeUndefined();
    expect(failingReg.unregister).toHaveBeenCalledOnce();
    expect(cacheDelete).toHaveBeenCalledWith('static-1');
  });
});
