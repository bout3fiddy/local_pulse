/**
 * Authentication store using SolidJS reactive primitives.
 *
 * Provides reactive auth state and actions for sign-in/sign-out.
 * Uses Supabase for OAuth authentication with Google.
 */

import { createSignal } from 'solid-js';
import type { User, Session, AuthChangeEvent } from '@supabase/auth-js';
import { initSupabase, getSupabase, getAuthConfig } from '@/lib/supabase';
import { api } from '@/lib/api';
import type { AuthConfig, UserProfile, OAuthProvider } from '@/types/auth';
import { submitAuthCompletedTelemetry, submitAuthStartedTelemetry } from '@/lib/telemetry';
import { isAuthCallbackHash } from '@/utils/eventSlug';

const AUTH_PROVIDER_EMAIL = 'email';
const NOOP_CLEANUP = (): void => {};

type AuthSignal<T> = () => T;

interface AuthStateStore {
  user: AuthSignal<User | null>;
  session: AuthSignal<Session | null>;
  profile: AuthSignal<UserProfile | null>;
  profileLoaded: AuthSignal<boolean>;
  loading: AuthSignal<boolean>;
  initialized: AuthSignal<boolean>;
  error: AuthSignal<string | null>;
  authEvent: AuthSignal<AuthChangeEvent | null>;
  applySession: (nextSession: Session | null) => void;
  setProfile: (nextProfile: UserProfile | null) => void;
  mergeProfile: (nextProfile: UserProfile) => void;
  clearProfile: () => void;
  setProfileLoaded: (value: boolean) => void;
  setLoading: (value: boolean) => void;
  setInitialized: (value: boolean) => void;
  setError: (value: string | null) => void;
  clearError: () => void;
  setAuthEvent: (event: AuthChangeEvent | null) => void;
  getAccessToken: () => string | null;
}

interface AuthService {
  init: () => Promise<() => void>;
  refreshProfile: () => Promise<void>;
  signInWithOAuth: (provider: OAuthProvider) => Promise<void>;
  signInWithMagicLink: (email: string) => Promise<void>;
  signOut: () => Promise<void>;
}

function buildBypassUser(config: NonNullable<AuthConfig['auth_bypass_user']>): User {
  return {
    id: config.id,
    email: config.email,
  } as User;
}

function resolveAuthBypass(config: AuthConfig): { token: string; user: User } | null {
  if (!config.auth_bypass) {
    return null;
  }

  if (!config.auth_bypass_user || !config.auth_bypass_token) {
    throw new Error('Auth bypass is enabled but missing user or token configuration');
  }

  return {
    token: config.auth_bypass_token,
    user: buildBypassUser(config.auth_bypass_user),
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

function createAuthStateStore(): AuthStateStore {
  const [user, setUser] = createSignal<User | null>(null);
  const [session, setSession] = createSignal<Session | null>(null);
  const [profile, setProfileSignal] = createSignal<UserProfile | null>(null);
  const [profileLoaded, setProfileLoadedSignal] = createSignal(false);
  const [loading, setLoadingSignal] = createSignal(true);
  const [initialized, setInitializedSignal] = createSignal(false);
  const [error, setErrorSignal] = createSignal<string | null>(null);
  const [authEvent, setAuthEventSignal] = createSignal<AuthChangeEvent | null>(null);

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
      setUser(nextSession?.user ?? null);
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
  let pendingAuthProvider: string | null = null;
  let authBypassEnabled = false;

  const markAuthStarted = (provider: string): void => {
    pendingAuthProvider = provider;
    void submitAuthStartedTelemetry(provider);
  };

  const clearPendingAuthProvider = (): void => {
    pendingAuthProvider = null;
  };

  const consumePendingAuthProvider = (): string | null => {
    const provider = pendingAuthProvider;
    pendingAuthProvider = null;
    return provider;
  };

  const getAuthRedirectUrl = (): string => {
    if (typeof window === 'undefined') {
      return '';
    }
    const { origin, pathname, search } = window.location;
    return `${origin}${pathname}${search}`;
  };

  const clearAuthCallbackHash = (): void => {
    if (typeof window === 'undefined') {
      return;
    }
    const { hash, pathname, search } = window.location;
    if (!hash || !isAuthCallbackHash(hash)) {
      return;
    }
    history.replaceState(history.state, '', `${pathname}${search}`);
  };

  const fetchProfile = async (): Promise<UserProfile | null> => {
    const token = state.getAccessToken();
    if (!token) return null;

    try {
      return await api.get<UserProfile>('/users/me', {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });
    } catch {
      // Safe fallback: profile data is optional for core navigation.
      return null;
    }
  };

  const handleAuthChange = (event: AuthChangeEvent, newSession: Session | null): void => {
    state.setAuthEvent(event);
    state.applySession(newSession);

    if (newSession) {
      state.setProfileLoaded(false);
      void fetchProfile()
        .then((result) => {
          if (result) {
            state.mergeProfile(result);
          }
        })
        .catch(() => {
          /* keep existing profile on failure */
        })
        .finally(() => {
          state.setProfileLoaded(true);
        });
    } else {
      state.clearProfile();
      state.setProfileLoaded(false);
    }

    if (event === 'SIGNED_OUT') {
      state.clearError();
    }

    if (event === 'SIGNED_IN') {
      const provider = consumePendingAuthProvider();
      if (provider) {
        void submitAuthCompletedTelemetry(provider);
      }
      clearAuthCallbackHash();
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
      const bypass = resolveAuthBypass(config);
      if (bypass) {
        authBypassEnabled = true;
        const bypassSession = {
          access_token: bypass.token,
          user: bypass.user,
        } as Session;
        state.applySession(bypassSession);
        state.clearProfile();
        state.setProfileLoaded(true);
        state.setInitialized(true);
        state.setLoading(false);
        return NOOP_CLEANUP;
      }

      const supabase = await initSupabase();
      const { data: { subscription } } = supabase.auth.onAuthStateChange(handleAuthChange);
      const { data: { session: resolvedSession } } = await supabase.auth.getSession();

      if (resolvedSession) {
        state.applySession(resolvedSession);
        clearAuthCallbackHash();
      } else {
        state.applySession(null);
      }

      if (resolvedSession) {
        const userProfile = await fetchProfile();
        state.setProfile(userProfile);
        state.setProfileLoaded(true);
      } else {
        state.setProfileLoaded(true);
      }

      state.setInitialized(true);
      state.setLoading(false);

      return () => {
        subscription.unsubscribe();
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
      state.mergeProfile(userProfile);
    }
  };

  const signInWithOAuth = async (provider: OAuthProvider): Promise<void> => {
    if (authBypassEnabled) {
      return;
    }
    const supabase = getSupabase();
    if (!supabase) {
      state.setError('Auth not initialized');
      return;
    }

    state.setLoading(true);
    state.clearError();
    markAuthStarted(provider);

    try {
      const { error: authError } = await supabase.auth.signInWithOAuth({
        provider,
        options: {
          redirectTo: getAuthRedirectUrl(),
        },
      });

      if (authError) {
        throw authError;
      }
    } catch (err) {
      clearPendingAuthProvider();
      const message = err instanceof Error ? err.message : 'Sign in failed';
      state.setError(message);
    } finally {
      state.setLoading(false);
    }
  };

  const signInWithMagicLink = async (email: string): Promise<void> => {
    if (authBypassEnabled) {
      return;
    }
    const supabase = getSupabase();
    if (!supabase) {
      state.setError('Auth not initialized');
      return;
    }

    state.setLoading(true);
    state.clearError();
    markAuthStarted(AUTH_PROVIDER_EMAIL);

    try {
      const { error: authError } = await supabase.auth.signInWithOtp({
        email,
        options: {
          emailRedirectTo: getAuthRedirectUrl(),
        },
      });

      if (authError) {
        throw authError;
      }
    } catch (err) {
      clearPendingAuthProvider();
      const message = err instanceof Error ? err.message : 'Magic link sign in failed';
      state.setError(message);
    } finally {
      state.setLoading(false);
    }
  };

  const signOut = async (): Promise<void> => {
    if (authBypassEnabled) {
      return;
    }
    const supabase = getSupabase();
    if (!supabase) {
      return;
    }

    state.setLoading(true);
    state.clearError();

    try {
      const { error: authError } = await supabase.auth.signOut();
      if (authError) {
        throw authError;
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Sign out failed';
      state.setError(message);
    } finally {
      state.setLoading(false);
    }
  };

  return {
    init,
    refreshProfile,
    signInWithOAuth,
    signInWithMagicLink,
    signOut,
  };
}

const authState = createAuthStateStore();
const authService = createAuthService(authState);

/**
 * Initialize authentication.
 * Sets up Supabase client and auth state listener.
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
 * Sign in with an OAuth provider.
 *
 * @param provider - OAuth provider
 */
export async function signInWithOAuth(provider: OAuthProvider): Promise<void> {
  await authService.signInWithOAuth(provider);
}

export async function signInWithMagicLink(email: string): Promise<void> {
  await authService.signInWithMagicLink(email);
}

/**
 * Sign out the current user.
 */
export async function signOut(): Promise<void> {
  await authService.signOut();
}

/**
 * Get current auth state as a reactive object.
 */
export function useAuth(): {
  user: AuthSignal<User | null>;
  session: AuthSignal<Session | null>;
  profile: AuthSignal<UserProfile | null>;
  profileLoaded: AuthSignal<boolean>;
  loading: AuthSignal<boolean>;
  initialized: AuthSignal<boolean>;
  error: AuthSignal<string | null>;
  authEvent: AuthSignal<AuthChangeEvent | null>;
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
