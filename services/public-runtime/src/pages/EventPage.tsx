import {
  Show,
  For,
  createEffect,
  createMemo,
  createResource,
  createSignal,
  onCleanup,
} from "solid-js";
import { useParams, useNavigate, A } from "@solidjs/router";
import type {
  EventDetail,
  EventSummary,
  PosterMedia,
} from "@/types/event";
import {
  fetchEventDetail,
  fetchEventDetailBySlug,
  fetchEvents,
  addEntity,
  patchEntity,
  removeEntity,
} from "@/lib/api/events";
import EntitySheet from "@/components/publish/EntitySheet";
import { getAccessToken, useAuth } from "@/stores/auth";
import {
  createEventSummaryFromDetail,
  createEventPath,
  formatEventType,
} from "@/utils/event";
import { createCitySlug } from "@/utils/eventSlug";
import { formatPricingPayload, CURRENCY_SYMBOLS } from "@/utils/pricing";
import type { PricingPayload } from "@/utils/pricing";
import {
  formatFullDate as formatFullDateUtil,
  fromDatetimeLocalValue,
  formatShortDate as formatShortDateUtil,
  toDatetimeLocalValue,
} from "@/utils/date";
import { Header, Footer } from "@/components/layout";
import CompassIcon from "@/components/ui/CompassIcon";
import DateBadge from "@/components/ui/DateBadge";
import TodayBadge from "@/components/ui/TodayBadge";
import { createTodayStatus } from "@/hooks/createTodayStatus";
import PosterMediaGallery from "@/components/PosterMediaGallery";
import { shareEventLink } from "@/utils/share";
import CalendarModal from "@/components/CalendarModal";
import LikeButton from "@/components/LikeButton";
import { AutocompleteInput, type AutocompleteSuggestion, ErrorMessage, Spinner } from "@/components/ui";
import { showError, showSuccess } from "@/lib/toast/runtime";
import { clearEventListCache } from "@/lib/cache/eventListCache";
import { checkCanEdit, fetchVenueSuggestions, type VenueSuggestion } from "@/lib/api";
import {
  normalizeRichTextParagraph,
  renderInlineMarkdown,
} from "./eventPageRichText";
import { formatEventTimeRange } from "./eventPageTime";
import {
  SPOTIFY_URL_RE,
  SOUNDCLOUD_URL_RE,
  YOUTUBE_URL_RE,
  buildSpotifyEmbedUrl,
  buildSoundCloudEmbedUrl,
  buildYouTubeEmbedUrl,
  extractEmbedUrls,
  detectEmbedPlatform,
  resolveToEmbedUrl,
  mergeEmbedsForSave,
} from "./eventPageEmbeds";
import { useEventPageEditSession } from "./useEventPageEditSession";
import { usePageTitle } from "@/hooks/usePageTitle";

// ---- Date formatting (thin wrappers around utils/date) ----

function formatFullDate(datetime: string | null): string | null {
  if (!datetime) return null;
  try {
    return formatFullDateUtil(datetime);
  } catch {
    return null;
  }
}

function formatTimeRange(datetime: string | null): string | null {
  return formatEventTimeRange(datetime);
}

function formatShortDate(datetime: string | null): string | null {
  if (!datetime) return null;
  const result = formatShortDateUtil(datetime);
  return result || null;
}

// ---- Venue / URL helpers ----

/** Build a Google Maps search URL from venue name + city. */
function buildGoogleMapsSearchUrl(
  venueName: string,
  city?: string | null,
): string {
  const q = city ? `${venueName}, ${city}` : venueName;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

const DANGEROUS_SCHEMES = ["javascript:", "data:", "vbscript:"];

function safeUrl(url: string): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  const lower = trimmed.toLowerCase().replace(/\s/g, "");
  if (DANGEROUS_SCHEMES.some((s) => lower.startsWith(s))) return null;
  return trimmed;
}

// ---- Tags from EventDetail ----

export function collectEventTags(detail: EventDetail): string[] {
  const tags = detail.event.tags ?? [];
  return tags.filter((t) => !!t).slice(0, 6);
}

// ---- About text: extract from structured enrichment fields ----

/**
 * Extract description paragraphs from structured event data.
 * Returns all paragraphs — caller picks paragraph[0] for hero, paragraph[1+] for about.
 */
function extractAboutParagraphs(detail: EventDetail): string[] {
  const paragraphs: string[] = [];

  // Hero description from structured event data
  if (detail.event.description) {
    paragraphs.push(normalizeRichTextParagraph(detail.event.description));
  }

  // Additional paragraphs from structured data
  if (detail.event.description_paragraphs) {
    for (const p of detail.event.description_paragraphs) {
      if (p && p.trim()) paragraphs.push(normalizeRichTextParagraph(p));
    }
  }

  return paragraphs;
}

/** Lightweight embed iframe for Spotify/SoundCloud/YouTube URLs. */
function EmbedIframe(props: { url: string }) {
  const embed = () => {
    if (SPOTIFY_URL_RE.test(props.url)) {
      const src = buildSpotifyEmbedUrl(props.url);
      return src ? { src, height: "352" } : null;
    }
    if (SOUNDCLOUD_URL_RE.test(props.url)) {
      const src = buildSoundCloudEmbedUrl(props.url);
      return src ? { src, height: "166" } : null;
    }
    if (YOUTUBE_URL_RE.test(props.url)) {
      const src = buildYouTubeEmbedUrl(props.url);
      return src ? { src, height: "315" } : null;
    }
    return null;
  };

  return (
    <Show when={embed()} keyed>
      {(e) => (
        <div class="event-page-embed">
          <iframe
            src={e.src}
            width="100%"
            height={e.height}
            allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
            loading="lazy"
            style="border-radius: 12px; border: 0;"
          />
        </div>
      )}
    </Show>
  );
}

/** Embed with Change/Delete controls for edit mode. */
function EditableEmbed(props: {
  url: string;
  index: number;
  onDelete: (index: number) => void;
  onChange: (index: number, newUrl: string) => string | null;
}) {
  const [editing, setEditing] = createSignal(false);
  const [inputValue, setInputValue] = createSignal("");
  const [error, setError] = createSignal<string | null>(null);

  function handleApply() {
    const val = inputValue().trim();
    if (!val) return;
    const err = props.onChange(props.index, val);
    if (err) {
      setError(err);
    } else {
      setEditing(false);
      setInputValue("");
      setError(null);
    }
  }

  function handleCancel() {
    setEditing(false);
    setInputValue("");
    setError(null);
  }

  return (
    <div class="event-page-embed-shell">
      <Show when={!editing()}>
      <div class="event-page-embed-toolbar">
        <button
          type="button"
          class="event-page-embed-btn"
          onClick={() => {
            setEditing(true);
            setError(null);
          }}
        >
          Change
        </button>
        <button
          type="button"
          class="event-page-embed-btn event-page-embed-btn--danger"
          onClick={() => props.onDelete(props.index)}
        >
          Remove
        </button>
      </div>
      </Show>
      <EmbedIframe url={props.url} />
      <Show when={editing()}>
        <div class="event-page-embed-url-input">
          <div>
            <input
              type="text"
              placeholder="Paste Spotify, SoundCloud, or YouTube URL..."
              value={inputValue()}
              onInput={(e) => {
                setInputValue(e.currentTarget.value);
                setError(null);
              }}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  e.stopPropagation();
                  handleCancel();
                }
                if (e.key === "Enter") {
                  handleApply();
                }
              }}
              style="width: 100%; height: 24px; padding: 0 8px; border: 1px solid rgba(139, 69, 19, 0.15); border-radius: 4px; font-size: 10px; outline: none; background: transparent; box-sizing: border-box;"
              ref={(el) => setTimeout(() => el.focus(), 0)}
            />
            <Show when={error()}>
              <div style="color: #993006; font-size: 12px; margin-top: 4px;">
                {error()}
              </div>
            </Show>
          </div>
          <div class="event-page-embed-url-actions">
            <button
              type="button"
              class="event-page-btn-primary"
              style="height: 24px; padding: 0 10px; font-size: 10px;"
              onClick={handleApply}
            >
              Apply
            </button>
            <button
              type="button"
              class="event-page-btn-secondary"
              style="height: 24px; padding: 0 10px; font-size: 10px;"
              onClick={handleCancel}
            >
              <span>Cancel</span>
            </button>
          </div>
        </div>
      </Show>
    </div>
  );
}

// ---- SVG icons ----

function LocationIcon(props: { class?: string }) {
  return (
    <svg
      class={props.class}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z" />
      <circle cx="12" cy="10" r="3" />
    </svg>
  );
}

function ShareIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.5"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <circle cx="18" cy="5" r="3" />
      <circle cx="6" cy="12" r="3" />
      <circle cx="18" cy="19" r="3" />
      <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" />
      <line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
    </svg>
  );
}

function ChevronRightIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <polyline points="9 18 15 12 9 6" />
    </svg>
  );
}

/** Paste as plain text in contentEditable fields. */
function handlePlainTextPaste(e: ClipboardEvent) {
  e.preventDefault();
  const text = e.clipboardData?.getData("text/plain") ?? "";
  // Reject image-only pastes (screenshots) that carry no text
  if (!text) return;
  const sel = window.getSelection();
  if (!sel?.rangeCount) return;
  const range = sel.getRangeAt(0);
  range.deleteContents();
  range.insertNode(document.createTextNode(text));
  range.collapse(false);
  sel.removeAllRanges();
  sel.addRange(range);
  // Trigger input event so onInput handlers fire
  (e.target as HTMLElement)?.dispatchEvent(
    new Event("input", { bubbles: true }),
  );
}

/** Block drag-and-drop of images/files into contentEditable fields */
function handlePlainTextDrop(e: DragEvent) {
  if (e.dataTransfer?.types.includes("Files")) {
    e.preventDefault();
  }
}

// ---- Venue autocomplete helpers ----

function buildVenueSuggestion(s: VenueSuggestion): AutocompleteSuggestion {
  const name = s.name?.trim() ?? "";
  const address = s.address?.trim() ?? "";
  const title = name || address || s.label;
  const subtitle = name && address ? address : undefined;
  return {
    value: name || address || s.label,
    title,
    subtitle,
    placeId: s.place_id ?? undefined,
    mapsUrl: s.google_maps_uri ?? undefined,
  };
}

async function fetchVenueAutocompleteSuggestions(query: string): Promise<AutocompleteSuggestion[]> {
  try {
    const results = await fetchVenueSuggestions(query);
    return results.map(buildVenueSuggestion);
  } catch {
    return [];
  }
}

// ---- Similar Event Row ----

function SimilarEventRow(props: { event: EventSummary }) {
  const eventPath = () => createEventPath(props.event);
  const venueMeta = () => {
    const parts: string[] = [];
    if (props.event.venue_name) parts.push(props.event.venue_name);
    const d = formatShortDate(props.event.event_datetime);
    if (d) parts.push(d);
    return parts.join(" · ");
  };
  const tagLine = () => {
    const tags: string[] = [];
    if (props.event.event_type)
      tags.push(
        formatEventType(props.event.event_type) ?? props.event.event_type,
      );
    props.event.tags?.slice(0, 2).forEach((t) => {
      if (!tags.some((x) => x.toLowerCase() === t.toLowerCase())) tags.push(t);
    });
    return tags.slice(0, 2).join(" · ");
  };

  return (
    <A class="event-page-similar-row" href={eventPath()}>
      <div class="event-page-similar-thumb">
        <Show when={props.event.poster_url}>
          <img
            src={props.event.poster_url}
            alt={props.event.title}
            loading="lazy"
          />
        </Show>
      </div>
      <div class="event-page-similar-info">
        <span class="event-page-similar-title">{props.event.title}</span>
        <Show when={venueMeta()}>
          <span class="event-page-similar-meta">{venueMeta()}</span>
        </Show>
        <Show when={tagLine()}>
          <span class="event-page-similar-tags">{tagLine()}</span>
        </Show>
      </div>
    </A>
  );
}

import {
  useMediaEditState,
  POSTER_URL_SEED_PREFIX,
  isSeedId,
  type MediaItem,
} from "@/components/MediaEditModal/useMediaEditState";
import MediaThumbnailGallery from "@/components/publish/MediaThumbnailGallery";
import CropDialog from "@/components/publish/CropDialog";
import DropZone from "@/components/publish/DropZone";
import type { UploadMediaItem } from "@/components/UploadModal/types";
import { useCropOnAdd } from "@/hooks/useCropOnAdd";
import { useLightbox } from "@/hooks/useLightbox";

/** Convert useMediaEditState's MediaItem to UploadMediaItem for MediaThumbnailGallery */
function mediaItemToUpload(m: MediaItem): UploadMediaItem {
  return {
    id: m.id,
    file: null,
    previewUrl: m.src,
    storagePath: null,
    mediaType: m.media_type,
    sortOrder: m.sort_order,
    isPrimary: m.is_primary,
    draftMediaId: null,
  };
}

// ---- Pricing Editor (inline form) ----

function PricingEditor(props: {
  pricing: PricingPayload | null;
  draft: PricingPayload | undefined;
  onUpdate: (p: PricingPayload) => void;
}) {
  const current = (): PricingPayload =>
    props.draft ?? (props.pricing as PricingPayload) ?? {};
  const isFree = () => current().free === true;

  return (
    <div class="event-page-pricing-editor">
      <label class="event-page-pricing-toggle">
        <input
          type="checkbox"
          checked={isFree()}
          onChange={(e) => {
            props.onUpdate({ ...current(), free: e.currentTarget.checked });
          }}
        />
        <span>Free event</span>
      </label>
      <Show when={!isFree()}>
        <div class="event-page-pricing-fields">
          <input
            type="number"
            class="event-page-pricing-input"
            placeholder="Price"
            min="0"
            step="0.01"
            value={
              current().amount !== undefined ? String(current().amount) : ""
            }
            onInput={(e) => {
              const val = e.currentTarget.value;
              const amount = val ? Number(val) : undefined;
              props.onUpdate({ ...current(), amount, free: false });
            }}
          />
          <select
            class="event-page-pricing-currency"
            value={current().currency ?? "EUR"}
            onChange={(e) =>
              props.onUpdate({ ...current(), currency: e.currentTarget.value })
            }
          >
            <For each={Object.keys(CURRENCY_SYMBOLS)}>
              {(code) => <option value={code}>{code}</option>}
            </For>
          </select>
        </div>
      </Show>
    </div>
  );
}

// ---- Main EventPage ----

function EventPage() {
  const params = useParams<{
    eventSlug: string;
    citySlug?: string;
    posterId?: string;
  }>();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const handleShare = () => {
    const summary = eventSummary();
    if (summary) void shareEventLink(summary);
  };
  const [showCalendarModal, setShowCalendarModal] = createSignal(false);
  const [fetchError, setFetchError] = createSignal<string | null>(null);
  const [addingTag, setAddingTag] = createSignal(false);
  const lightbox = useLightbox();
  const [draftEmbedUrls, setDraftEmbedUrls] = createSignal<
    Array<{ url: string; platform: string; context?: string }> | null
  >(null);
  let originalTitleRef = "";
  let originalDescriptionRef = "";

  const [skipCache, setSkipCache] = createSignal(false);
  const [detail, { refetch: refetchDetail }] = createResource(
    () => ({
      slug: params.eventSlug,
      citySlug: params.citySlug ?? null,
      posterId: params.posterId ?? null,
      token: getAccessToken() || undefined,
    }),
    async (input) => {
      if (!input.slug && !input.posterId) return null;
      setFetchError(null);
      try {
        const cache = skipCache() ? ("no-store" as const) : undefined;
        setSkipCache(false);
        if (input.posterId) {
          return await fetchEventDetail(
            input.posterId,
            input.token,
            cache ? { cache } : undefined,
          );
        }
        return await fetchEventDetailBySlug(input.slug, {
          citySlug: input.citySlug,
          token: input.token,
          cache,
        });
      } catch (err) {
        setFetchError(
          err instanceof Error ? err.message : "Failed to load event",
        );
        return null;
      }
    },
  );

  usePageTitle(() => detail()?.event.title);

  const eventSummary = createMemo<EventSummary | null>(() => {
    const d = detail();
    return d ? createEventSummaryFromDetail(d) : null;
  });

  const isToday = createTodayStatus(() => eventSummary());

  const [canEdit] = createResource(
    () => {
      const d = detail();
      if (!d || !isAuthenticated()) return null;
      const token = getAccessToken();
      return token ? { posterId: d.poster.poster_id, token } : null;
    },
    async (input) => {
      if (!input) return false;
      try {
        return (await checkCanEdit(input.posterId, input.token)).can_edit;
      } catch {
        return false;
      }
    },
    { initialValue: false },
  );

  // Inline edit session (replaces PulseEditor overlay)
  function resetEditState() {
    setDraftEmbedUrls(null);
    crop.reset();
  }

  const editSession = useEventPageEditSession(
    detail,
    () => detail()?.poster.poster_id,
    {
      onSaveSuccess: async () => {
        resetEditState();
        setSkipCache(true);
        clearEventListCache();
        await refetchDetail();
      },
      navigate,
      onCancel: resetEditState,
    },
  );

  editSession.registerPreSaveHook(async () => {
    if (inlineMedia.dirty()) {
      const commit = inlineMedia.createCommitFn();
      await commit();
    }
  });

  createEffect(() => {
    if (editSession.isEditing()) return;
    setDraftEmbedUrls(null);
  });

  // Entity sheet state
  const [entitySheetIndex, setEntitySheetIndex] = createSignal<number | null>(null);
  const [creatingEntity, setCreatingEntity] = createSignal(false);
  const localEntities = createMemo(() => detail()?.entities ?? []);

  // Resolved fields from structured EventDetail — no PulseScript
  const title = createMemo(() => {
    const draftTitle = editSession.draft().title;
    if (editSession.isEditing() && draftTitle !== undefined) return draftTitle;
    return detail()?.event.title ?? "";
  });
  const posterUrl = createMemo(() => detail()?.poster_url ?? "");

  /** Build a synthetic seed PosterMedia item from poster_url, or null if unavailable. */
  function buildSeedItem(media: PosterMedia[]): PosterMedia | null {
    const url = posterUrl();
    const pid = detail()?.poster.poster_id;
    if (!url || !pid) return null;
    return {
      id: `${POSTER_URL_SEED_PREFIX}original`,
      poster_id: pid,
      media_type: "image" as const,
      sort_order: -1,
      is_primary: !media.some((m) => m.is_primary),
      width: null,
      height: null,
      duration_seconds: null,
      media_url: url,
      preview_url: null,
    };
  }

  const posterMedia = createMemo<PosterMedia[]>(() => {
    const media = detail()?.poster_media ?? [];
    // Only inject seed if no real media rows exist (legacy posters without poster_media)
    if (media.length > 0) return media;
    const seed = buildSeedItem(media);
    return seed ? [seed] : [];
  });

  /** Inline media edit state — replaces MediaEditModal */
  const inlineMedia = useMediaEditState({
    posterId: () => detail()?.poster.poster_id ?? "",
    media: posterMedia,
  });

  // (Re)init inline media when entering edit mode; reset on exit
  createEffect(() => {
    if (editSession.isEditing()) {
      inlineMedia.initFromProps();
    } else {
      inlineMedia.reset();
    }
  });

  /** Gallery items adapted for MediaThumbnailGallery */
  const inlineMediaItems = createMemo(() =>
    inlineMedia.items().map(mediaItemToUpload),
  );

  /** Primary media item for poster rendering in edit mode */
  const editPrimaryMedia = createMemo(() => {
    const items = inlineMedia.items();
    return items.find((m) => m.is_primary) ?? items[0] ?? null;
  });

  const crop = useCropOnAdd((files) => {
    for (const f of files) inlineMedia.addFile(f);
    editSession.markDirty();
  });
  const datetime = createMemo(() => detail()?.event.event_datetime ?? null);
  const datetimes = createMemo(() => detail()?.event.event_datetimes ?? null);

  // Draft-aware date memos — prefer draft values when editing for instant DateBadge feedback
  const effectiveDatetimes = createMemo<string[] | null>(() => {
    if (!editSession.isEditing()) return datetimes();
    const draftDts = editSession.draft().event_datetimes;
    if (draftDts !== undefined) return draftDts;
    const draftDt = editSession.draft().event_datetime;
    if (draftDt !== undefined) return draftDt ? [draftDt] : null;
    return datetimes();
  });
  const effectiveDatetime = createMemo<string | null>(() => {
    if (!editSession.isEditing()) return datetime();
    const draftDts = editSession.draft().event_datetimes;
    if (draftDts !== undefined) return draftDts?.[0] ?? null;
    const draftDt = editSession.draft().event_datetime;
    if (draftDt !== undefined) return draftDt;
    return datetime();
  });

  const venueMapsUrl = createMemo(() => {
    const directUrl = eventSummary()?.venue_maps_url ?? detail()?.venue_maps_url;
    if (directUrl) return directUrl;
    const name = eventSummary()?.venue_name;
    if (!name) return null;
    return buildGoogleMapsSearchUrl(name, venueCity());
  });
  const ticketingUrl = createMemo(() =>
    safeUrl(detail()?.poster?.ticketing_url ?? ""),
  );
  const pricingLabel = createMemo(() => {
    const raw = detail()?.event.pricing;
    if (!raw || typeof raw !== "object") return null;
    const formatted = formatPricingPayload(raw as PricingPayload);
    if (!formatted) return null;
    if (formatted === "FREE") return "Free";
    if (formatted.includes(" - ")) return formatted;
    // Prepend "From" only for values that start with a price (symbol or
    // ISO code like "CHF 15"), not prose like "U-pas tickets: €5".
    if (/^[\d€$£¥]|^[A-Z]{3}\s*\d/.test(formatted)) return `From ${formatted}`;
    return formatted;
  });
  const tags = createMemo(() => (detail() ? collectEventTags(detail()!) : []));
  const currentEventType = createMemo(
    () =>
      editSession.draft().event_type ??
      detail()?.event.event_type ??
      null,
  );
  const editableTags = createMemo(
    () =>
      editSession.draft().tags ??
      detail()?.event.tags ??
      [],
  );
  const hasStatusFlags = createMemo(() => {
    const d = detail();
    return (
      editSession.isEditing() ||
      !!d?.event.is_cancelled ||
      !!d?.event.is_sold_out ||
      !!d?.event.is_postponed
    );
  });
  // Draft-aware venue memos — prefer draft values when editing so the UI
  // updates immediately after selecting a venue autocomplete suggestion.
  const venueName = createMemo(() => {
    if (editSession.isEditing()) {
      const draftName = editSession.draft().venue_name;
      if (draftName !== undefined) return draftName;
    }
    return eventSummary()?.venue_name ?? null;
  });
  const venueCity = createMemo(() => {
    if (editSession.isEditing()) {
      const draftCity = editSession.draft().venue_city;
      if (draftCity !== undefined) return draftCity;
    }
    const s = eventSummary();
    if (s?.venue_city) return s.venue_city;
    // Use city slug from URL (clean, no postal codes) — convert hyphens to spaces and title-case
    if (params.citySlug) {
      return params.citySlug
        .split("-")
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(" ");
    }
    return null;
  });
  const fullDate = createMemo(() => formatFullDate(datetime()));
  const timeRange = createMemo(() => formatTimeRange(datetime()));
  const aboutParagraphs = createMemo(() =>
    detail() ? extractAboutParagraphs(detail()!) : [],
  );
  const embedUrls = createMemo(() =>
    detail() ? extractEmbedUrls(detail()!) : [],
  );

  // ---- Embed edit helpers ----

  const displayEmbedUrls = createMemo(() => {
    const draft = draftEmbedUrls();
    if (draft !== null) return draft.map((e) => e.url);
    return embedUrls();
  });

  function ensureEmbedDraft(): Array<{ url: string; platform: string; context?: string }> {
    const existing = draftEmbedUrls();
    if (existing !== null) return existing;

    // Only promote currently-displayed embeds (matching extractEmbedUrls output),
    // not all event.embed_urls. This prevents hidden per-performer embed entries
    // from surfacing when the user removes the displayed embed.
    const urls = embedUrls();
    const d = detail();
    const eventEmbeds = d?.event.embed_urls ?? [];
    const promoted = urls.map((url) => {
      const match = eventEmbeds.find((e) => e.url === url);
      return match ? { ...match } : { url, platform: detectEmbedPlatform(url) ?? "unknown" };
    });
    setDraftEmbedUrls(promoted);
    return promoted;
  }

  /** Merge user-visible draft entries with hidden event.embed_urls for the save payload. */
  function embedUrlsForSave(
    visible: Array<{ url: string; platform: string; context?: string }>,
  ): Array<{ url: string; platform: string; context?: string }> {
    const d = detail();
    return mergeEmbedsForSave(visible, d?.event.embed_urls ?? [], embedUrls());
  }

  function handleEmbedDelete(index: number) {
    const draft = ensureEmbedDraft();
    const next = draft.filter((_, i) => i !== index);
    setDraftEmbedUrls(next);
    editSession.updateDraft("embed_urls", embedUrlsForSave(next));
  }

  function handleEmbedChange(index: number, newUrl: string): string | null {
    const resolved = resolveToEmbedUrl(newUrl);
    if (!resolved) return "Not a valid Spotify, SoundCloud, or YouTube URL";
    const draft = ensureEmbedDraft();
    const next = [...draft];
    next[index] = { ...next[index], ...resolved };
    setDraftEmbedUrls(next);
    editSession.updateDraft("embed_urls", embedUrlsForSave(next));
    return null;
  }

  const aboutExtraParagraphs = createMemo(() => {
    const draftParagraphs = editSession.draft().description_paragraphs;
    if (draftParagraphs !== undefined) return draftParagraphs;
    return aboutParagraphs().slice(1);
  });
  const descriptionEditorValue = createMemo(() => {
    const draftDescription = editSession.draft().description;
    if (draftDescription !== undefined) return draftDescription;
    return detail()?.event.description ?? aboutParagraphs()[0] ?? "";
  });

  // Similar events: same city, exclude self.
  // Use citySlug from URL as primary source since venue.google_places.city is often null.
  const similarCity = createMemo(() => {
    if (params.citySlug) return params.citySlug;
    return createCitySlug(venueCity());
  });

  // Keep a stable poster_id ref that doesn't go null during refetch loading states.
  // This prevents similarEvents from clearing when detail() briefly becomes null.
  const [stablePosterId, setStablePosterId] = createSignal<string | null>(null);
  createEffect(() => {
    const d = detail();
    if (d?.poster.poster_id) setStablePosterId(d.poster.poster_id);
  });

  type SimilarEventsResult = {
    events: EventSummary[];
    matchedByType: boolean;
  };

  const [similarEventsResult] = createResource<
    SimilarEventsResult,
    { city: string; excludeId: string; eventType: string | null }
  >(
    () => {
      const pid = stablePosterId();
      if (!pid) return null;
      const city = similarCity();
      if (!city) return null;
      return { city, excludeId: pid, eventType: currentEventType() };
    },
    async (input) => {
      const windowStart = new Date().toISOString();
      const baseQuery = { city: input.city, limit: 8, window_start: windowStart };

      // Prefer events with the same event_type (real similarity). Fall back to the
      // city-only feed when there aren't enough typed matches, and remember which
      // mode produced the list so the sidebar label can be honest.
      try {
        if (input.eventType) {
          const typed = await fetchEvents({ ...baseQuery, event_type: input.eventType });
          const typedMatches = typed.events.filter((e) => e.poster_id !== input.excludeId);
          if (typedMatches.length >= 2) {
            return { events: typedMatches.slice(0, 4), matchedByType: true };
          }
          // Too few typed matches — top up with the city feed, preferring typed first.
          const fallback = await fetchEvents(baseQuery);
          const seen = new Set(typedMatches.map((e) => e.poster_id));
          seen.add(input.excludeId);
          const padded = [
            ...typedMatches,
            ...fallback.events.filter((e) => !seen.has(e.poster_id)),
          ].slice(0, 4);
          return { events: padded, matchedByType: false };
        }

        const r = await fetchEvents(baseQuery);
        return {
          events: r.events.filter((e) => e.poster_id !== input.excludeId).slice(0, 4),
          matchedByType: false,
        };
      } catch {
        return { events: [], matchedByType: false };
      }
    },
    { initialValue: { events: [], matchedByType: false } },
  );

  const similarEvents = createMemo(() => similarEventsResult()?.events ?? []);
  const similarMatchedByType = createMemo(
    () => similarEventsResult()?.matchedByType ?? false,
  );

  const isPreviewMode = () => !!params.posterId;

  const handleBack = () => {
    navigate(isPreviewMode() ? "/publish" : "/");
  };

  return (
    <div class="event-page">
      <Header
        backLabel={isPreviewMode() ? "Back to drafts" : "Back to events"}
        onBack={handleBack}
      />

      {/* Hero — only render when loading or data exists */}
      <Show when={detail() || detail.loading}>
        <div class="event-page-hero">
          <div class="event-page-bound event-page-hero-inner">
            <div style={{ display: "flex", "flex-direction": "column", gap: "16px", "flex-shrink": "0" }}>
              <div
                class="event-page-poster"
                style={{ position: "relative" }}
              >
                <Show
                  when={detail()}
                  fallback={
                    <div class="flex items-center justify-center w-full h-full">
                      <Spinner size="md" />
                    </div>
                  }
                >
                  <Show
                    when={editSession.isEditing()}
                    fallback={
                      <PosterMediaGallery
                        media={posterMedia()}
                        fallbackUrl={posterUrl()}
                        title={title()}
                        showNavigation={true}
                        surface="detail"
                        eagerFirstMedia={true}
                        onImageClick={lightbox.openLightbox}
                      />
                    }
                  >
                    <Show
                      when={editPrimaryMedia()}
                      fallback={
                        <DropZone
                          onAddFiles={crop.handleFilesWithCrop}
                          hasMedia={false}
                        />
                      }
                    >
                      {(primary) => (
                        <Show
                          when={primary().media_type === "video"}
                          fallback={
                            <img
                              src={primary().src}
                              alt="Event poster"
                              style={{ width: "100%", height: "100%", "object-fit": "cover" }}
                            />
                          }
                        >
                          <video
                            src={primary().src}
                            style={{ width: "100%", height: "100%", "object-fit": "cover" }}
                            muted
                            autoplay
                            loop
                            playsinline
                          />
                        </Show>
                      )}
                    </Show>
                  </Show>
                </Show>
              </div>
              <Show when={editSession.isEditing() && inlineMediaItems().length > 0}>
                <MediaThumbnailGallery
                  media={inlineMediaItems()}
                  onSetPrimary={(id) => { inlineMedia.setPrimary(id); editSession.markDirty(); }}
                  onRemove={(id) => { inlineMedia.remove(id); editSession.markDirty(); }}
                  onAddFiles={crop.handleFilesWithCrop}
                  onReplace={(id, file) => { inlineMedia.replaceItem(id, file); editSession.markDirty(); }}
                />
              </Show>
            </div>

            <div class="event-page-info">
              <Show when={detail()} fallback={<InfoSkeleton />}>
                {/* Date */}
                <div class="event-page-datetime-group">
                  <Show
                    when={editSession.isEditing()}
                    fallback={
                      <>
                        <div class="event-page-date-badge">
                          <DateBadge
                            datetime={datetime()}
                            datetimes={datetimes()}
                            showTba={true}
                            onClick={() => setShowCalendarModal(true)}
                          />
                        </div>
                        <div class="event-page-datetime-text">
                          <Show when={fullDate()}>
                            <span class="event-page-datetime-primary">
                              {fullDate()}
                            </span>
                          </Show>
                          <Show when={timeRange()}>
                            <span class="event-page-datetime-secondary">
                              {timeRange()}
                            </span>
                          </Show>
                        </div>
                      </>
                    }
                  >
                    <div class="event-page-date-badge">
                      <DateBadge
                        datetime={effectiveDatetime()}
                        datetimes={effectiveDatetimes()}
                        showTba={true}
                      />
                    </div>
                    {(() => {
                      const currentDatetimes = () => {
                        const draftDts = editSession.draft().event_datetimes;
                        if (draftDts !== undefined) return draftDts ?? [];
                        return datetimes() ?? (datetime() ? [datetime()!] : []);
                      };
                      const startVal = () => currentDatetimes()[0] ?? null;
                      const endVal = () =>
                        currentDatetimes().length > 1
                          ? currentDatetimes()[1]
                          : null;
                      const hasEnd = () => endVal() !== null;

                      const updateStart = (val: string | null) => {
                        const end = endVal();
                        editSession.updateDraft(
                          "event_datetimes",
                          val ? (end ? [val, end] : [val]) : [],
                        );
                      };
                      const updateEnd = (val: string | null) => {
                        const start = startVal();
                        if (!start) return;
                        editSession.updateDraft(
                          "event_datetimes",
                          val ? [start, val] : [start],
                        );
                      };
                      const addEndDate = () => {
                        const start = startVal();
                        if (!start) return;
                        editSession.updateDraft("event_datetimes", [
                          start,
                          start,
                        ]);
                      };
                      const removeEndDate = () => {
                        const start = startVal();
                        editSession.updateDraft(
                          "event_datetimes",
                          start ? [start] : [],
                        );
                      };

                      return (
                        <div class="event-page-datetime-edit-fields">
                          <div class="event-page-datetime-edit-row">
                            <input
                              type="datetime-local"
                              class="event-page-datetime-input"
                              value={toDatetimeLocalValue(startVal())}
                              onInput={(e) =>
                                updateStart(
                                  fromDatetimeLocalValue(e.currentTarget.value),
                                )
                              }
                            />
                          </div>
                          <Show
                            when={hasEnd()}
                            fallback={
                              <button
                                type="button"
                                class="event-page-datetime-add-end"
                                onClick={addEndDate}
                              >
                                + End date
                              </button>
                            }
                          >
                            <div class="event-page-datetime-edit-row">
                              <input
                                type="datetime-local"
                                class="event-page-datetime-input"
                                value={toDatetimeLocalValue(endVal())}
                                onInput={(e) =>
                                  updateEnd(
                                    fromDatetimeLocalValue(
                                      e.currentTarget.value,
                                    ),
                                  )
                                }
                              />
                              <button
                                type="button"
                                class="event-page-datetime-remove-end"
                                onClick={removeEndDate}
                                aria-label="Remove end date"
                              >
                                &times;
                              </button>
                            </div>
                          </Show>
                        </div>
                      );
                    })()}
                  </Show>
                </div>

                {/* Status flags */}
                <Show when={hasStatusFlags()}>
                  <div class="event-page-status-flags">
                    <Show when={editSession.isEditing()}>
                      {(() => {
                        const cancelled = () =>
                          editSession.draft().is_cancelled ??
                          detail()?.event.is_cancelled ??
                          false;
                        const soldOut = () =>
                          editSession.draft().is_sold_out ??
                          detail()?.event.is_sold_out ??
                          false;
                        const postponed = () =>
                          editSession.draft().is_postponed ??
                          detail()?.event.is_postponed ??
                          false;
                        return (
                          <>
                            <button
                              type="button"
                              class="event-page-status-toggle"
                              classList={{ active: cancelled() }}
                              onClick={() =>
                                editSession.updateDraft(
                                  "is_cancelled",
                                  !cancelled(),
                                )
                              }
                            >
                              Cancelled
                            </button>
                            <button
                              type="button"
                              class="event-page-status-toggle"
                              classList={{ active: soldOut() }}
                              onClick={() =>
                                editSession.updateDraft(
                                  "is_sold_out",
                                  !soldOut(),
                                )
                              }
                            >
                              Sold Out
                            </button>
                            <button
                              type="button"
                              class="event-page-status-toggle"
                              classList={{ active: postponed() }}
                              onClick={() =>
                                editSession.updateDraft(
                                  "is_postponed",
                                  !postponed(),
                                )
                              }
                            >
                              Postponed
                            </button>
                          </>
                        );
                      })()}
                    </Show>
                    <Show when={!editSession.isEditing()}>
                      <Show when={detail()?.event.is_cancelled}>
                        <span class="event-page-status-badge event-page-status-badge--cancelled">
                          Cancelled
                        </span>
                      </Show>
                      <Show when={detail()?.event.is_sold_out}>
                        <span class="event-page-status-badge event-page-status-badge--sold-out">
                          Sold Out
                        </span>
                      </Show>
                      <Show when={detail()?.event.is_postponed}>
                        <span class="event-page-status-badge event-page-status-badge--postponed">
                          Postponed
                        </span>
                      </Show>
                    </Show>
                  </div>
                </Show>

                <h1
                  class="event-page-title"
                  contentEditable={editSession.isEditing()}
                  classList={{ "event-page-editable": editSession.isEditing() }}
                  onPaste={handlePlainTextPaste}
                  onDrop={handlePlainTextDrop}
                  onFocus={(e) => {
                    originalTitleRef = e.currentTarget.textContent ?? "";
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      e.currentTarget.blur();
                    }
                    if (e.key === "Escape") {
                      e.preventDefault();
                      e.stopPropagation();
                      e.currentTarget.textContent = originalTitleRef;
                      e.currentTarget.blur();
                    }
                  }}
                  onBlur={(e) => {
                    if (editSession.isEditing())
                      editSession.updateDraft(
                        "title",
                        (e.currentTarget.textContent ?? "").trim(),
                      );
                  }}
                >
                  {title()}
                </h1>

                {/* Venue */}
                <Show when={venueName() || editSession.isEditing()}>
                  <div class="event-page-venue-row">
                    <LocationIcon class="event-page-venue-icon" />
                    <Show
                      when={editSession.isEditing()}
                      fallback={
                        <Show
                          when={venueMapsUrl()}
                          fallback={
                            <>
                              <span class="event-page-venue-name">
                                {venueName()}
                              </span>
                              <Show when={venueCity()}>
                                <span>·</span>
                                <span class="event-page-venue-city">
                                  {venueCity()}
                                </span>
                              </Show>
                            </>
                          }
                        >
                          <a
                            href={venueMapsUrl()!}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            <span class="event-page-venue-name">{venueName()}</span>
                          </a>
                          <Show when={venueCity()}>
                            <span class="event-page-venue-city">
                              · {venueCity()}
                            </span>
                          </Show>
                        </Show>
                      }
                    >
                      <AutocompleteInput
                        value={venueName() ?? ""}
                        onValueChange={(value) =>
                          editSession.updateDraft("venue_name", value || null)
                        }
                        onSelectSuggestion={(s) => {
                          const suggestionTitle = (s.title ?? s.value).trim();
                          const subtitle = s.subtitle?.trim() ?? "";
                          // Extract city from address: take second-to-last comma part
                          // and strip leading postal codes (e.g. "1017 PH Amsterdam" → "Amsterdam")
                          const rawCity = subtitle.split(",").slice(-2, -1)[0]?.trim() ?? "";
                          const cityCandidate = rawCity.replace(/^\d{3,5}\s*[A-Z]{0,2}\s+/, "").trim();
                          editSession.updateDraft(
                            "venue_name",
                            suggestionTitle || s.value,
                          );
                          if (cityCandidate) {
                            editSession.updateDraft("venue_city", cityCandidate);
                          }
                        }}
                        fetchSuggestions={fetchVenueAutocompleteSuggestions}
                        placeholder="Venue name"
                        class="event-page-venue-input"
                      />
                      <Show when={venueCity()}>
                        <span class="event-page-venue-city">{venueCity()}</span>
                      </Show>
                    </Show>
                  </div>
                </Show>

                {/* Event type — outer Show hides when no type and not editing */}
                <Show when={currentEventType() || editSession.isEditing()}>
                  <Show
                    when={editSession.isEditing()}
                    fallback={
                      <p class="event-page-event-type">
                        {formatEventType(currentEventType())}
                      </p>
                    }
                  >
                    <input
                      ref={(el) => { el.value = currentEventType() ?? ""; }}
                      type="text"
                      class="event-page-event-type-input"
                      style={{ width: `${Math.max((currentEventType()?.length ?? 10) + 2, 10)}ch` }}
                      placeholder="Event type"
                      onInput={(e) =>
                        editSession.updateDraft(
                          "event_type",
                          e.currentTarget.value || null,
                        )
                      }
                    />
                  </Show>
                </Show>

                {/* Tags */}
                <Show when={tags().length > 0 || editSession.isEditing()}>
                  <div class="event-page-tags">
                    <Show
                      when={editSession.isEditing()}
                      fallback={
                        <For each={tags()}>
                          {(tag) => <span class="event-page-tag">{tag}</span>}
                        </For>
                      }
                    >
                      <For each={editableTags()}>
                        {(tag) => (
                          <span class="event-page-tag event-page-tag--editable">
                            {tag}
                            <button
                              type="button"
                              class="event-page-tag-remove"
                              onClick={() => {
                                const current = editableTags();
                                editSession.updateDraft(
                                  "tags",
                                  current.filter((t) => t !== tag),
                                );
                              }}
                            >
                              &times;
                            </button>
                          </span>
                        )}
                      </For>
                      <Show
                        when={addingTag()}
                        fallback={
                          <button
                            type="button"
                            class="event-page-tag event-page-tag--add"
                            onClick={() => setAddingTag(true)}
                          >
                            + Add tag
                          </button>
                        }
                      >
                        <form
                          class="event-page-tag-form"
                          onSubmit={(e) => {
                            e.preventDefault();
                            const value = (
                              new FormData(e.currentTarget).get("tag") as string
                            )?.trim();
                            if (value)
                              editSession.updateDraft("tags", [
                                ...editableTags(),
                                value,
                              ]);
                            setAddingTag(false);
                          }}
                        >
                          <input
                            name="tag"
                            type="text"
                            class="event-page-tag-input"
                            placeholder="Add tag…"
                            autofocus
                            onKeyDown={(e) => {
                              if (e.key === "Escape") {
                                e.preventDefault();
                                setAddingTag(false);
                              }
                            }}
                            onBlur={() => setAddingTag(false)}
                          />
                        </form>
                      </Show>
                    </Show>
                  </div>
                </Show>

                {/* Description (first paragraph from about text) — editable in-place in edit mode */}
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <Show when={aboutParagraphs().length > 0 || isToday()}>
                      <p
                        class="event-page-description"
                      >
                        <Show when={isToday()}>
                          <TodayBadge />
                        </Show>
                        <Show when={aboutParagraphs().length > 0}>
                          <span
                            innerHTML={renderInlineMarkdown(
                              aboutParagraphs()[0],
                            )}
                          />
                        </Show>
                      </p>
                    </Show>
                  }
                >
                  <div
                    ref={(el) => {
                      el.innerText = descriptionEditorValue();
                      originalDescriptionRef = el.innerText;
                    }}
                    class="event-page-description event-page-editable"
                    contentEditable={true}
                    data-placeholder="Add event description..."
                    onPaste={handlePlainTextPaste}
                    onDrop={handlePlainTextDrop}
                    onFocus={(e) => {
                      originalDescriptionRef = e.currentTarget.innerText;
                    }}
                    onInput={(e) =>
                      editSession.updateDraft(
                        "description",
                        e.currentTarget.innerText,
                      )
                    }
                    onKeyDown={(e) => {
                      if (e.key === "Escape") {
                        e.preventDefault();
                        e.stopPropagation();
                        e.currentTarget.innerText = originalDescriptionRef;
                        e.currentTarget.blur();
                      }
                    }}
                    onBlur={(e) =>
                      editSession.updateDraft(
                        "description",
                        e.currentTarget.innerText.trim(),
                      )
                    }
                  />
                </Show>

                {/* Pricing */}
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <Show when={pricingLabel()}>
                      <span class="event-page-pricing">{pricingLabel()}</span>
                    </Show>
                  }
                >
                  <PricingEditor
                    pricing={detail()?.event.pricing as PricingPayload | null}
                    draft={
                      editSession.draft().pricing as PricingPayload | undefined
                    }
                    onUpdate={(p) =>
                      editSession.updateDraft(
                        "pricing",
                        p as Record<string, unknown>,
                      )
                    }
                  />
                </Show>

                {/* Ticketing URL — underline input on its own line in edit mode */}
                <Show when={editSession.isEditing()}>
                  <input
                    type="url"
                    class="event-page-ticketing-underline"
                    placeholder="Ticketing URL (e.g. eventbrite.com)"
                    value={
                      editSession.draft().ticketing_url ??
                      detail()?.poster.ticketing_url ??
                      ""
                    }
                    onInput={(e) =>
                      editSession.updateDraft(
                        "ticketing_url",
                        e.currentTarget.value,
                      )
                    }
                  />
                </Show>

                <div class="event-page-actions">
                  {/* Ticketing URL — pill button in view mode */}
                  <Show when={!editSession.isEditing() && ticketingUrl()}>
                    <a
                      class="event-page-btn-primary"
                      href={ticketingUrl()!}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <svg
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="1.5"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                      >
                        <path d="M16.5 6v.75m0 3v.75m0 3v.75m0 3V18m-9-5.25h5.25M7.5 15h3M3.375 5.25c-.621 0-1.125.504-1.125 1.125v3.026a2.999 2.999 0 010 5.198v3.026c0 .621.504 1.125 1.125 1.125h17.25c.621 0 1.125-.504 1.125-1.125v-3.026a2.999 2.999 0 010-5.198V6.375c0-.621-.504-1.125-1.125-1.125H3.375z" />
                      </svg>
                      Score Tickets
                    </a>
                  </Show>
                  <Show when={!editSession.isEditing()}>
                    <Show when={detail()}>
                      <LikeButton
                        posterId={detail()!.poster.poster_id}
                        class="event-page-btn-secondary"
                      />
                    </Show>
                    <button
                      type="button"
                      class="event-page-btn-secondary"
                      onClick={handleShare}
                    >
                      <ShareIcon />
                      <span>Share</span>
                    </button>
                    <Show when={canEdit()}>
                      <button
                        type="button"
                        class="event-page-btn-secondary"
                        onClick={() => editSession.enterEditMode()}
                      >
                        <svg
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          stroke-width="1.5"
                          stroke-linecap="round"
                          stroke-linejoin="round"
                        >
                          <path d="m16.862 4.487 1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z" />
                          <path d="M19.5 7.125 16.862 4.487" />
                        </svg>
                        <span>Edit</span>
                      </button>
                    </Show>
                  </Show>
                  <Show when={editSession.isEditing()}>
                    <div class="event-page-edit-actions">
                      <ErrorMessage
                        message={editSession.errorMessage()}
                        variant="banner"
                        class="event-page-save-error"
                      />
                      <button
                        type="button"
                        class="event-page-btn-primary"
                        onClick={() => void editSession.save()}
                        disabled={
                          editSession.status() === "saving" ||
                          !editSession.dirty()
                        }
                      >
                        {editSession.status() === "saving"
                          ? "Saving..."
                          : "Save"}
                      </button>
                      <button
                        type="button"
                        class="event-page-btn-secondary"
                        onClick={() => {
                          resetEditState();
                          editSession.exitEditMode();
                        }}
                      >
                        <span>Cancel</span>
                      </button>
                    </div>
                  </Show>
                </div>
              </Show>
            </div>
          </div>
        </div>
      </Show>

      {/* Content (main + sidebar) */}
      <Show when={detail()}>
        <div class="event-page-bound event-page-content-inner">
          <div class="event-page-main">
            {/* About — paragraphs 2+ from header, plus Spotify/SoundCloud embeds */}
            <Show
              when={
                aboutExtraParagraphs().length > 0 ||
                (editSession.isEditing() ? displayEmbedUrls() : embedUrls()).length > 0 ||
                editSession.isEditing()
              }
            >
              <div class="event-page-section">
                <span class="event-page-section-label">About this event</span>
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <div
                      class="event-page-section-body event-page-about-prose"
                    >
                      <For each={aboutExtraParagraphs()}>
                        {(para) => <p innerHTML={renderInlineMarkdown(para)} />}
                      </For>
                      <For each={embedUrls()}>
                        {(url) => <EmbedIframe url={url} />}
                      </For>
                    </div>
                  }
                >
                  <div class="event-page-section-body event-page-about-prose">
                    {(() => {
                      let aboutInitial = "";
                      const parseParagraphs = (el: HTMLElement) => {
                        const text = el.innerText.trim();
                        return text
                          .split(/\n\s*\n/)
                          .map((p) => p.trim())
                          .filter(Boolean);
                      };
                      return (
                        <div
                          ref={(el) => {
                            aboutInitial = aboutExtraParagraphs().join("\n\n");
                            el.innerText = aboutInitial;
                          }}
                          class="event-page-about-editor event-page-editable"
                          contentEditable={true}
                          data-placeholder="Add more details about this event..."
                          onPaste={handlePlainTextPaste}
                          onDrop={handlePlainTextDrop}
                          onInput={(e) => {
                            editSession.updateDraft(
                              "description_paragraphs",
                              parseParagraphs(e.currentTarget),
                            );
                          }}
                          onBlur={(e) => {
                            // Only write to draft if content actually changed —
                            // prevents accidental focus/blur on an empty editor
                            // from writing description_paragraphs: [] to the patch.
                            const text = e.currentTarget.innerText.trim();
                            if (text !== aboutInitial) {
                              editSession.updateDraft(
                                "description_paragraphs",
                                parseParagraphs(e.currentTarget),
                              );
                            }
                          }}
                        />
                      );
                    })()}
                    <For each={displayEmbedUrls()}>
                      {(url, i) => (
                        <EditableEmbed
                          url={url}
                          index={i()}
                          onDelete={handleEmbedDelete}
                          onChange={handleEmbedChange}
                        />
                      )}
                    </For>
                  </div>
                </Show>
              </div>
            </Show>

            {/* Program */}
            <Show when={detail()?.event.lineup_text || (detail()?.event.performers?.length ?? 0) > 0 || editSession.isEditing()}>
              <div class="event-page-section">
                <span class="event-page-section-label">Program</span>
                <Show
                  when={editSession.isEditing()}
                  fallback={
                    <div class="event-page-section-body">
                      <p
                        innerHTML={renderInlineMarkdown(
                          detail()?.event.lineup_text ??
                            `Featuring ${(detail()?.event.performers ?? []).join(", ")}${venueName() ? ` at ${venueName()}.` : "."}`,
                        )}
                      />
                    </div>
                  }
                >
                  <div class="event-page-section-body event-page-about-prose">
                    {(() => {
                      let lineupInitial = "";
                      return (
                        <div
                          ref={(el) => {
                            lineupInitial = detail()?.event.lineup_text ?? "";
                            el.innerText = lineupInitial;
                          }}
                          class="event-page-about-editor event-page-editable"
                          contentEditable={true}
                          data-placeholder="Add performers and lineup details..."
                          onPaste={handlePlainTextPaste}
                          onDrop={handlePlainTextDrop}
                          onBlur={(e) => {
                            const text = e.currentTarget.innerText.trim();
                            // Only write to draft if content actually changed — writing ""
                            // for an untouched field would overwrite null and break the
                            // display-mode ?? fallback ("Featuring performers at venue").
                            if (text !== lineupInitial) {
                              editSession.updateDraft("lineup_text", text);
                            }
                          }}
                        />
                      );
                    })()}
                  </div>
                </Show>
              </div>
            </Show>

            {/* People & Places */}
            <Show when={localEntities().length > 0 || editSession.isEditing()}>
              <div class="event-page-section">
                <div class="event-page-section-header-row">
                  <span class="event-page-section-label">People & Places</span>
                  <Show when={editSession.isEditing()}>
                    <button
                      type="button"
                      class="event-page-add-entity-btn"
                      onClick={() => setCreatingEntity(true)}
                    >
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" width="14" height="14">
                        <line x1="12" y1="5" x2="12" y2="19" />
                        <line x1="5" y1="12" x2="19" y2="12" />
                      </svg>
                      <span>Add</span>
                    </button>
                  </Show>
                </div>
                <div class="event-page-entities">
                  <For each={localEntities()}>
                    {(entity, idx) => (
                      <div class="event-page-entity-row-wrapper">
                        <div
                          class="event-page-entity-row"
                          onClick={() => { if (editSession.isEditing()) setEntitySheetIndex(idx()); }}
                          style={{ cursor: editSession.isEditing() ? 'pointer' : 'default' }}
                        >
                          <div class="event-page-entity-avatar">
                            {entity.name ? entity.name.charAt(0).toUpperCase() : '?'}
                          </div>
                          <div class="event-page-entity-info">
                            <div class="event-page-entity-name-row">
                              <span class="event-page-entity-name">{entity.name}</span>
                              <Show when={entity.entity_type}>
                                <span class="event-page-entity-type">{entity.entity_type}</span>
                              </Show>
                            </div>
                            <Show when={entity.event_role}>
                              <span class="event-page-entity-subtitle">{entity.event_role}</span>
                            </Show>
                            <Show when={!entity.event_role && entity.description}>
                              <span class="event-page-entity-subtitle">{entity.description}</span>
                            </Show>
                          </div>
                          <Show when={editSession.isEditing()}>
                            <div class="event-page-entity-chevron">
                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                                <polyline points="9 18 15 12 9 6" />
                              </svg>
                            </div>
                          </Show>
                        </div>
                      </div>
                    )}
                  </For>
                </div>
              </div>
            </Show>

            {/* Entity create overlay */}
            <Show when={creatingEntity()}>
              <EntitySheet
                mode="create"
                onSave={async (entity) => {
                  const pid = detail()?.poster.poster_id;
                  const token = getAccessToken();
                  if (!pid || !token) return;
                  try {
                    await addEntity(pid, entity, token);
                    setCreatingEntity(false);
                    await refetchDetail();
                  } catch (e: any) {
                    showError(e?.message ?? "Failed to add entity");
                  }
                }}
                onClose={() => setCreatingEntity(false)}
              />
            </Show>

            {/* Entity edit overlay */}
            <Show when={entitySheetIndex() != null}>
              {(() => {
                const idx = entitySheetIndex()!;
                const entity = localEntities()[idx];
                if (!entity) return null;
                return (
                  <EntitySheet
                    mode="edit"
                    entity={{ ...entity, urls: entity.urls ?? undefined }}
                    onSave={async (updated) => {
                      const pid = detail()?.poster.poster_id;
                      const token = getAccessToken();
                      const eid = entity.entity_id;
                      if (!pid || !token || !eid) return;
                      try {
                        await patchEntity(pid, eid, updated, token);
                        setEntitySheetIndex(null);
                        await refetchDetail();
                      } catch (e: any) {
                        showError(e?.message ?? "Failed to update entity");
                      }
                    }}
                    onRemove={async () => {
                      const pid = detail()?.poster.poster_id;
                      const token = getAccessToken();
                      const eid = entity.entity_id;
                      if (!pid || !token || !eid) return;
                      try {
                        await removeEntity(pid, eid, token);
                        setEntitySheetIndex(null);
                        await refetchDetail();
                      } catch (e: any) {
                        showError(e?.message ?? "Failed to remove entity");
                      }
                    }}
                    onClose={() => setEntitySheetIndex(null)}
                  />
                );
              })()}
            </Show>

          </div>

          {/* Sidebar */}
          <div class="event-page-sidebar">
            <Show when={similarEvents().length > 0}>
              <span class="event-page-section-label">
                {similarMatchedByType()
                  ? "Similar Events"
                  : `More in ${venueCity() ?? "your city"}`}
              </span>
              <For each={similarEvents()}>
                {(ev) => <SimilarEventRow event={ev} />}
              </For>
              <a
                class="event-page-explore-link"
                href={(() => {
                  const et = currentEventType();
                  return et ? `/?tab=${encodeURIComponent(et)}` : '/';
                })()}
                onClick={(e) => {
                  if (
                    !e.metaKey &&
                    !e.ctrlKey &&
                    !e.shiftKey &&
                    e.button === 0
                  ) {
                    e.preventDefault();
                    const et = currentEventType();
                    navigate(et ? `/?tab=${encodeURIComponent(et)}` : '/');
                  }
                }}
              >
                Explore similar <ChevronRightIcon />
              </a>
            </Show>
          </div>
        </div>
      </Show>

      {/* Error or not found — clean centered state */}
      <Show when={!detail() && !detail.loading}>
        <div class="event-page-empty">
          <div class="event-page-empty-icon">
            <CompassIcon />
          </div>
          <span class="event-page-empty-heading">
            {fetchError() ? "Something went wrong" : "Event not found"}
          </span>
          <span class="event-page-empty-body">
            {fetchError()
              ? "We couldn't load this event."
              : "This event may have been removed, renamed, or the link you followed might be outdated."}
          </span>
          <div style="display: flex; gap: 0.5rem; flex-wrap: wrap; justify-content: center;">
            <Show when={fetchError()}>
              <button
                type="button"
                class="event-page-empty-cta"
                onClick={() => refetchDetail()}
              >
                Retry
              </button>
            </Show>
            <button
              type="button"
              class="event-page-empty-cta"
              onClick={handleBack}
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <polyline points="15 18 9 12 15 6" />
              </svg>
              Back to events
            </button>
          </div>
        </div>
      </Show>

      {/* Modals */}
      <Show when={eventSummary()}>
        <CalendarModal
          open={showCalendarModal()}
          onOpenChange={setShowCalendarModal}
          event={eventSummary()!}
          detail={detail()}
        />
      </Show>
      <CropDialog
        open={crop.showCropDialog()}
        onOpenChange={crop.setShowCropDialog}
        imageUrl={crop.pendingCropUrl()}
        onCropApplied={crop.handleCropApplied}
      />

      <Footer />

      <Show when={lightbox.lightboxSrc()}>
        {(src) => (
          <div
            class={`image-lightbox${lightbox.lightboxClosing() ? " image-lightbox--closing" : ""}`}
            onClick={lightbox.closeLightbox}
          >
            <img
              src={src()}
              alt={title()}
              class={`image-lightbox-img${lightbox.lightboxClosing() ? " image-lightbox-img--closing" : ""}`}
            />
          </div>
        )}
      </Show>

      <Show when={isPreviewMode()}>
        <div class="fixed bottom-0 left-0 right-0 z-50 bg-white border-t border-[#1F181414] px-6 py-3 flex items-center justify-between">
          <button
            type="button"
            class="font-mono text-[13px] font-semibold uppercase tracking-[0.04em] text-[#857A70] hover:text-[#5A524A]"
            onClick={handleBack}
          >
            Back to drafts
          </button>
          <button
            type="button"
            class="font-mono text-[13px] font-semibold uppercase tracking-[0.04em] px-5 py-2 rounded bg-[var(--color-action-primary)] text-white hover:bg-[var(--color-action-primary-hover)]"
            onClick={async () => {
              try {
                const token = getAccessToken();
                if (!token) {
                  showError("Please sign in to publish");
                  return;
                }
                const res = await fetch("/api/drafts", {
                  headers: { authorization: `Bearer ${token}` },
                });
                const drafts = (await res.json()) as {
                  id: string;
                  metadata?: { poster_id?: string };
                }[];
                const draft = drafts.find(
                  (d) => d.metadata?.poster_id === params.posterId,
                );
                if (!draft) {
                  showError("Draft not found");
                  return;
                }
                const pubRes = await fetch(`/api/drafts/${draft.id}/publish`, {
                  method: "POST",
                  headers: { authorization: `Bearer ${token}` },
                });
                if (!pubRes.ok) {
                  const body = (await pubRes.json().catch(() => ({}))) as {
                    detail?: string;
                  };
                  showError(body.detail ?? "Failed to publish");
                  return;
                }
                showSuccess("Published!");
                navigate("/publish");
              } catch (err) {
                showError(
                  err instanceof Error ? err.message : "Failed to publish",
                );
              }
            }}
          >
            Publish
          </button>
        </div>
      </Show>
    </div>
  );
}

function InfoSkeleton() {
  return (
    <div class="flex flex-col gap-4" style="animation: modal-overlay-in 0.3s ease">
      <div class="h-4 w-40 rounded" style="background: rgba(31,24,20,0.06)" />
      <div class="h-10 w-72 rounded" style="background: rgba(31,24,20,0.06)" />
      <div class="h-3 w-48 rounded" style="background: rgba(31,24,20,0.06)" />
      <div class="flex gap-2">
        <div class="h-6 w-16 rounded" style="background: rgba(31,24,20,0.06)" />
        <div class="h-6 w-16 rounded" style="background: rgba(31,24,20,0.06)" />
      </div>
    </div>
  );
}

export default EventPage;
