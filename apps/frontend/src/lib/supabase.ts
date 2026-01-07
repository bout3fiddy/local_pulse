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

    const auth = new GoTrueClient({
      url: `${config.supabase_url}/auth/v1`,
      headers: { apikey: config.supabase_anon_key },
      autoRefreshToken: true,
      persistSession: true,
      detectSessionInUrl: true,
    });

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
