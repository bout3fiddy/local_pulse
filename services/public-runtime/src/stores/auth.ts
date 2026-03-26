/**
 * Authentication store using SolidJS reactive primitives.
 *
 * Provides reactive auth state and actions for sign-in/sign-out.
 * Uses WorkOS AuthKit for redirect-based authentication.
 */

import { batch, createSignal } from 'solid-js';
import { normalizeAuthReturnPath } from '@/lib/authReturnPath';
import { getAuthConfig, getSignInUrl, refreshAccessToken, getLogoutUrl, SessionExpiredError } from '@/lib/workos';
import type { SignInOptions } from '@/lib/workos';
import { api } from '@/lib/api';
import { buildAuthHeaders } from '@/lib/api/auth';
import type { AuthConfig, AuthUser, AuthSession, UserProfile } from '@/types/auth';

const NOOP_CLEANUP = (): void => {};
const TOKEN_REFRESH_BUFFER_MS = 60_000; // Refresh 1 minute before expiry
const TRANSIENT_REFRESH_RETRY_MS = 5_000;

/** Module-level signal: true when running with auth bypass (local dev mode). */
const [authBypassed, setAuthBypassed] = createSignal(false);

type AuthSignal<T> = () => T;

/**
 * Auth events emitted by the store.
 * Replaces the Supabase AuthChangeEvent type with app-owned events.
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
  let refreshTimer: ReturnType<typeof setTimeout> | null = null;
  let cachedConfig: AuthConfig | null = null;

  const scheduleRefreshInMs = (delayMs: number): void => {
    if (refreshTimer) clearTimeout(refreshTimer);
    refreshTimer = setTimeout(() => void doRefresh(), Math.max(0, delayMs));
  };

  const scheduleRefresh = (expiresIn: number): void => {
    scheduleRefreshInMs(expiresIn * 1000 - TOKEN_REFRESH_BUFFER_MS);
  };

  const clearSession = (): void => {
    batch(() => {
      state.applySession(null);
      state.clearProfile();
      state.setProfileLoaded(true);
    });
  };

  const doRefresh = async (): Promise<void> => {
    try {
      const result = await refreshAccessToken();
      if (!result) {
        clearSession();
        return;
      }
      const expiresAt = Math.floor(Date.now() / 1000) + result.expires_in;
      batch(() => {
        state.applySession({ access_token: result.access_token, expires_at: expiresAt });
        state.setUser(mergeUserProfile(result.user, state.profile()));
      });
      scheduleRefresh(result.expires_in);
    } catch (err) {
      if (err instanceof SessionExpiredError) {
        clearSession();
      } else if (!state.getAccessToken()) {
        // No token left — nothing to retry with.
        clearSession();
      } else {
        // Transient error (network, 5xx) — retry instead of signing out.
        scheduleRefreshInMs(TRANSIENT_REFRESH_RETRY_MS);
      }
    }
  };

  const fetchProfile = async (): Promise<UserProfile | null> => {
    const token = state.getAccessToken();
    if (!token) return null;

    try {
      return await api.get<UserProfile>('/users/me', {
        headers: buildAuthHeaders(token),
      });
    } catch {
      // Safe fallback: profile data is optional for core navigation.
      return null;
    }
  };

  const init = async (): Promise<() => void> => {
    if (state.initialized()) {
      return NOOP_CLEANUP;
    }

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
        state.applySession({ access_token: bypass.token, expires_at: Infinity });
        state.setUser(bypass.user);

        const userProfile = await fetchProfile();
        state.setProfile(userProfile);
        state.setUser(mergeUserProfile(bypass.user, userProfile));

        state.setProfileLoaded(true);
        state.setInitialized(true);
        state.setLoading(false);
        return NOOP_CLEANUP;
      }

      if (config.session_cookie_present) {
        try {
          const result = await refreshAccessToken();
          if (!result) {
            clearSession();
          } else {
            const expiresAt = Math.floor(Date.now() / 1000) + result.expires_in;
            batch(() => {
              state.applySession({ access_token: result.access_token, expires_at: expiresAt });
              state.setUser(mergeUserProfile(result.user, state.profile()));
              state.setAuthEvent('SIGNED_IN');
            });
            scheduleRefresh(result.expires_in);

            const userProfile = await fetchProfile();
            batch(() => {
              state.setProfile(userProfile);
              state.setUser(mergeUserProfile(result.user, userProfile));
              state.setProfileLoaded(true);
            });
          }
        } catch (err) {
          if (err instanceof SessionExpiredError) {
            clearSession();
          } else {
            // Transient error during bootstrap — retry instead of signing out.
            scheduleRefreshInMs(TRANSIENT_REFRESH_RETRY_MS);
          }
        }
      } else {
        clearSession();
      }

      state.setInitialized(true);
      state.setLoading(false);

      return () => {
        if (refreshTimer) clearTimeout(refreshTimer);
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
      // Local mode: restore bypass user without touching WorkOS.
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
    if (!cachedConfig) return;
    const { redirect_uri: redirectUri, workos_client_id: workosClientId } = cachedConfig;
    if (!workosClientId || !redirectUri) {
      state.setError('Authentication is misconfigured');
      return;
    }
    const requestedReturnTo = options?.returnTo ?? (typeof window !== 'undefined'
      ? `${window.location.pathname}${window.location.search}`
      : '/');
    const returnTo = normalizeAuthReturnPath(requestedReturnTo);
    const signInOptions: SignInOptions = { returnTo };
    if (typeof window !== 'undefined') {
      window.location.href = getSignInUrl(workosClientId, redirectUri, signInOptions);
    }
  };

  const signOut = (): void => {
    if (authBypassEnabled) {
      // Local mode: clear auth state in-memory without touching WorkOS.
      batch(() => {
        state.applySession(null);
        state.clearProfile();
        state.setProfileLoaded(true);
        state.setAuthEvent('SIGNED_OUT');
      });
      return;
    }
    state.applySession(null);
    state.clearProfile();
    state.setAuthEvent('SIGNED_OUT');
    if (refreshTimer) clearTimeout(refreshTimer);
    if (typeof window !== 'undefined') {
      window.location.href = getLogoutUrl();
    }
  };

  return {
    init,
    refreshProfile,
    signIn,
    signOut,
    triggerTokenRefresh: doRefresh,
  };
}

const authState = createAuthStateStore();
const authService = createAuthService(authState);

/**
 * Initialize authentication.
 * Fetches auth config and restores session from cookie if present.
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
 * Sign in by redirecting to WorkOS AuthKit hosted page.
 */
export function signIn(options?: { returnTo?: string }): void {
  authService.signIn(options);
}

/**
 * Sign out the current user.
 * Clears session and redirects to backend logout endpoint.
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
