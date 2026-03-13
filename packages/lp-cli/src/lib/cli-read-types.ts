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
