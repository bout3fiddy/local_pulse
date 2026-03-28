/**
 * Hanko auth provider adapter.
 *
 * Only file that imports @teamhanko/hanko-elements.
 * Implements AuthProviderAdapter with Hanko SDK.
 */

import { register } from '@teamhanko/hanko-elements';
import type { RegisterResult } from '@teamhanko/hanko-elements';
import type { AuthProviderAdapter } from './provider';

/** Typed surface of the Hanko SDK methods we actually use. */
interface HankoSDK {
  getSessionToken?: () => string | undefined;
  validateSession?: () => Promise<{
    is_valid: boolean;
    claims?: {
      sub?: string;
      exp?: number;
      email?: string | { address?: string } | null;
    };
  }>;
  logout?: () => Promise<void>;
  onSessionCreated?: (cb: () => void) => () => void;
  onSessionExpired?: (cb: () => void) => () => void;
}

/** Extract email from Hanko's nested or flat claim shape. */
function extractHankoEmail(
  emailClaim: string | { address?: string } | null | undefined,
): string | undefined {
  if (typeof emailClaim === 'object' && emailClaim !== null) {
    return emailClaim.address ? String(emailClaim.address) : undefined;
  }
  return typeof emailClaim === 'string' ? emailClaim : undefined;
}

export function createHankoAdapter(): AuthProviderAdapter {
  let hankoInstance: RegisterResult['hanko'] | null = null;
  let initPromise: Promise<void> | null = null;

  function whenReady<T>(fn: (hanko: RegisterResult['hanko']) => T, fallback: T): T | Promise<T> {
    if (hankoInstance) return fn(hankoInstance);
    if (!initPromise) return fallback;
    return initPromise.then(() => (hankoInstance ? fn(hankoInstance) : fallback));
  }

  const sdk = (h: RegisterResult['hanko']) => h as HankoSDK;

  /** Subscribe to a Hanko SDK event, handling the case where init is still pending. */
  function subscribeToEvent(
    eventName: 'onSessionCreated' | 'onSessionExpired',
    handler: () => void,
  ): () => void {
    let unsub: (() => void) | null = null;
    let cancelled = false;

    const result = whenReady((h) => {
      unsub = sdk(h)[eventName]?.(handler) ?? (() => {});
      return unsub;
    }, () => {});

    if (result instanceof Promise) {
      result.then(() => {
        if (cancelled) unsub?.();
      }).catch(() => {});
    }

    return () => {
      cancelled = true;
      unsub?.();
    };
  }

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
          email: extractHankoEmail(claims?.email),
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
      return subscribeToEvent('onSessionCreated', () => {
        if (!hankoInstance) return;
        const token = sdk(hankoInstance).getSessionToken?.();
        if (token) cb(token);
      });
    },

    onSessionExpired(cb: () => void) {
      return subscribeToEvent('onSessionExpired', cb);
    },
  };
}
