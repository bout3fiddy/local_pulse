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
import { invalidateEventDetailsByEntity } from '@/lib/cache/eventDetails';

const [user, setUser] = createSignal<User | null>(null);
const [session, setSession] = createSignal<Session | null>(null);
const [profile, setProfile] = createSignal<UserProfile | null>(null);
const [profileLoaded, setProfileLoaded] = createSignal(false);
const [loading, setLoading] = createSignal(true);
const [initialized, setInitialized] = createSignal(false);
const [error, setError] = createSignal<string | null>(null);
const [authEvent, setAuthEvent] = createSignal<AuthChangeEvent | null>(null);
const AUTH_PROVIDER_EMAIL = 'email';
let pendingAuthProvider: string | null = null;
let authBypassEnabled = false;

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

function markAuthStarted(provider: string): void {
  pendingAuthProvider = provider;
  void submitAuthStartedTelemetry(provider);
}

function clearPendingAuthProvider(): void {
  pendingAuthProvider = null;
}

function consumePendingAuthProvider(): string | null {
  const provider = pendingAuthProvider;
  pendingAuthProvider = null;
  return provider;
}

function getAuthRedirectUrl(): string {
  if (typeof window === 'undefined') {
    return '';
  }
  const { origin, pathname, search } = window.location;
  return `${origin}${pathname}${search}`;
}

function clearAuthCallbackHash(): void {
  if (typeof window === 'undefined') {
    return;
  }
  const { hash, pathname, search } = window.location;
  if (!hash) {
    return;
  }
  if (!isAuthCallbackHash(hash)) {
    return;
  }
  history.replaceState(history.state, '', `${pathname}${search}`);
}

/**
 * Fetch user profile from the backend.
 */
async function fetchProfile(): Promise<UserProfile | null> {
  const currentSession = session();
  if (!currentSession) return null;

  try {
    return await api.get<UserProfile>('/users/me', {
      headers: {
        Authorization: `Bearer ${currentSession.access_token}`,
      },
    });
  } catch {
    // Safe fallback: profile data is optional for core navigation.
    return null;
  }
}

/**
 * Handle auth state changes from Supabase.
 */
function handleAuthChange(event: AuthChangeEvent, newSession: Session | null): void {
  setAuthEvent(event);
  setSession(newSession);
  setUser(newSession?.user ?? null);

  if (newSession) {
    setProfileLoaded(false);
    fetchProfile()
      .then((result) => {
        if (result) {
          setProfile((prev) => {
            if (!prev) return result;
            const avatarPathChanged = prev.avatar_path !== result.avatar_path;
            const avatarUrl = avatarPathChanged ? result.avatar_url : prev.avatar_url ?? result.avatar_url;
            return { ...result, avatar_url: avatarUrl };
          });
        }
      })
      .catch(() => {
        /* keep existing profile on failure */
      })
      .finally(() => {
        setProfileLoaded(true);
      });
  } else {
    setProfile(null);
    setProfileLoaded(false);
  }

  if (event === 'SIGNED_OUT') {
    setError(null);
  }

  if (event === 'SIGNED_IN') {
    const provider = consumePendingAuthProvider();
    if (provider) {
      void submitAuthCompletedTelemetry(provider);
    }
    clearAuthCallbackHash();
  }
}

/**
 * Initialize authentication.
 * Sets up Supabase client and auth state listener.
 *
 * @returns Cleanup function
 */
export async function initAuth(): Promise<() => void> {
  if (initialized()) {
    return () => {};
  }

  setLoading(true);
  setError(null);
  setProfileLoaded(false);

  try {
    const config = await getAuthConfig();
    const bypass = resolveAuthBypass(config);
    if (bypass) {
      authBypassEnabled = true;
      const bypassSession = {
        access_token: bypass.token,
        user: bypass.user,
      } as Session;
      setSession(bypassSession);
      setUser(bypass.user);
      setProfile(null);
      setProfileLoaded(true);
      setInitialized(true);
      setLoading(false);
      return () => {};
    }

    const supabase = await initSupabase();
    const { data: { subscription } } = supabase.auth.onAuthStateChange(handleAuthChange);
    const { data: { session: currentSession } } = await supabase.auth.getSession();
    setSession(currentSession);
    setUser(currentSession?.user ?? null);
    if (currentSession) {
      clearAuthCallbackHash();
    }

    if (currentSession) {
      const userProfile = await fetchProfile();
      setProfile(userProfile);
      setProfileLoaded(true);
    } else {
      setProfileLoaded(true);
    }

    setInitialized(true);
    setLoading(false);

    return () => {
      subscription.unsubscribe();
    };
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Failed to initialize auth';
    setError(message);
    setLoading(false);
    setInitialized(true);
    return () => {};
  }
}

export async function refreshProfile(): Promise<void> {
  const userProfile = await fetchProfile();
  if (userProfile) {
    setProfile((prev) => {
      if (!prev) return userProfile;
      const avatarPathChanged = prev.avatar_path !== userProfile.avatar_path;
      const avatarUrl = avatarPathChanged ? userProfile.avatar_url : prev.avatar_url ?? userProfile.avatar_url;
      return { ...userProfile, avatar_url: avatarUrl };
    });
    invalidateEventDetailsByEntity('curator', userProfile.id);
  }
}

/**
 * Sign in with an OAuth provider.
 *
 * @param provider - OAuth provider
 */
export async function signInWithOAuth(provider: OAuthProvider): Promise<void> {
  if (authBypassEnabled) {
    return;
  }
  const supabase = getSupabase();
  if (!supabase) {
    setError('Auth not initialized');
    return;
  }

  setLoading(true);
  setError(null);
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
    setError(message);
  } finally {
    setLoading(false);
  }
}

export async function signInWithMagicLink(email: string): Promise<void> {
  if (authBypassEnabled) {
    return;
  }
  const supabase = getSupabase();
  if (!supabase) {
    setError('Auth not initialized');
    return;
  }

  setLoading(true);
  setError(null);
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
    setError(message);
  } finally {
    setLoading(false);
  }
}

/**
 * Sign out the current user.
 */
export async function signOut(): Promise<void> {
  if (authBypassEnabled) {
    return;
  }
  const supabase = getSupabase();
  if (!supabase) {
    return;
  }

  setLoading(true);
  setError(null);

  try {
    const { error: authError } = await supabase.auth.signOut();
    if (authError) {
      throw authError;
    }
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Sign out failed';
    setError(message);
  } finally {
    setLoading(false);
  }
}

/**
 * Get current auth state as a reactive object.
 */
export function useAuth(): {
  user: typeof user;
  session: typeof session;
  profile: typeof profile;
  profileLoaded: typeof profileLoaded;
  loading: typeof loading;
  initialized: typeof initialized;
  error: typeof error;
  authEvent: typeof authEvent;
  refreshProfile: () => Promise<void>;
  isAuthenticated: () => boolean;
} {
  return {
    user,
    session,
    profile,
    profileLoaded,
    loading,
    initialized,
    error,
    authEvent,
    refreshProfile,
    isAuthenticated: () => !!user(),
  };
}

/**
 * Get access token for API requests.
 *
 * @returns Access token or null if not authenticated
 */
export function getAccessToken(): string | null {
  return session()?.access_token ?? null;
}
