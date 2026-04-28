/**
 * Best-effort PWA shell reset: unregister all service workers and drop every
 * Cache API entry. Used by `deployRecovery` when a one-shot reload didn't
 * unstick the SPA — typically a mobile PWA still serving an old bundle.
 *
 * Each step short-circuits if the underlying API is unavailable (jsdom,
 * private-mode browsers). Failures are swallowed via `allSettled` so a
 * stuck SW doesn't block the subsequent reload.
 */

export interface ServiceWorkerResetEnv {
  readonly serviceWorker: ServiceWorkerContainer | null;
  readonly cacheStorage: CacheStorage | null;
}

export function readGlobalResetEnv(win: Window = window): ServiceWorkerResetEnv {
  const sw =
    'serviceWorker' in win.navigator ? win.navigator.serviceWorker : null;
  const cs = 'caches' in win ? win.caches : null;
  return { serviceWorker: sw, cacheStorage: cs };
}

export async function hardResetPwaShell(
  env: ServiceWorkerResetEnv = readGlobalResetEnv(),
): Promise<void> {
  await Promise.allSettled([
    unregisterAll(env.serviceWorker),
    clearAll(env.cacheStorage),
  ]);
}

async function unregisterAll(sw: ServiceWorkerContainer | null): Promise<void> {
  if (!sw) return;
  const regs = await sw.getRegistrations();
  await Promise.all(regs.map((r) => r.unregister()));
}

async function clearAll(cs: CacheStorage | null): Promise<void> {
  if (!cs) return;
  const keys = await cs.keys();
  await Promise.all(keys.map((k) => cs.delete(k)));
}
