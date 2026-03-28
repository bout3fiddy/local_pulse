/**
 * Provider-agnostic auth adapter interface.
 *
 * Thin imperative boundary — no SolidJS imports, no signals.
 * Each provider (Hanko, Clerk, etc.) implements this interface.
 */

export interface AuthProviderAdapter {
  /** One-time setup (register web components, SDK init). Returns cleanup fn. */
  init(apiUrl: string): () => void;

  /** Synchronous token read for Authorization headers. */
  getSessionToken(): string | null;

  /** Check existing session validity. Returns null if no valid session. */
  validateSession(): Promise<{
    valid: boolean;
    userId?: string;
    email?: string;
    expiresAt?: number;
  } | null>;

  /** Trigger sign-in (adapter decides how — show component, redirect, etc.). */
  signIn(options?: { returnTo?: string }): void;

  /** End session. */
  signOut(): Promise<void>;

  /** Subscribe to session creation. Returns unsubscribe fn. */
  onSessionCreated(cb: (token: string) => void): () => void;

  /** Subscribe to session expiration. Returns unsubscribe fn. */
  onSessionExpired(cb: () => void): () => void;
}
