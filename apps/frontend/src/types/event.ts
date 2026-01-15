/**
 * Event-related type definitions.
 *
 * These types mirror the Python Pydantic models in apps/frontend/models.py
 * for type-safe API communication.
 */

/**
 * Entity (performer or venue) with enrichment data.
 */
export interface Entity {
  entity_id: string | number;
  name: string;
  entity_type: string;
  confidence: number | null;
  is_musical: boolean;
  description: string | null;
  event_role: string | null;
  social_media: Record<string, string> | null;
  google_places: GooglePlacesData | null;
  spotify: SpotifyData | null;
  soundcloud: SoundCloudData | null;
  google_kg: Record<string, unknown> | null;
  enriched_at: string | null;
}

/**
 * Google Places data for venues.
 */
export interface AddressComponent {
  longText?: string;
  longName?: string;
  long_name?: string;
  shortText?: string;
  shortName?: string;
  short_name?: string;
  types?: string[];
}

export interface GooglePlacesData {
  place_id?: string;
  name?: string;
  address?: string;
  formattedAddress?: string;
  formatted_address?: string;
  google_maps_uri?: string;
  city?: string;
  country?: string;
  website?: string;
  addressComponents?: AddressComponent[];
  address_components?: AddressComponent[];
  rating?: number;
  user_ratings_total?: number;
  opening_hours?: {
    weekday_text?: string[];
  };
  geometry?: {
    location?: {
      lat: number;
      lng: number;
    };
  };
}

/**
 * Spotify data for performers.
 */
export interface SpotifyData {
  spotify_id?: string;
  name?: string;
  url?: string;
  uri?: string;
  genres?: string[];
  popularity?: number;
  followers?: number;
  images?: Array<{
    url: string;
    width: number;
    height: number;
  }>;
  external_urls?: {
    spotify?: string;
  };
  top_tracks?: Array<{
    name: string;
    preview_url?: string;
  }>;
  albums?: Array<{
    id: string;
    name: string;
  }>;
}

/**
 * SoundCloud data for performers.
 */
export interface SoundCloudData {
  url?: string;
  permalink?: string;
  user_id?: number | string;
  user_urn?: string;
  username?: string;
  full_name?: string;
  followers_count?: number;
  track_count?: number;
  playlist_count?: number;
  public_favorites_count?: number;
  reposts_count?: number;
  description?: string;
  city?: string;
  country?: string;
  website?: string;
  avatar_url?: string;
  embed?: {
    url?: string;
    height?: number;
    width?: string;
  };
  top_tracks?: Array<{
    title?: string;
    genre?: string;
    permalink_url?: string;
  }>;
  match_confidence?: string;
  match_score?: number;
}

/**
 * Event information.
 */
export interface Event {
  event_id: string | number;
  title: string;
  description: string | null;
  schedule: string[] | null;
  event_datetime: string | null;
  event_datetimes: string[] | null;
  location: string | null;
  performers: string[] | null;
  pricing: unknown;
  event_page_url: string | null;
  is_recurring: boolean;
  recurrence_pattern: string | null;
  is_cancelled: boolean;
  is_sold_out: boolean;
  is_postponed: boolean;
  is_multi_day: boolean;
  is_series_instance: boolean;
  series_name: string | null;
  overall_theme?: string | null;
  genres?: string[] | null;
  moods?: string[] | null;
}

export interface PricingSummary {
  free?: boolean;
  amount?: number;
  min?: number;
  max?: number;
  currency?: string;
}

export interface CuratorProfile {
  curator_id: string | null;
  display_name: string | null;
  avatar_url: string | null;
  instagram_url?: string | null;
  website_url?: string | null;
}

export interface ArtistCredit {
  name: string;
  slug: string;
  role?: string | null;
  instagram_url?: string | null;
  website_url?: string | null;
}

/**
 * Poster with vision analysis.
 */
export interface Poster {
  poster_id: string;
  file_path: string;
  status: string;
  poster_text: string | null;
  overall_theme: string | null;
  visual_style: string | null;
  atmosphere: string | null;
  atmosphere_tags: string[] | null;
  target_audience: string | null;
  audience_tags: string[] | null;
  website_url: string | null;
  website_source: string | null;
  user_provided_urls: string[] | null;
  ticketing_url: string | null;
  vision_status: string | null;
  vision_completed_at: string | null;
  enriched_at: string | null;
  uploaded_by?: string | null;
  compiled_pulse_script: string | null;
  curator?: CuratorProfile | null;
  artist_credits?: ArtistCredit[] | null;
}

export interface PosterMedia {
  id: string;
  poster_id: string;
  media_type: 'image' | 'video';
  storage_path: string | null;
  preview_path: string | null;
  sort_order: number;
  is_primary: boolean;
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
  media_url: string | null;
  preview_url: string | null;
}

export interface EventDetail {
  poster: Poster;
  event: Event;
  performers: Entity[];
  venue: Entity | null;
  poster_url: string;
  poster_media: PosterMedia[];
}

export interface EventSummary {
  poster_id: string;
  title: string;
  schedule: string[] | null;
  event_datetime: string | null;
  event_datetimes: string[] | null;
  location: string | null;
  venue_name: string | null;
  venue_city: string | null;
  venue_maps_url: string | null;
  performers: string[] | null;
  genres?: string[] | null;
  pricing: PricingSummary | null;
  overall_theme: string | null;
  atmosphere: string | null;
  atmosphere_tags: string[] | null;
  event_type: string | null;
  poster_url: string;
  poster_media: PosterMedia[];
  is_recurring: boolean;
  recurrence_pattern: string | null;
  is_multi_day: boolean;
  is_series_instance: boolean;
  series_name: string | null;
  is_rejected: boolean;
  rejection_reason: string | null;
  rejection_details: string | null;
  published?: boolean;
}

/**
 * Paginated events response from GET /api/events.
 *
 * Uses cursor-based pagination with has_more flag.
 * count = number of events in current response (not total in database).
 */
export interface EventsResponse {
  events: EventSummary[];
  count: number;
  has_more: boolean;
}

/**
 * Query parameters for GET /api/events.
 */
export interface EventsQuery {
  city?: string;
  event_type?: string;
  genre?: string;
  venue?: string;
  limit?: number;
  offset?: number;
}
