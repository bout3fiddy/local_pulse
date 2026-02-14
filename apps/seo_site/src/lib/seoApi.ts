import {
  DEFAULT_FRONTEND_API_URL,
  FRONTEND_PROXY_ERROR_MESSAGE,
} from "./constants";

export interface SeoMetadata {
  title: string;
  description: string;
  canonical_path: string;
  canonical_url: string;
  image_url?: string | null;
  image_alt?: string | null;
  event_datetime_iso?: string | null;
  event_datetime_display?: string | null;
  venue_name?: string | null;
  venue_address?: string | null;
  ticket_url?: string | null;
  performers?: string[];
  json_ld?: string | null;
}

export interface SeoEventPoster {
  poster_id: string;
  poster_text?: string | null;
  compiled_pulse_script?: string | null;
}

export interface SeoEventEntity {
  name?: string | null;
}

export interface SeoEventVenue {
  name?: string | null;
  google_places?: {
    address?: string | null;
    formattedAddress?: string | null;
    city?: string | null;
  } | null;
}

export interface SeoEventCore {
  title?: string | null;
  description?: string | null;
  event_datetime?: string | null;
  event_datetimes?: string[] | null;
  location?: string | null;
  performers?: string[] | null;
  event_page_url?: string | null;
  is_sold_out?: boolean;
  is_cancelled?: boolean;
  is_postponed?: boolean;
}

export interface SeoEventDetailPayload {
  poster: SeoEventPoster;
  event: SeoEventCore;
  performers?: SeoEventEntity[];
  venue?: SeoEventVenue | null;
  poster_url?: string | null;
}

export interface SeoEventPayload {
  canonical_path: string;
  metadata: SeoMetadata;
  event_detail: SeoEventDetailPayload;
}

interface SeoEventFetchOptions {
  eventSlug: string;
  citySlug?: string | null;
}

interface SeoEventFetchResult {
  status: number;
  payload: SeoEventPayload | null;
}

const FORWARDED_HEADERS = ["cache-control", "content-type", "location"];
const JSON_REQUEST_HEADERS = {
  Accept: "application/json",
};

export function normalizePath(path: string): string {
  if (!path) return "/";
  const normalized = path.endsWith("/") && path.length > 1 ? path.slice(0, -1) : path;
  return normalized || "/";
}

function frontendApiBaseUrl(): string {
  const configured = process.env.FRONTEND_API_URL?.trim();
  if (!configured) return DEFAULT_FRONTEND_API_URL;
  return configured.replace(/\/+$/, "");
}

function frontendUrl(path: string): string {
  if (path.startsWith("/")) {
    return `${frontendApiBaseUrl()}${path}`;
  }
  return `${frontendApiBaseUrl()}/${path}`;
}

export async function fetchSeoEventBySlug(
  options: SeoEventFetchOptions,
): Promise<SeoEventFetchResult> {
  const cityParam = options.citySlug
    ? `?city_slug=${encodeURIComponent(options.citySlug)}`
    : "";
  const url = frontendUrl(`/api/seo/events/${encodeURIComponent(options.eventSlug)}${cityParam}`);

  try {
    const response = await fetch(url, {
      headers: JSON_REQUEST_HEADERS,
    });
    if (response.status === 404) {
      return {
        status: 404,
        payload: null,
      };
    }
    if (!response.ok) {
      return {
        status: response.status,
        payload: null,
      };
    }

    const payload = (await response.json()) as SeoEventPayload;
    return {
      status: 200,
      payload,
    };
  } catch {
    return {
      status: 502,
      payload: null,
    };
  }
}

export async function proxyFrontendPath(path: string): Promise<Response> {
  try {
    const response = await fetch(frontendUrl(path), {
      redirect: "manual",
    });

    const headers = new Headers();
    for (const headerName of FORWARDED_HEADERS) {
      const headerValue = response.headers.get(headerName);
      if (headerValue) {
        headers.set(headerName, headerValue);
      }
    }

    const body = await response.arrayBuffer();
    return new Response(body, {
      status: response.status,
      headers,
    });
  } catch {
    return new Response(FRONTEND_PROXY_ERROR_MESSAGE, {
      status: 502,
      headers: {
        "content-type": "text/plain; charset=utf-8",
      },
    });
  }
}
