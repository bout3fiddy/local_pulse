/**
 * Hanko auth provider adapter.
 *
 * Only file that imports @teamhanko/hanko-elements.
 * Implements AuthProviderAdapter with Hanko SDK.
 */

import { register } from '@teamhanko/hanko-elements';
import type { RegisterResult } from '@teamhanko/hanko-elements';
import type { AuthProviderAdapter } from './provider';

export function createHankoAdapter(): AuthProviderAdapter {
  let hankoInstance: RegisterResult['hanko'] | null = null;
  let initPromise: Promise<void> | null = null;

  /** Await init, then run fn with the hanko instance. Returns noop cleanup if init fails. */
  function whenReady<T>(fn: (hanko: RegisterResult['hanko']) => T, fallback: T): T | Promise<T> {
    if (hankoInstance) return fn(hankoInstance);
    if (!initPromise) return fallback;
    return initPromise.then(() => (hankoInstance ? fn(hankoInstance) : fallback));
  }

  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- Hanko SDK types don't expose these methods on RegisterResult['hanko']
  const sdk = (h: RegisterResult['hanko']) => h as any;

  return {
    init(apiUrl: string) {
      initPromise = register(apiUrl, { shadow: false }).then((result) => {
        hankoInstance = result.hanko;
      });

      return () => {
        hankoInstance = null;
        initPromise = null;
      };
    },

    getSessionToken() {
      if (!hankoInstance) return null;
      try {
        return sdk(hankoInstance).getSessionToken?.() ?? null;
      } catch {
        return null;
      }
    },

    async validateSession() {
      if (initPromise) await initPromise;
      if (!hankoInstance) return null;
      try {
        const result = await sdk(hankoInstance).validateSession?.();
        if (!result?.is_valid) return null;
        const claims = result.claims;
        return {
          valid: true,
          userId: claims?.sub,
          email:
            typeof claims?.email === 'object' && claims.email !== null
              ? (claims.email as Record<string, unknown>).address as string | undefined
              : typeof claims?.email === 'string'
                ? claims.email
                : undefined,
          expiresAt: claims?.exp,
        };
      } catch {
        return null;
      }
    },

    signIn() {
      // Noop — <hanko-auth /> web component handles the UI directly.
    },

    async signOut() {
      if (!hankoInstance) return;
      try {
        await sdk(hankoInstance).logout?.();
      } catch {
        // Best-effort logout
      }
    },

    onSessionCreated(cb: (token: string) => void) {
      let unsub: (() => void) | null = null;
      const result = whenReady((h) => {
        unsub = sdk(h).onSessionCreated?.(() => {
          const token = sdk(h).getSessionToken?.();
          if (token) cb(token);
        }) ?? (() => {});
        return unsub;
      }, () => {});

      // If whenReady returned a promise (init still pending), wire up once ready
      if (result instanceof Promise) {
        result.catch(() => {});
      }

      return () => { unsub?.(); };
    },

    onSessionExpired(cb: () => void) {
      let unsub: (() => void) | null = null;
      const result = whenReady((h) => {
        unsub = sdk(h).onSessionExpired?.(cb) ?? (() => {});
        return unsub;
      }, () => {});

      if (result instanceof Promise) {
        result.catch(() => {});
      }

      return () => { unsub?.(); };
    },
  };
}
