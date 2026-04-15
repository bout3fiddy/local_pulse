/**
 * Event-related type definitions.
 *
 * These types mirror the Python Pydantic models in services/public-runtime/models.py
 * for type-safe API communication.
 */

/**
 * User-supplied entity (person or place) associated with an event.
 */
import type { EntityLink } from "@/pages/publish/eventDraftTypes";
export type { EntityLink };

export interface Entity {
  entity_id: string | number;
  name: string;
  entity_type: string;
  description: string | null;
  event_role: string | null;
  links: EntityLink[] | null;
}

/**
 * A single (start, stop?) occurrence tuple. Multi-date events are multiple ranges.
 * Mirrors src/local_pulse/ingestion/core/event_draft_data.py:DateRange.
 */
export interface EventDateRange {
  start: string;
  stop?: string | null;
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
  /**
   * Canonical (start, stop?) occurrence list. event_datetime and event_datetimes
   * above are derived projections (first start, all starts) that lose stop times.
   * May be null for legacy events stored before the ranges column was populated.
   */
  event_datetime_ranges?: EventDateRange[] | null;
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
  event_type?: string | null;
  moods?: string[] | null;
  description_paragraphs?: string[] | null;
  tags?: string[] | null;
  lineup_text?: string | null;
  embed_urls?: Array<{ url: string; platform: string; context?: string }> | null;
}

export interface PricingSummary {
  free?: boolean;
  amount?: number;
  min?: number;
  max?: number;
  currency?: string;
}

/**
 * Poster with vision analysis.
 */
export interface Poster {
  poster_id: string;
  file_path?: string | null;
  status: string;
  poster_text: string | null;
  visual_style: string | null;
  atmosphere: string | null;
  tags: string[] | null;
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
}

export interface PosterMedia {
  id: string;
  poster_id: string;
  media_type: 'image' | 'video';
  storage_path?: string | null;
  preview_path?: string | null;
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
  poster_url: string;
  poster_media: PosterMedia[];
  entities: Entity[];
  venue_name: string | null;
  venue_city: string | null;
  venue_maps_url: string | null;
}

export interface EventSummary {
  poster_id: string;
  title: string;
  schedule: string[] | null;
  event_datetime: string | null;
  event_datetimes: string[] | null;
  venue_name: string | null;
  venue_city: string | null;
  venue_maps_url: string | null;
  performers: string[] | null;
  pricing: PricingSummary | null;
  tags: string[] | null;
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
  window_start?: string;
}
