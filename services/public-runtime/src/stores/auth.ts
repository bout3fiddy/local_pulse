/**
 * Authentication store using SolidJS reactive primitives.
 *
 * Provides reactive auth state and actions for sign-in/sign-out.
 * Uses a provider-agnostic adapter layer for authentication.
 */

import { batch, createSignal } from 'solid-js';
import { createAdapter } from '@/lib/auth';
import type { AuthProviderAdapter } from '@/lib/auth';
import { api } from '@/lib/api/client';
import { buildAuthHeaders } from '@/lib/api/auth';
import type { AuthConfig, AuthUser, AuthSession, UserProfile } from '@/types/auth';

const NOOP_CLEANUP = (): void => {};

/** Default session TTL fallback (12 hours) when expiry is not provided. */
const DEFAULT_SESSION_TTL_SECONDS = 43200;

/** Module-level signal: true when running with auth bypass (local dev mode). */
const [authBypassed, setAuthBypassed] = createSignal(false);

type AuthSignal<T> = () => T;

/**
 * Auth events emitted by the store.
 */
export type AuthEvent = 'SIGNED_IN' | 'SIGNED_OUT' | null;

interface AuthStateStore {
  user: AuthSignal<AuthUser | null>;
  session: AuthSignal<AuthSession | null>;
  profile: AuthSignal<UserProfile | null>;
  profileLoaded: AuthSignal<boolean>;
  loading: AuthSignal<boolean>;
  initialized: AuthSignal<boolean>;
  error: AuthSignal<string | null>;
  authEvent: AuthSignal<AuthEvent>;
  applySession: (nextSession: AuthSession | null) => void;
  setUser: (user: AuthUser | null) => void;
  setProfile: (nextProfile: UserProfile | null) => void;
  mergeProfile: (nextProfile: UserProfile) => void;
  clearProfile: () => void;
  setProfileLoaded: (value: boolean) => void;
  setLoading: (value: boolean) => void;
  setInitialized: (value: boolean) => void;
  setError: (value: string | null) => void;
  clearError: () => void;
  setAuthEvent: (event: AuthEvent) => void;
  getAccessToken: () => string | null;
}

interface AuthService {
  init: () => Promise<() => void>;
  refreshProfile: () => Promise<void>;
  signIn: (options?: { returnTo?: string }) => void;
  signOut: () => void;
  triggerTokenRefresh: () => Promise<void>;
}

async function getAuthConfig(): Promise<AuthConfig> {
  return api.get<AuthConfig>('/auth/config');
}

function resolveAuthBypass(
  config: AuthConfig,
): { token: string; user: AuthUser } | null {
  if (!config.auth_bypass) {
    return null;
  }

  if (!config.auth_bypass_user || !config.auth_bypass_token) {
    throw new Error('Auth bypass is enabled but missing user or token configuration');
  }

  return {
    token: config.auth_bypass_token,
    user: { id: config.auth_bypass_user.id, email: config.auth_bypass_user.email },
  };
}

function mergeProfileAvatar(previous: UserProfile | null, nextProfile: UserProfile): UserProfile {
  if (!previous) {
    return nextProfile;
  }
  const avatarPathChanged = previous.avatar_path !== nextProfile.avatar_path;
  const avatarUrl = avatarPathChanged ? nextProfile.avatar_url : previous.avatar_url ?? nextProfile.avatar_url;
  return { ...nextProfile, avatar_url: avatarUrl };
}

function mergeUserProfile(user: AuthUser | null, profile: UserProfile | null): AuthUser | null {
  if (!profile) {
    return user;
  }
  return {
    id: profile.id,
    email: profile.email,
    created_at: user?.created_at,
    last_sign_in_at: user?.last_sign_in_at,
  };
}

function createAuthStateStore(): AuthStateStore {
  const [user, setUser] = createSignal<AuthUser | null>(null);
  const [session, setSession] = createSignal<AuthSession | null>(null);
  const [profile, setProfileSignal] = createSignal<UserProfile | null>(null);
  const [profileLoaded, setProfileLoadedSignal] = createSignal(false);
  const [loading, setLoadingSignal] = createSignal(true);
  const [initialized, setInitializedSignal] = createSignal(false);
  const [error, setErrorSignal] = createSignal<string | null>(null);
  const [authEvent, setAuthEventSignal] = createSignal<AuthEvent>(null);

  return {
    user,
    session,
    profile,
    profileLoaded,
    loading,
    initialized,
    error,
    authEvent,
    applySession: (nextSession) => {
      setSession(nextSession);
      if (!nextSession) {
        setUser(null);
      }
    },
    setUser: (nextUser) => {
      setUser(nextUser);
    },
    setProfile: (nextProfile) => {
      setProfileSignal(nextProfile);
    },
    mergeProfile: (nextProfile) => {
      setProfileSignal((previous) => mergeProfileAvatar(previous, nextProfile));
    },
    clearProfile: () => {
      setProfileSignal(null);
    },
    setProfileLoaded: (value) => {
      setProfileLoadedSignal(value);
    },
    setLoading: (value) => {
      setLoadingSignal(value);
    },
    setInitialized: (value) => {
      setInitializedSignal(value);
    },
    setError: (value) => {
      setErrorSignal(value);
    },
    clearError: () => {
      setErrorSignal(null);
    },
    setAuthEvent: (event) => {
      setAuthEventSignal(event);
    },
    getAccessToken: () => session()?.access_token ?? null,
  };
}

function createAuthService(state: AuthStateStore): AuthService {
  let authBypassEnabled = false;
  let cachedConfig: AuthConfig | null = null;
  let adapter: AuthProviderAdapter | null = null;
  let cleanupAdapter: (() => void) | null = null;
  let unsubCreated: (() => void) | null = null;
  let unsubExpired: (() => void) | null = null;
  let initInFlight: Promise<() => void> | null = null;

  const clearSession = (signedOut = false): void => {
    batch(() => {
      state.applySession(null);
      state.clearProfile();
      state.setProfileLoaded(true);
      if (signedOut) state.setAuthEvent('SIGNED_OUT');
    });
  };

  /** Apply a validated session token + fetch profile. Shared by init and onSessionCreated. */
  const applyAuthenticatedSession = async (
    token: string,
    session: { userId?: string; email?: string; expiresAt?: number },
  ): Promise<void> => {
    batch(() => {
      applySessionFromToken(token, session.expiresAt);
      state.setUser({ id: session.userId ?? '', email: session.email ?? '' });
      state.setAuthEvent('SIGNED_IN');
    });
    const profile = await fetchProfile();
    if (profile) {
      batch(() => {
        state.mergeProfile(profile);
        state.setUser(mergeUserProfile(state.user(), profile));
      });
    }
    state.setProfileLoaded(true);
  };

  const fetchProfile = async (): Promise<UserProfile | null> => {
    const token = adapter?.getSessionToken() ?? state.getAccessToken();
    if (!token) return null;

    try {
      return await api.get<UserProfile>('/users/me', {
        headers: buildAuthHeaders(token),
      });
    } catch {
      return null;
    }
  };

  const applySessionFromToken = (token: string, expiresAt?: number): void => {
    const current = state.session();
    const expiry = expiresAt ?? Math.floor(Date.now() / 1000) + DEFAULT_SESSION_TTL_SECONDS;
    if (current?.access_token === token && current?.expires_at === expiry) return;
    state.applySession({ access_token: token, expires_at: expiry });
  };

  const init = (): Promise<() => void> => {
    if (state.initialized()) return Promise.resolve(NOOP_CLEANUP);
    if (initInFlight) return initInFlight;

    initInFlight = doInit().finally(() => { initInFlight = null; });
    return initInFlight;
  };

  const doInit = async (): Promise<() => void> => {
    state.setLoading(true);
    state.clearError();
    state.setProfileLoaded(false);

    try {
      const config = await getAuthConfig();
      cachedConfig = config;
      const bypass = resolveAuthBypass(config);
      if (bypass) {
        authBypassEnabled = true;
        setAuthBypassed(true);

        // Auto-sign-in as the bypass user in local mode.
        batch(() => {
          state.applySession({ access_token: bypass.token, expires_at: Infinity });
          state.setUser(bypass.user);
          state.setAuthEvent('SIGNED_IN');
          state.setInitialized(true);
          state.setLoading(false);
        });
        void fetchProfile().then((p) => {
          if (p) {
            batch(() => {
              state.mergeProfile(p);
              state.setUser(mergeUserProfile(bypass.user, p));
            });
          }
          state.setProfileLoaded(true);
        });
        return NOOP_CLEANUP;
      }

      // Create + init provider adapter
      const apiUrl = config.provider_config?.api_url as string | undefined;
      if (!apiUrl) {
        state.setError('Authentication is misconfigured');
        state.setLoading(false);
        state.setInitialized(true);
        return NOOP_CLEANUP;
      }

      adapter = createAdapter(config.provider);
      cleanupAdapter = adapter.init(apiUrl);

      // Wire adapter events → signal updates
      unsubCreated = adapter.onSessionCreated((token) => {
        void (async () => {
          const session = await adapter!.validateSession();
          if (!session) {
            // Hanko emitted sessionCreated with a valid token but
            // validateSession() returned null (transient failure).
            // Apply the session with minimal info from the token itself
            // rather than silently dropping the sign-in.
            await applyAuthenticatedSession(token, {});
            return;
          }
          await applyAuthenticatedSession(token, session);
        })();
      });

      unsubExpired = adapter.onSessionExpired(() => clearSession(true));

      // Check existing session on init
      const existing = await adapter.validateSession();
      if (existing?.valid) {
        const token = adapter.getSessionToken();
        if (token) {
          await applyAuthenticatedSession(token, existing);
        }
      } else {
        clearSession();
      }

      state.setInitialized(true);
      state.setLoading(false);

      return () => {
        unsubCreated?.();
        unsubExpired?.();
        cleanupAdapter?.();
      };
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to initialize auth';
      state.setError(message);
      state.setLoading(false);
      state.setInitialized(true);
      return NOOP_CLEANUP;
    }
  };

  const refreshProfile = async (): Promise<void> => {
    const userProfile = await fetchProfile();
    if (userProfile) {
      batch(() => {
        state.mergeProfile(userProfile);
        state.setUser(mergeUserProfile(state.user(), userProfile));
      });
    }
  };

  const signIn = (options?: { returnTo?: string }): void => {
    if (authBypassEnabled) {
      if (!cachedConfig) return;
      const bypass = resolveAuthBypass(cachedConfig);
      if (!bypass) return;
      batch(() => {
        state.applySession({ access_token: bypass.token, expires_at: Infinity });
        state.setUser(bypass.user);
        state.setAuthEvent('SIGNED_IN');
      });
      void fetchProfile().then((p) => {
        if (p) {
          batch(() => {
            state.setProfile(p);
            state.setUser(mergeUserProfile(bypass.user, p));
            state.setProfileLoaded(true);
          });
        }
      });
      return;
    }
    adapter?.signIn(options);
  };

  const signOut = (): void => {
    clearSession(true);
    if (!authBypassEnabled) {
      void adapter?.signOut();
    }
  };

  return {
    init,
    refreshProfile,
    signIn,
    signOut,
    triggerTokenRefresh: async () => {
      // Hanko SDK manages session lifecycle — no manual refresh needed.
      // Re-validate session to update state if needed.
      if (!adapter) return;
      const session = await adapter.validateSession();
      if (session?.valid) {
        const token = adapter.getSessionToken();
        if (token) {
          applySessionFromToken(token, session.expiresAt);
        }
      }
    },
  };
}

const authState = createAuthStateStore();
const authService = createAuthService(authState);

/**
 * Initialize authentication.
 * Fetches auth config and restores session if present.
 *
 * @returns Cleanup function
 */
export async function initAuth(): Promise<() => void> {
  return authService.init();
}

export async function refreshProfile(): Promise<void> {
  await authService.refreshProfile();
}

/**
 * Sign in. For Hanko, the <hanko-auth /> component handles the UI.
 */
export function signIn(options?: { returnTo?: string }): void {
  authService.signIn(options);
}

/**
 * Sign out the current user.
 */
export function signOut(): void {
  authService.signOut();
}

/**
 * Trigger a token refresh. Used by 401 interceptors.
 */
export async function triggerTokenRefresh(): Promise<void> {
  await authService.triggerTokenRefresh();
}

/**
 * Get current auth state as a reactive object.
 */
export function useAuth(): {
  user: AuthSignal<AuthUser | null>;
  session: AuthSignal<AuthSession | null>;
  profile: AuthSignal<UserProfile | null>;
  profileLoaded: AuthSignal<boolean>;
  loading: AuthSignal<boolean>;
  initialized: AuthSignal<boolean>;
  error: AuthSignal<string | null>;
  authEvent: AuthSignal<AuthEvent>;
  refreshProfile: () => Promise<void>;
  isAuthenticated: () => boolean;
} {
  return {
    user: authState.user,
    session: authState.session,
    profile: authState.profile,
    profileLoaded: authState.profileLoaded,
    loading: authState.loading,
    initialized: authState.initialized,
    error: authState.error,
    authEvent: authState.authEvent,
    refreshProfile,
    isAuthenticated: () => !!authState.user(),
  };
}

/**
 * Get access token for API requests.
 *
 * @returns Access token or null if not authenticated
 */
export function getAccessToken(): string | null {
  return authState.getAccessToken();
}

/**
 * Whether auth bypass (local dev mode) is active.
 */
export { authBypassed as isAuthBypassed };
