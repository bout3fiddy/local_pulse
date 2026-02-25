import { useSyncExternalStore } from 'react';
import type { AuthChangeEvent, Session, User } from '@supabase/auth-js';
import { GoTrueClient } from '@supabase/auth-js';
import { apiGet } from '@/lib/api';

interface AuthConfig {
  supabase_url?: string | null;
  supabase_anon_key?: string | null;
  auth_bypass?: boolean;
  auth_bypass_user?: { id: string; email: string };
  auth_bypass_token?: string;
}

export interface AdminAuthState {
  user: User | null;
  session: Session | null;
  loading: boolean;
  error: string | null;
}

const listeners = new Set<() => void>();
let state: AdminAuthState = {
  user: null,
  session: null,
  loading: true,
  error: null,
};
let authClient: GoTrueClient | null = null;
let initPromise: Promise<void> | null = null;

function emitChange(): void {
  listeners.forEach((listener) => listener());
}

function setState(next: Partial<AdminAuthState>): void {
  state = { ...state, ...next };
  emitChange();
}

export function getAdminAuthState(): AdminAuthState {
  return state;
}

export function subscribeAdminAuth(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useAdminAuth(): AdminAuthState {
  return useSyncExternalStore(subscribeAdminAuth, getAdminAuthState, getAdminAuthState);
}

async function getAuthConfig(): Promise<AuthConfig> {
  return apiGet<AuthConfig>('/api/auth/config');
}

function buildBypassSession(config: AuthConfig): Session | null {
  if (!config.auth_bypass || !config.auth_bypass_user || !config.auth_bypass_token) {
    return null;
  }
  return {
    access_token: config.auth_bypass_token,
    user: {
      id: config.auth_bypass_user.id,
      email: config.auth_bypass_user.email,
    } as User,
  } as Session;
}

function getAuthInitErrorMessage(err: unknown): string {
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return 'Unable to initialize admin auth';
}

export async function initAdminAuth(): Promise<void> {
  if (initPromise) return initPromise;

  initPromise = (async () => {
    setState({ loading: true, error: null });
    try {
      const config = await getAuthConfig();

      const bypassSession = buildBypassSession(config);
      if (bypassSession) {
        setState({ session: bypassSession, user: bypassSession.user ?? null, error: null });
        return;
      }

      if (!config.supabase_url || !config.supabase_anon_key) {
        setState({
          error: 'Supabase auth configuration missing',
          session: null,
          user: null,
        });
        return;
      }

      authClient = new GoTrueClient({
        url: `${config.supabase_url}/auth/v1`,
        headers: { apikey: config.supabase_anon_key },
        autoRefreshToken: true,
        persistSession: true,
        detectSessionInUrl: true,
      });

      await authClient.initialize();
      const {
        data: { session: currentSession },
      } = await authClient.getSession();
      setState({ session: currentSession ?? null, user: currentSession?.user ?? null, error: null });

      authClient.onAuthStateChange((_event: AuthChangeEvent, newSession: Session | null) => {
        setState({ session: newSession, user: newSession?.user ?? null });
      });
    } catch (err) {
      setState({
        error: getAuthInitErrorMessage(err),
        session: null,
        user: null,
      });
      authClient = null;
      initPromise = null;
    } finally {
      setState({ loading: false });
    }
  })();

  return initPromise;
}

export async function signInWithGoogle(): Promise<void> {
  if (!authClient) return;
  const redirectTo =
    typeof window === 'undefined' ? undefined : `${window.location.origin}${window.location.pathname}`;
  await authClient.signInWithOAuth({
    provider: 'google',
    options: redirectTo ? { redirectTo } : undefined,
  });
}

export async function signOut(): Promise<void> {
  // Handle auth bypass mode (no authClient)
  if (!authClient) {
    // Clear the bypass session state
    setState({ session: null, user: null, loading: false, error: null });
    // Reload to return to login screen
    window.location.reload();
    return;
  }
  await authClient.signOut();
}

export function getAccessToken(): string | null {
  return state.session?.access_token ?? null;
}
