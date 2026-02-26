/**
 * Authentication-related type definitions.
 */

import type { User as SupabaseUser, Session } from '@supabase/auth-js';

/**
 * Auth configuration from /api/auth/config endpoint.
 */
export interface AuthConfig {
  provider: 'supabase';
  supabase_url: string;
  supabase_anon_key: string;
  auth_bypass?: boolean;
  auth_bypass_user?: {
    id: string;
    email: string;
  } | null;
  auth_bypass_token?: string | null;
}

/**
 * A liked poster from the user's profile.
 */
export interface LikedPoster {
  poster_id: string;
  title: string | null;
  event_datetime: string | null;
  location: string | null;
  liked_at: string;
}

/**
 * User profile from /api/users/me endpoint.
 */
export interface UserProfile {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  avatar_path?: string | null;
  onboarding_prompted_at?: string | null;
  cities: string[];
  likes_count: number;
  likes: LikedPoster[];
}

/**
 * Auth state for the application.
 */
export interface AuthState {
  user: SupabaseUser | null;
  session: Session | null;
  profile: UserProfile | null;
  profileLoaded: boolean;
  loading: boolean;
  initialized: boolean;
  error: string | null;
}

/**
 * Supported OAuth providers.
 */
export type OAuthProvider = 'google' | 'spotify';
