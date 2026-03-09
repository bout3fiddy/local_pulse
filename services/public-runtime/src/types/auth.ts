/**
 * Authentication-related type definitions.
 */

/**
 * Auth configuration from /api/auth/config endpoint.
 */
export interface AuthConfig {
  provider: 'workos';
  workos_client_id: string | null;
  redirect_uri: string | null;
  session_cookie_present?: boolean;
  auth_bypass?: boolean;
  auth_bypass_user?: {
    id: string;
    email: string;
  } | null;
  auth_bypass_token?: string | null;
}

/**
 * WorkOS user representation (subset of WorkOS User object).
 */
export interface AuthUser {
  id: string;
  email: string;
  created_at?: string;
  last_sign_in_at?: string | null;
}

/**
 * Session state managed by the auth store.
 */
export interface AuthSession {
  access_token: string;
  expires_at: number; // Unix timestamp in seconds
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
  user: AuthUser | null;
  session: AuthSession | null;
  profile: UserProfile | null;
  profileLoaded: boolean;
  loading: boolean;
  initialized: boolean;
  error: string | null;
}
