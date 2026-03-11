export type CapabilitiesResult = {
  version: string;
  mode: "read_only";
  tools: string[];
  links: {
    onboarding_url: string;
    website_url: string;
  };
  ingest_directives_version: string;
  submit_events_note: string;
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

export type EventSummaryResult = {
  poster_id: string;
  title: string | null;
  event_datetime: string | null;
  location: string | null;
  venue_city: string | null;
  performers: string[];
  frontend_url: string;
};

export type EventDetailResult = {
  poster_id: string;
  frontend_url: string;
  sections: {
    event?: Record<string, unknown>;
    poster?: {
      poster_id: string | null;
      status: string | null;
      poster_url: string | null;
    };
    performers?: unknown[];
    venue?: Record<string, unknown>;
    media?: unknown[];
    pulse_script?: {
      text: string | null;
      truncated: boolean;
    };
    links?: {
      frontend_url: string;
      event_page_url: string | null;
    };
  };
  available_sections: string[];
};

export type IngestPromptReceipt = {
  prompt_key: string;
  prompt_hash: string;
};

export type IngestDirectivesResult = {
  directives_version: string;
  updated_at: string;
  checksum_sha256: string;
  research_payload_schema_version: string;
  required_first_call: string;
  submission: {
    mode: "cli";
    command: string;
    status_command: string;
    note: string;
  };
  required_artifacts: string[];
  media_selection_rules: string[];
  quality_gates: {
    fatal_blockers: string[];
    warnings: string[];
  };
  guidance: {
    use_web_research: boolean;
    single_event_only: boolean;
    quality_bar: string[];
  };
  prompt_bundle: {
    system: {
      id: string;
      hash: string;
      text: string;
    };
  };
  prompt_receipts_expected: IngestPromptReceipt[];
  apply_request_template: {
    file: string;
    url: string[];
    city: string;
    ticket_url: string;
    title: string;
    datetime: string;
    venue: string;
    venue_city: string;
    context: string;
  };
  prompt_receipts_required: boolean;
  links: {
    onboarding_url: string;
    website_url: string;
  };
};
