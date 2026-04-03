export type CliInfoResult = {
  version: string;
  mode: "read_write";
  surface: "rest";
  ingest_directives_version: string;
  links: {
    onboarding_url: string;
    website_url: string;
  };
};

export type SearchEventCard = {
  poster_id: string;
  title: string | null;
  event_datetime: string | null;
  location: string | null;
  venue_name: string | null;
  venue_city: string | null;
  genres: string[] | null;
  frontend_url: string;
};

export type SearchEventsResult = {
  results: SearchEventCard[];
  cursor: number;
  next_cursor: number | null;
};

export const DRAFT_STATUSES = ["uploading", "processing", "ready", "failed"] as const;
export type DraftStatus = (typeof DRAFT_STATUSES)[number];

export type DraftListItem = {
  id: string;
  status: DraftStatus;
  error_message: string | null;
  metadata: { event_title?: string; venue_name?: string; poster_id?: string } | null;
  created_at: string;
  updated_at: string;
};

// ---------------------------------------------------------------------------
// Edit types
// ---------------------------------------------------------------------------

export type EditableEventFields = {
  title: string | null;
  description: string | null;
  event_datetime: string | null;
  event_datetimes: string[] | null;
  location: string | null;
  ticketing_url: string | null;
  pricing: Record<string, unknown> | null;
  is_cancelled: boolean;
  is_sold_out: boolean;
  is_postponed: boolean;
  atmosphere_tags: string[] | null;
  genre_tags: string[] | null;
  vibe_tags: string[] | null;
  type_tags: string[] | null;
  event_type: string | null;
  overall_theme: string | null;
  venue_city: string | null;
  description_paragraphs: string[] | null;
  lineup_text: string | null;
  embed_urls: Array<{ url: string; platform: string; context?: string }> | null;
};

export type EditableEntity = {
  entity_id: string | number;
  name: string;
  entity_type: string;
  description: string | null;
  event_role: string | null;
  social_media: Record<string, string> | null;
};

export type EditableMediaItem = {
  id: string;
  poster_id: string;
  media_type: string;
  sort_order: number;
  is_primary: boolean;
  media_url: string | null;
  preview_url: string | null;
};

export type EditableResult = {
  poster_id: string;
  event: EditableEventFields;
  entities: EditableEntity[];
  media: EditableMediaItem[];
  endpoints: Record<string, string>;
};
