import { GoTrueClient } from '@supabase/auth-js';
import type { AuthConfig } from '@/types/auth';
import { api } from '@/lib/api';
import { addPreconnect } from '@/utils/resourceHints';

export interface SupabaseAuthClient {
  auth: GoTrueClient;
}

let client: SupabaseAuthClient | null = null;
let initPromise: Promise<SupabaseAuthClient> | null = null;
let authConfigPromise: Promise<AuthConfig> | null = null;
let bootstrapAuthHash: string | null = null;
const AUTH_HASH_KEYS = [
  'access_token=',
  'refresh_token=',
  'expires_at=',
  'expires_in=',
  'token_type=',
  'provider_token=',
  'error=',
];

function looksLikeAuthHash(hash: string): boolean {
  const normalized = hash.startsWith('#') ? hash.slice(1) : hash;
  return AUTH_HASH_KEYS.some((key) => normalized.includes(key));
}

function readBootstrapAuthHash(): string | null {
  if (typeof window === 'undefined') {
    return null;
  }
  const globalWindow = window as Window & { __LP_AUTH_HASH__?: string };
  if (!bootstrapAuthHash && globalWindow.__LP_AUTH_HASH__) {
    bootstrapAuthHash = globalWindow.__LP_AUTH_HASH__;
    delete globalWindow.__LP_AUTH_HASH__;
  }
  return bootstrapAuthHash;
}

function getSupabaseStorageKey(supabaseUrl: string): string | null {
  try {
    const host = new URL(supabaseUrl).hostname;
    const projectRef = host.split('.')[0];
    if (!projectRef) {
      return null;
    }
    return `sb-${projectRef}-auth-token`;
  } catch {
    return null;
  }
}

function parseSessionFromHash(hash: string): { access_token: string; refresh_token: string } | null {
  if (!hash || !looksLikeAuthHash(hash)) {
    return null;
  }
  const normalized = hash.startsWith('#') ? hash.slice(1) : hash;
  const params = new URLSearchParams(normalized);
  const accessToken = params.get('access_token');
  const refreshToken = params.get('refresh_token');
  if (!accessToken || !refreshToken) {
    return null;
  }
  return { access_token: accessToken, refresh_token: refreshToken };
}

function clearAuthHash(): void {
  if (typeof window === 'undefined') {
    return;
  }
  const { pathname, search } = window.location;
  history.replaceState(history.state, '', `${pathname}${search}`);
}

export async function getAuthConfig(): Promise<AuthConfig> {
  if (!authConfigPromise) {
    authConfigPromise = api.get<AuthConfig>('/auth/config');
  }
  return authConfigPromise;
}

export async function initSupabase(): Promise<SupabaseAuthClient> {
  if (client) {
    return client;
  }

  if (initPromise) {
    return initPromise;
  }

  initPromise = (async () => {
    const config = await getAuthConfig();

    if (!config.supabase_url || !config.supabase_anon_key) {
      throw new Error('Invalid auth configuration: missing Supabase credentials');
    }

    addPreconnect(config.supabase_url);
    const preInitHash =
      readBootstrapAuthHash() ?? (typeof window !== 'undefined' ? window.location.hash : '');
    const storageKey = getSupabaseStorageKey(config.supabase_url);

    const auth = new GoTrueClient({
      url: `${config.supabase_url}/auth/v1`,
      headers: { apikey: config.supabase_anon_key },
      autoRefreshToken: true,
      persistSession: true,
      detectSessionInUrl: true,
      ...(storageKey ? { storageKey } : {}),
    });

    await auth.initialize();
    const { data: { session: currentSession } } = await auth.getSession();
    if (!currentSession) {
      const fallbackHash = preInitHash;
      const fallbackSession = parseSessionFromHash(fallbackHash);
      if (fallbackSession) {
        await auth.setSession(fallbackSession);
        clearAuthHash();
      }
    }

    client = {
      auth,
    };

    return client;
  })();

  return initPromise;
}

export function getSupabase(): SupabaseAuthClient | null {
  return client;
}

export function requireSupabase(): SupabaseAuthClient {
  if (!client) {
    throw new Error('Supabase client not initialized. Call initSupabase() first.');
  }
  return client;
}
