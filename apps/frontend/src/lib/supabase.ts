import { GoTrueClient } from '@supabase/auth-js';
import { PostgrestClient } from '@supabase/postgrest-js';
import { StorageClient } from '@supabase/storage-js';
import type { AuthConfig } from '@/types/auth';
import { api } from './api';
import { addPreconnect } from '@/utils/resourceHints';

export interface SupabaseLiteClient {
  auth: GoTrueClient;
  from: PostgrestClient['from'];
  storage: StorageClient;
}

let client: SupabaseLiteClient | null = null;
let initPromise: Promise<SupabaseLiteClient> | null = null;
let clientConfig: AuthConfig | null = null;

async function fetchAuthConfig(): Promise<AuthConfig> {
  return api.get<AuthConfig>('/auth/config');
}

export async function initSupabase(): Promise<SupabaseLiteClient> {
  if (client) {
    return client;
  }

  if (initPromise) {
    return initPromise;
  }

  initPromise = (async () => {
    const config = await fetchAuthConfig();

    if (!config.supabase_url || !config.supabase_anon_key) {
      throw new Error('Invalid auth configuration: missing Supabase credentials');
    }

    clientConfig = config;
    addPreconnect(config.supabase_url);

    const headers = {
      apikey: config.supabase_anon_key,
      Authorization: `Bearer ${config.supabase_anon_key}`,
    };

    const auth = new GoTrueClient({
      url: `${config.supabase_url}/auth/v1`,
      headers: { apikey: config.supabase_anon_key },
      autoRefreshToken: true,
      persistSession: true,
      detectSessionInUrl: true,
    });

    const postgrest = new PostgrestClient(`${config.supabase_url}/rest/v1`, {
      headers,
    });

    const storage = new StorageClient(`${config.supabase_url}/storage/v1`, headers);

    client = {
      auth,
      from: postgrest.from.bind(postgrest),
      storage,
    };

    return client;
  })();

  return initPromise;
}

export function getSupabase(): SupabaseLiteClient | null {
  return client;
}

export function getSupabaseConfig(): AuthConfig | null {
  return clientConfig;
}

export function requireSupabaseConfig(): AuthConfig {
  if (!clientConfig) {
    throw new Error('Supabase config not initialized. Call initSupabase() first.');
  }
  return clientConfig;
}

export function requireSupabase(): SupabaseLiteClient {
  if (!client) {
    throw new Error('Supabase client not initialized. Call initSupabase() first.');
  }
  return client;
}
