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
  Entity,
  PosterMedia,
} from "@/types/event";
import {
  fetchEventDetail,
  fetchEventDetailBySlug,
  fetchEvents,
  patchEntity,
  addEntity,
  removeEntity,
} from "@/lib/api/events";
import type { EntityPatchPayload } from "@/lib/api/events";
import { getAccessToken, useAuth } from "@/stores/auth";
import {
  createEventSummaryFromDetail,
  createEventPath,
  formatEventType,
} from "@/utils/event";
import { getInitials } from "@/utils/text";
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
import ShareModal from "@/components/ShareModal";
import CalendarModal from "@/components/CalendarModal";
import LikeButton from "@/components/LikeButton";
import { ErrorMessage, Spinner } from "@/components/ui";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import { showError, showSuccess } from "@/lib/toast/runtime";
import { checkCanEdit } from "@/lib/api";
import { storeSignalValue } from "@/lib/storeSignalValue";
import {
  normalizeRichTextParagraph,
  renderInlineMarkdown,
} from "./eventPageRichText";
import { formatEventTimeRange } from "./eventPageTime";
import { resolveEntityDescription } from "./eventPageEntityDescription";
import {
  SPOTIFY_URL_RE,
  SOUNDCLOUD_URL_RE,
  YOUTUBE_URL_RE,
  buildSpotifyEmbedUrl,
  buildSoundCloudEmbedUrl,
  buildYouTubeEmbedUrl,
  extractEmbedUrls,
  extractSpotifyCanonicalUrl,
  detectEmbedPlatform,
  resolveToEmbedUrl,
  mergeEmbedsForSave,
} from "./eventPageEmbeds";
import { useEventPageEditSession } from "./useEventPageEditSession";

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

// ---- Entity helpers ----

function getEntityInitials(name: string): string {
  return getInitials(name);
}

const SOUNDCLOUD_DEFAULT_AVATAR_RE = /sndcdn\.com\/images\/default_avatar/;

function getEntityAvatarUrl(entity: Entity): string | null {
  const spotify = entity.spotify?.images?.[0]?.url;
  if (spotify) return spotify;
  const sc = entity.soundcloud?.avatar_url;
  if (sc && !SOUNDCLOUD_DEFAULT_AVATAR_RE.test(sc)) return sc;
  return null;
}

/** Fetch Spotify oEmbed thumbnail URL (public endpoint, no auth). */
async function fetchSpotifyOembedThumbnail(
  spotifyUrl: string,
  signal?: AbortSignal,
): Promise<string | null> {
  const canonical = extractSpotifyCanonicalUrl(spotifyUrl);
  if (!canonical) return null;
  try {
    const res = await fetch(
      `https://open.spotify.com/oembed?url=${encodeURIComponent(canonical)}`,
      { signal },
    );
    if (!res.ok) return null;
    const data = await res.json();
    return (data as { thumbnail_url?: string }).thumbnail_url ?? null;
  } catch {
    return null;
  }
}

function getEntityLocation(entity: Entity): string | null {
  const gp = entity.google_places;
  if (!gp) return null;
  if (gp.city && gp.country) return `${gp.city}, ${gp.country}`;
  if (gp.city) return gp.city;
  return gp.address ?? null;
}

/** Build a Google Maps search URL from venue name + city. */
function buildGoogleMapsSearchUrl(
  venueName: string,
  city?: string | null,
): string {
  const q = city ? `${venueName}, ${city}` : venueName;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

function getEntityTypeLabel(entity: Entity): string {
  return humanizeEntityRole(entity.event_role || entity.entity_type);
}

function humanizeEntityRole(role: string): string {
  return role.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

function normalizeEntityRole(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, "_");
}

function getEntitySubtitle(entity: Entity, isVenue: boolean): string | null {
  if (isVenue) return getEntityLocation(entity);
  const desc = resolveEntityDescription(entity);
  if (desc) return desc;
  if (entity.event_role) {
    return humanizeEntityRole(entity.event_role);
  }
  return null;
}

function applyEntityPatch(
  entity: Entity,
  patch: EntityPatchPayload | undefined,
): Entity {
  if (!patch) return entity;
  return {
    ...entity,
    ...patch,
    social_media: patch.social_media ?? entity.social_media,
  };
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

function getEntitySocialLinks(
  entity: Entity,
): Array<{ type: string; url: string }> {
  const links: Array<{ type: string; url: string }> = [];
  const push = (type: string, raw: string | undefined | null) => {
    if (!raw) return;
    const url = safeUrl(raw);
    if (url) links.push({ type, url });
  };
  const sm = entity.social_media;
  push("instagram", sm?.instagram);
  push("spotify", entity.spotify?.url);
  push("soundcloud", entity.soundcloud?.url);
  push("youtube", sm?.youtube);
  push("bandcamp", sm?.bandcamp);
  push("facebook", sm?.facebook);
  push("website", sm?.website);
  if (!links.some((l) => l.type === "website"))
    push("website", entity.google_places?.website);
  // Maps link: simple Google Maps search with venue name + city
  if (entity.google_places) {
    const gp = entity.google_places;
    const mapsUrl = buildGoogleMapsSearchUrl(gp.name ?? entity.name, gp.city);
    links.push({ type: "maps", url: mapsUrl });
  }
  return links;
}

// ---- Tags from EventDetail ----

function collectEventTags(detail: EventDetail): string[] {
  const tags: string[] = [];

  // Prefer structured genre_tags, fall back to legacy genres
  const genreTags = detail.event.genre_tags ?? detail.event.genres ?? [];
  for (const g of genreTags) {
    if (g && !tags.includes(g)) tags.push(g);
  }

  // Add vibe_tags
  const vibeTags = detail.event.vibe_tags ?? [];
  for (const v of vibeTags) {
    if (v && !tags.includes(v) && tags.length < 6) tags.push(v);
  }

  return tags.slice(0, 6);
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

function ExternalLinkIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <path d="M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6" />
      <polyline points="15 3 21 3 21 9" />
      <line x1="10" y1="14" x2="21" y2="3" />
    </svg>
  );
}

function InstagramIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <rect x="2" y="2" width="20" height="20" rx="5" ry="5" />
      <path d="M16 11.37A4 4 0 1112.63 8 4 4 0 0116 11.37z" />
      <line x1="17.5" y1="6.5" x2="17.51" y2="6.5" />
    </svg>
  );
}

function SpotifyIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <circle cx="12" cy="12" r="10" />
      <path d="M8 15c2.5-1 5.5-1 8 .5" />
      <path d="M7 12.5c3-1.5 7-1.5 10 .5" />
      <path d="M6 10c3.5-1.5 8.5-1.5 12 .5" />
    </svg>
  );
}

function SoundCloudIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <path d="M3 18v-4m3 4v-6m3 6v-8m3 8V8a4 4 0 014-4c1.5 0 2.8.8 3.5 2H20a2 2 0 010 4h-5v8" />
    </svg>
  );
}

function YouTubeIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <path d="M22.54 6.42a2.78 2.78 0 00-1.94-2C18.88 4 12 4 12 4s-6.88 0-8.6.46a2.78 2.78 0 00-1.94 2A29 29 0 001 11.75a29 29 0 00.46 5.33A2.78 2.78 0 003.4 19.1c1.72.46 8.6.46 8.6.46s6.88 0 8.6-.46a2.78 2.78 0 001.94-2 29 29 0 00.46-5.25 29 29 0 00-.46-5.43z" />
      <polygon points="9.75 15.02 15.5 11.75 9.75 8.48 9.75 15.02" />
    </svg>
  );
}

function FacebookIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <path d="M18 2h-3a5 5 0 00-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 011-1h3z" />
    </svg>
  );
}

function GlobeIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 014 10 15.3 15.3 0 01-4 10 15.3 15.3 0 01-4-10 15.3 15.3 0 014-10z" />
    </svg>
  );
}

function entityLinkIcon(type: string) {
  switch (type) {
    case "instagram":
      return <InstagramIcon />;
    case "spotify":
      return <SpotifyIcon />;
    case "soundcloud":
      return <SoundCloudIcon />;
    case "youtube":
      return <YouTubeIcon />;
    case "facebook":
      return <FacebookIcon />;
    case "maps":
      return <LocationIcon />;
    case "bandcamp":
      return <ExternalLinkIcon />;
    case "website":
    default:
      return <GlobeIcon />;
  }
}

function detectPlatformFromUrl(url: string): string {
  const domain = url.toLowerCase();
  if (domain.includes("instagram.com")) return "instagram";
  if (domain.includes("spotify.com")) return "spotify";
  if (domain.includes("soundcloud.com")) return "soundcloud";
  if (domain.includes("youtube.com") || domain.includes("youtu.be"))
    return "youtube";
  if (domain.includes("bandcamp.com")) return "bandcamp";
  if (domain.includes("facebook.com")) return "facebook";
  if (domain.includes("tiktok.com")) return "tiktok";
  if (domain.includes("twitter.com") || domain.includes("x.com"))
    return "twitter";
  return "website";
}

function entityLinkLabel(type: string): string {
  switch (type) {
    case "instagram":
      return "Instagram";
    case "spotify":
      return "Spotify";
    case "soundcloud":
      return "SoundCloud";
    case "youtube":
      return "YouTube";
    case "facebook":
      return "Facebook";
    case "bandcamp":
      return "Bandcamp";
    case "maps":
      return "Directions";
    case "website":
    default:
      return "Website";
  }
}

// ---- Entity Row ----

/** Deterministic color from entity name for avatar background. */
function entityAvatarColor(name: string): string {
  const colors = [
    "#2D5A3D",
    "#4A3B6B",
    "#6B3A3A",
    "#3A5A6B",
    "#5A4A2D",
    "#3D5A4A",
    "#5A3A5A",
  ];
  const hash = name
    .split("")
    .reduce((acc, c) => ((acc << 5) - acc + c.charCodeAt(0)) | 0, 0);
  return colors[Math.abs(hash) % colors.length];
}

function EntityRow(props: {
  entity: Entity;
  isVenue?: boolean;
  oembedAvatarUrl?: string | null;
  onClick?: () => void;
}) {
  const avatarUrl = () =>
    getEntityAvatarUrl(props.entity) ?? props.oembedAvatarUrl ?? null;
  const subtitle = () => getEntitySubtitle(props.entity, !!props.isVenue);
  const typeLabel = () => getEntityTypeLabel(props.entity);
  const links = () => getEntitySocialLinks(props.entity);
  const isRound = () => !props.isVenue;

  return (
    <div class="event-page-entity-row" onClick={() => props.onClick?.()}>
      <div
        class="event-page-entity-avatar"
        classList={{ "event-page-entity-avatar--round": isRound() }}
        style={
          !avatarUrl() && !props.isVenue
            ? { background: entityAvatarColor(props.entity.name) }
            : undefined
        }
      >
        <Show
          when={avatarUrl()}
          fallback={getEntityInitials(props.entity.name)}
        >
          <img src={avatarUrl()!} alt={props.entity.name} loading="lazy" />
        </Show>
      </div>
      <div class="event-page-entity-info">
        <div class="event-page-entity-name-row">
          <span class="event-page-entity-name">{props.entity.name}</span>
          <span class="event-page-entity-type">{typeLabel()}</span>
        </div>
        <Show when={subtitle()}>
          <span class="event-page-entity-subtitle">{subtitle()}</span>
        </Show>
      </div>
      <div class="event-page-entity-actions">
        <For each={links()}>
          {(link) => (
            <a
              class="event-page-entity-action"
              href={link.url}
              target="_blank"
              rel="noopener noreferrer"
              title={entityLinkLabel(link.type)}
              onClick={(e) => e.stopPropagation()}
            >
              {entityLinkIcon(link.type)}
            </a>
          )}
        </For>
      </div>
      <div class="event-page-entity-chevron">
        <ChevronRightIcon />
      </div>
    </div>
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

// ---- Entity Sheet (expanded entity detail) ----

function EntitySheet(props: {
  entity: Entity;
  isVenue?: boolean;
  isEditing?: boolean;
  isCreating?: boolean;
  onClose: () => void;
  onEntityPatch?: (
    entityId: string | number,
    patch: {
      description?: string;
      event_role?: string;
      social_media?: Record<string, string>;
      spotify?: Record<string, unknown> | null;
      soundcloud?: Record<string, unknown> | null;
    },
  ) => void;
  onCreate?: (
    name: string,
    entityType: string,
    opts?: { description?: string },
  ) => Promise<void>;
  relatedEvents?: EventSummary[];
  onEntityRefClick?: (e: MouseEvent) => void;
  onEntityRefKeyDown?: (e: KeyboardEvent) => void;
  /** Event-level embed URLs matched to this entity (fallback when entity enrichment is incomplete). */
  eventEmbedUrls?: Array<{ url: string; platform: string; context?: string }>;
  oembedAvatarUrl?: string | null;
  /** Whether the embed was removed in a previous sheet session (persisted by parent). */
  embedRemoved?: boolean;
  /** Notify parent that the embed was removed (persists across sheet open/close). */
  onEmbedRemoved?: () => void;
}) {
  const location = () => getEntityLocation(props.entity);
  const typeLabel = () => getEntityTypeLabel(props.entity);
  const links = () => getEntitySocialLinks(props.entity);
  const description = () => resolveEntityDescription(props.entity);
  const editableRole = () =>
    props.entity.event_role
      ? humanizeEntityRole(props.entity.event_role)
      : typeLabel();
  const upcomingLabel = () => `Upcoming at ${props.entity.name}`;

  // Create mode state
  const ENTITY_TYPES = [
    "Artist",
    "DJ",
    "Band",
    "Venue",
    "Speaker",
    "Org",
  ] as const;
  const ENTITY_TYPE_MAP: Record<string, string> = { Org: "Organization" };
  const NAME_PLACEHOLDER_MAP: Record<string, string> = {
    Artist: "Artist name",
    DJ: "DJ name",
    Band: "Band name",
    Venue: "Venue name",
    Speaker: "Speaker name",
    Org: "Organization name",
  };
  const [selectedType, setSelectedType] = createSignal(
    props.entity.entity_type || "Artist",
  );
  const [typeDropdownOpen, setTypeDropdownOpen] = createSignal(false);
  let dropdownRef: HTMLDivElement | undefined;

  // Close dropdown on outside click
  createEffect(() => {
    if (!typeDropdownOpen()) return;
    const handleClick = (e: MouseEvent) => {
      if (dropdownRef && !dropdownRef.contains(e.target as Node)) {
        setTypeDropdownOpen(false);
      }
    };
    document.addEventListener("click", handleClick, true);
    onCleanup(() => document.removeEventListener("click", handleClick, true));
  });

  const [creating, setCreating] = createSignal(false);
  const [createDescription, setCreateDescription] = createSignal("");
  const [createLinks, setCreateLinks] = createSignal<
    Array<{ platform: string; url: string }>
  >([]);
  const [showLinkInput, setShowLinkInput] = createSignal(false);
  let nameRef: HTMLElement | undefined;

  // Local edit state for social links
  const [editedLinks, setEditedLinks] = createSignal<Record<
    string,
    string
  > | null>(null);
  const currentSocialMedia = () =>
    editedLinks() ?? props.entity.social_media ?? {};
  const editableDescription = () =>
    props.entity.description ?? description() ?? "";
  const [addingLink, setAddingLink] = createSignal(false);
  // Entity embed edit state: null = use live data, object = overridden.
  // Restore previous removal from parent-persisted flag so the embed
  // stays hidden when the sheet is closed and reopened.
  const [embedOverride, setEmbedOverride] = createSignal<{
    removed: boolean;
    url?: string;
    platform?: string;
  } | null>(props.embedRemoved ? { removed: true } : null);
  const [embedEditing, setEmbedEditing] = createSignal(false);
  const [embedInputValue, setEmbedInputValue] = createSignal("");
  const [embedInputError, setEmbedInputError] = createSignal<string | null>(null);
  let originalRoleRef = "";
  let originalEntityDescRef = "";

  const saveSocialLinks = (links: Record<string, string>) => {
    if (props.onEntityPatch) {
      props.onEntityPatch(props.entity.entity_id, { social_media: links });
    }
  };

  function handleEntityEmbedRemove() {
    // Determine which embed is active BEFORE setting the override,
    // since setEmbedOverride synchronously invalidates spotifyEmbedUrl().
    const activeEmbed = spotifyEmbedUrl() ? "spotify" : "soundcloud";
    setEmbedOverride({ removed: true });
    // Persist removal in parent so it survives sheet close/reopen.
    props.onEmbedRemoved?.();
    // Only patch entity enrichment if the embed is entity-owned, not from
    // event-level fallback (eventEmbedUrls). Patching event-level data via
    // entity fields is a no-op that reverts after refetch.
    const hasOwnEmbed = activeEmbed === "spotify"
      ? !!(props.entity.spotify?.url || props.entity.spotify?.spotify_id)
      : !!props.entity.soundcloud?.url;
    if (!hasOwnEmbed) return;
    if (activeEmbed === "spotify") {
      props.onEntityPatch?.(props.entity.entity_id, { spotify: {} });
    } else {
      props.onEntityPatch?.(props.entity.entity_id, { soundcloud: {} });
    }
  }

  function handleEntityEmbedApply() {
    const val = embedInputValue().trim();
    if (!val) return;
    const resolved = resolveToEmbedUrl(val);
    if (!resolved) {
      setEmbedInputError("Not a valid Spotify, SoundCloud, or YouTube URL");
      return;
    }
    if (resolved.platform === "youtube") {
      setEmbedInputError("YouTube embeds are not supported for artist profiles");
      return;
    }
    setEmbedOverride({ removed: false, url: val, platform: resolved.platform });
    setEmbedEditing(false);
    setEmbedInputValue("");
    setEmbedInputError(null);
    // Patch the entity's enrichment field with the new URL
    if (resolved.platform === "spotify") {
      props.onEntityPatch?.(props.entity.entity_id, {
        spotify: { url: val },
        soundcloud: {},
      });
    } else {
      props.onEntityPatch?.(props.entity.entity_id, {
        soundcloud: { url: val },
        spotify: {},
      });
    }
  }

  function handleEntityEmbedCancel() {
    setEmbedEditing(false);
    setEmbedInputValue("");
    setEmbedInputError(null);
  }

  const spotifyEmbedUrl = () => {
    const override = embedOverride();
    if (override) {
      if (override.removed) return null;
      if (override.platform === "spotify" && override.url)
        return buildSpotifyEmbedUrl(override.url);
      if (override.platform && override.platform !== "spotify") return null;
    }
    const spotify = props.entity.spotify;
    if (spotify) {
      if (spotify.url) {
        const embed = buildSpotifyEmbedUrl(spotify.url);
        if (embed) return embed;
      }
      if (spotify.spotify_id) {
        const embed = buildSpotifyEmbedUrl(
          `https://open.spotify.com/artist/${spotify.spotify_id}`,
        );
        if (embed) return embed;
      }
    }
    // Fallback: event-level embed matched to this entity
    for (const fb of props.eventEmbedUrls ?? []) {
      if (fb.platform === "spotify") {
        const embed = buildSpotifyEmbedUrl(fb.url);
        if (embed) return embed;
      }
    }
    return null;
  };

  const soundcloudEmbedUrl = () => {
    const override = embedOverride();
    if (override) {
      if (override.removed) return null;
      if (override.platform === "soundcloud" && override.url)
        return buildSoundCloudEmbedUrl(override.url);
      if (override.platform && override.platform !== "soundcloud") return null;
    }
    const sc = props.entity.soundcloud;
    if (sc?.url) {
      const embed = buildSoundCloudEmbedUrl(sc.url);
      if (embed) return embed;
    }
    // Fallback: event-level embed matched to this entity
    for (const fb of props.eventEmbedUrls ?? []) {
      if (fb.platform === "soundcloud") {
        const embed = buildSoundCloudEmbedUrl(fb.url);
        if (embed) return embed;
      }
    }
    return null;
  };

  // Lock background scroll while sheet is open
  const prevOverflow = document.body.style.overflow;
  document.body.style.overflow = "hidden";
  onCleanup(() => {
    document.body.style.overflow = prevOverflow;
  });

  const handleOverlayClick = (e: MouseEvent) => {
    if (e.target === e.currentTarget) props.onClose();
  };

  return (
    <div class="entity-sheet-overlay" onClick={handleOverlayClick}>
      <div class="entity-sheet">
        {/* Header */}
        <div class="entity-sheet-header">
          <Show
            when={!props.isCreating}
            fallback={
              <div class="entity-sheet-type-dropdown-wrap" ref={dropdownRef}>
                <button
                  type="button"
                  class="entity-sheet-type-trigger entity-sheet-type"
                  aria-expanded={typeDropdownOpen()}
                  onClick={() => setTypeDropdownOpen((v) => !v)}
                >
                  {ENTITY_TYPE_MAP[selectedType()] ?? selectedType()}
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <polyline points="6 9 12 15 18 9" />
                  </svg>
                </button>
                <Show when={typeDropdownOpen()}>
                  <div class="entity-sheet-type-dropdown">
                    <For each={ENTITY_TYPES}>
                      {(t) => (
                        <button
                          type="button"
                          class="entity-sheet-type-option"
                          classList={{
                            "entity-sheet-type-option--active":
                              selectedType() === t,
                          }}
                          onClick={() => {
                            setSelectedType(t);
                            setTypeDropdownOpen(false);
                          }}
                        >
                          {ENTITY_TYPE_MAP[t] ?? t}
                        </button>
                      )}
                    </For>
                  </div>
                </Show>
              </div>
            }
          >
            <span
              class="entity-sheet-type"
              contentEditable={!!props.isEditing}
              classList={{ "event-page-editable": !!props.isEditing }}
              data-placeholder="Role"
              onPaste={handlePlainTextPaste}
              onDrop={handlePlainTextDrop}
              onFocus={(e) => {
                originalRoleRef = e.currentTarget.textContent ?? "";
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  e.currentTarget.blur();
                }
                if (e.key === "Escape") {
                  e.preventDefault();
                  e.stopPropagation();
                  e.currentTarget.textContent = originalRoleRef;
                  e.currentTarget.blur();
                }
              }}
              onBlur={(e) => {
                if (props.isEditing && props.onEntityPatch) {
                  const normalizedRole = normalizeEntityRole(
                    e.currentTarget.textContent ?? "",
                  );
                  const currentRole = props.entity.event_role ?? "";
                  const defaultRole = normalizeEntityRole(typeLabel());
                  if (!normalizedRole || normalizedRole === currentRole) return;
                  if (!currentRole && normalizedRole === defaultRole) return;
                  props.onEntityPatch(props.entity.entity_id, {
                    event_role: normalizedRole,
                  });
                }
              }}
            >
              {editableRole()}
            </span>
          </Show>
          <button
            type="button"
            class="entity-sheet-close"
            onClick={props.onClose}
            aria-label="Close"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {/* Info */}
        <div class="entity-sheet-info">
          <Show
            when={props.isCreating}
            fallback={<h2 class="entity-sheet-name">{props.entity.name}</h2>}
          >
            <h2
              ref={(el) => {
                nameRef = el;
                el.textContent = "";
                setTimeout(() => el.focus(), 50);
              }}
              class="entity-sheet-name entity-sheet-name--create"
              contentEditable={true}
              data-placeholder={
                NAME_PLACEHOLDER_MAP[selectedType()] ?? `${selectedType()} name`
              }
              onPaste={handlePlainTextPaste}
              onDrop={handlePlainTextDrop}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  e.currentTarget.blur();
                }
              }}
            />
          </Show>
          <Show when={location()}>
            <div class="entity-sheet-location">
              <LocationIcon />
              <span>{location()}</span>
            </div>
          </Show>
          <Show when={description() || props.isEditing || props.isCreating}>
            <Show
              when={props.isEditing}
              fallback={
                <div
                  class="entity-sheet-description"
                  onClick={props.onEntityRefClick}
                  onKeyDown={props.onEntityRefKeyDown}
                >
                  <For each={description()!.split("\n\n")}>
                    {(para) => <p innerHTML={renderInlineMarkdown(para)} />}
                  </For>
                </div>
              }
            >
              <div
                ref={(el) => {
                  el.innerText = editableDescription();
                  originalEntityDescRef = el.innerText;
                }}
                class="entity-sheet-description entity-sheet-description-editable"
                contentEditable={true}
                data-placeholder="Add a description..."
                onPaste={handlePlainTextPaste}
                onDrop={handlePlainTextDrop}
                onFocus={(e) => {
                  originalEntityDescRef = e.currentTarget.innerText;
                }}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    e.preventDefault();
                    e.stopPropagation();
                    e.currentTarget.innerText = originalEntityDescRef;
                    e.currentTarget.blur();
                  }
                }}
                onBlur={(e) => {
                  const text = e.currentTarget.innerText.trim();
                  if (text === originalEntityDescRef.trim()) return;
                  if (props.isCreating) {
                    setCreateDescription(text);
                  } else {
                    props.onEntityPatch?.(props.entity.entity_id, {
                      description: text,
                    });
                  }
                }}
              />
            </Show>
          </Show>
        </div>

        {/* Social action buttons / editable links */}
        <Show
          when={props.isCreating}
          fallback={
            <Show
              when={props.isEditing}
              fallback={
                <Show when={links().length > 0}>
                  <div class="entity-sheet-actions">
                    <For each={links()}>
                      {(link) => (
                        <a
                          class="entity-sheet-action-btn"
                          href={link.url}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          {entityLinkIcon(link.type)}
                          <span>{entityLinkLabel(link.type)}</span>
                        </a>
                      )}
                    </For>
                  </div>
                </Show>
              }
            >
              <div class="entity-sheet-links-editor">
                <span class="entity-sheet-links-label">Social Links</span>
                <For each={Object.entries(currentSocialMedia())}>
                  {([key, url]) => (
                    <div class="entity-sheet-link-row">
                      <span class="entity-sheet-link-key">{key}</span>
                      <input
                        type="url"
                        class="entity-sheet-link-input"
                        value={url}
                        onBlur={(e) => {
                          const updated = {
                            ...currentSocialMedia(),
                            [key]: e.currentTarget.value,
                          };
                          if (!e.currentTarget.value) delete updated[key];
                          setEditedLinks(updated);
                          saveSocialLinks(updated);
                        }}
                      />
                      <button
                        type="button"
                        class="entity-sheet-link-remove"
                        onClick={() => {
                          const updated = { ...currentSocialMedia() };
                          delete updated[key];
                          setEditedLinks(updated);
                          saveSocialLinks(updated);
                        }}
                      >
                        &times;
                      </button>
                    </div>
                  )}
                </For>
                <Show
                  when={addingLink()}
                  fallback={
                    <button
                      type="button"
                      class="entity-sheet-action-btn"
                      onClick={() => setAddingLink(true)}
                    >
                      + Add link
                    </button>
                  }
                >
                  <form
                    class="entity-sheet-add-link-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const data = new FormData(e.currentTarget);
                      const key = (data.get("key") as string)
                        ?.trim()
                        .toLowerCase();
                      const url = (data.get("url") as string)?.trim();
                      if (key && url) {
                        const updated = { ...currentSocialMedia(), [key]: url };
                        setEditedLinks(updated);
                        saveSocialLinks(updated);
                      }
                      setAddingLink(false);
                    }}
                  >
                    <input
                      name="key"
                      type="text"
                      class="entity-sheet-link-input"
                      placeholder="Type (e.g. instagram)"
                      autofocus
                      onKeyDown={(e) => {
                        if (e.key === "Escape") {
                          e.preventDefault();
                          setAddingLink(false);
                        }
                      }}
                    />
                    <input
                      name="url"
                      type="url"
                      class="entity-sheet-link-input"
                      placeholder="https://…"
                      onKeyDown={(e) => {
                        if (e.key === "Escape") {
                          e.preventDefault();
                          setAddingLink(false);
                        }
                      }}
                    />
                    <div class="entity-sheet-add-link-buttons">
                      <button type="submit" class="entity-sheet-action-btn">
                        Add
                      </button>
                      <button
                        type="button"
                        class="entity-sheet-action-btn"
                        onClick={() => setAddingLink(false)}
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                </Show>
              </div>
            </Show>
          }
        >
          {/* Create mode: simplified URL-only link input */}
          <div class="entity-sheet-links-editor">
            <span class="entity-sheet-links-label">Links</span>
            <For each={createLinks()}>
              {(link) => (
                <div class="entity-sheet-link-row">
                  {entityLinkIcon(link.platform)}
                  <span class="entity-sheet-link-key">
                    {entityLinkLabel(link.platform)}
                  </span>
                </div>
              )}
            </For>
            <Show
              when={showLinkInput()}
              fallback={
                <button
                  type="button"
                  class="entity-sheet-action-btn"
                  style="border-bottom: 1px solid rgba(31,24,20,0.08); border-radius: 0; box-shadow: none; padding-left: 0;"
                  onClick={() => setShowLinkInput(true)}
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    style="width:14px;height:14px"
                  >
                    <line x1="12" y1="5" x2="12" y2="19" />
                    <line x1="5" y1="12" x2="19" y2="12" />
                  </svg>
                  <span>Add a link</span>
                </button>
              }
            >
              <input
                type="url"
                class="entity-sheet-link-input"
                placeholder="Paste a link..."
                autofocus
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    const url = e.currentTarget.value.trim();
                    if (url) {
                      const platform = detectPlatformFromUrl(url);
                      setCreateLinks((prev) => [...prev, { platform, url }]);
                      e.currentTarget.value = "";
                    }
                  }
                  if (e.key === "Escape") {
                    e.preventDefault();
                    setShowLinkInput(false);
                  }
                }}
                onBlur={(e) => {
                  const url = e.currentTarget.value.trim();
                  if (url) {
                    const platform = detectPlatformFromUrl(url);
                    setCreateLinks((prev) => [...prev, { platform, url }]);
                  }
                  setShowLinkInput(false);
                }}
              />
            </Show>
          </div>
        </Show>

        {/* Spotify / SoundCloud embed */}
        <Show when={spotifyEmbedUrl() || soundcloudEmbedUrl()}>
          {(_) => {
            const embedSrc = () => spotifyEmbedUrl() ?? soundcloudEmbedUrl();
            const embedHeight = () => spotifyEmbedUrl() ? "152" : "166";
            return (
              <div class="entity-sheet-embed" classList={{ "event-page-embed-shell": !!props.isEditing }}>
                <Show when={props.isEditing && !embedEditing()}>
                  <div class="event-page-embed-toolbar">
                    <button
                      type="button"
                      class="event-page-embed-btn"
                      onClick={() => {
                        setEmbedEditing(true);
                        setEmbedInputError(null);
                      }}
                    >
                      Change
                    </button>
                    <button
                      type="button"
                      class="event-page-embed-btn event-page-embed-btn--danger"
                      onClick={handleEntityEmbedRemove}
                    >
                      Remove
                    </button>
                  </div>
                </Show>
                <iframe
                  src={embedSrc()!}
                  width="100%"
                  height={embedHeight()}
                  allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
                  loading="lazy"
                  style="border-radius: 12px; border: 0;"
                />
                <Show when={props.isEditing && embedEditing()}>
                  <div class="event-page-embed-url-input">
                    <div>
                      <input
                        type="text"
                        placeholder="Paste Spotify, SoundCloud, or YouTube URL..."
                        value={embedInputValue()}
                        onInput={(e) => {
                          setEmbedInputValue(e.currentTarget.value);
                          setEmbedInputError(null);
                        }}
                        onKeyDown={(e) => {
                          if (e.key === "Escape") {
                            e.stopPropagation();
                            handleEntityEmbedCancel();
                          }
                          if (e.key === "Enter") handleEntityEmbedApply();
                        }}
                        style="width: 100%; height: 24px; padding: 0 8px; border: 1px solid rgba(139, 69, 19, 0.15); border-radius: 4px; font-size: 10px; outline: none; background: transparent; box-sizing: border-box;"
                        ref={(el) => setTimeout(() => el.focus(), 0)}
                      />
                      <Show when={embedInputError()}>
                        <div style="color: #993006; font-size: 12px; margin-top: 4px;">
                          {embedInputError()}
                        </div>
                      </Show>
                    </div>
                    <div class="event-page-embed-url-actions">
                      <button
                        type="button"
                        class="event-page-btn-primary"
                        style="height: 24px; padding: 0 10px; font-size: 10px;"
                        onClick={handleEntityEmbedApply}
                      >
                        Apply
                      </button>
                      <button
                        type="button"
                        class="event-page-btn-secondary"
                        style="height: 24px; padding: 0 10px; font-size: 10px;"
                        onClick={handleEntityEmbedCancel}
                      >
                        <span>Cancel</span>
                      </button>
                    </div>
                  </div>
                </Show>
              </div>
            );
          }}
        </Show>

        {/* Upcoming events at this venue */}
        <Show
          when={
            props.isVenue &&
            props.relatedEvents &&
            props.relatedEvents.length > 0
          }
        >
          <div class="entity-sheet-upcoming">
            <span class="entity-sheet-upcoming-label">{upcomingLabel()}</span>
            <For each={props.relatedEvents}>
              {(ev) => (
                <A class="entity-sheet-event-row" href={createEventPath(ev)} onClick={props.onClose}>
                  <div class="entity-sheet-date-badge">
                    <DateBadge
                      datetime={ev.event_datetime}
                      datetimes={ev.event_datetimes}
                    />
                  </div>
                  <div class="entity-sheet-event-info">
                    <span class="entity-sheet-event-title">{ev.title}</span>
                    <Show when={ev.event_type}>
                      <span class="entity-sheet-event-type">
                        {ev.event_type}
                      </span>
                    </Show>
                  </div>
                  <div class="entity-sheet-event-chevron">
                    <ChevronRightIcon />
                  </div>
                </A>
              )}
            </For>
          </div>
        </Show>

        {/* Create button for new entity mode */}
        <Show when={props.isCreating}>
          <div class="entity-sheet-create-actions">
            <button
              type="button"
              class="entity-sheet-action-btn entity-sheet-action-btn--primary"
              disabled={creating()}
              onClick={async () => {
                const name = nameRef?.textContent?.trim();
                if (!name) {
                  nameRef?.focus();
                  nameRef?.classList.add("entity-sheet-name--error");
                  setTimeout(
                    () => nameRef?.classList.remove("entity-sheet-name--error"),
                    600,
                  );
                  return;
                }
                setCreating(true);
                try {
                  const resolvedType =
                    ENTITY_TYPE_MAP[selectedType()] ?? selectedType();
                  const desc = createDescription() || undefined;
                  if (props.onCreate)
                    await props.onCreate(name, resolvedType, {
                      description: desc,
                    });
                } finally {
                  setCreating(false);
                }
              }}
            >
              {creating() ? "Adding..." : "Add"}
            </button>
            <button
              type="button"
              class="entity-sheet-action-btn"
              onClick={props.onClose}
            >
              Cancel
            </button>
          </div>
        </Show>

        <div class="entity-sheet-spacer" />
      </div>
    </div>
  );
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
    props.event.atmosphere_tags?.slice(0, 2).forEach((t) => {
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

import MediaEditModal from "@/components/MediaEditModal/MediaEditModal";
import { POSTER_URL_SEED_PREFIX } from "@/components/MediaEditModal/useMediaEditState";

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
            if (e.currentTarget.checked) {
              props.onUpdate({ free: true });
            } else {
              props.onUpdate({ ...current(), free: false });
            }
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
  const [showShareModal, setShowShareModal] = createSignal(false);
  const [showCalendarModal, setShowCalendarModal] = createSignal(false);
  const [showMediaEditModal, setShowMediaEditModal] = createSignal(false);
  const [stagedMedia, setStagedMedia] = createSignal<PosterMedia[] | null>(
    null,
  );
  const [mediaCommit, setMediaCommit] = createSignal<
    (() => Promise<void>) | null
  >(null);
  const [pendingEntityPatches, setPendingEntityPatches] = createSignal<
    Record<string, EntityPatchPayload>
  >({});
  const [selectedEntity, setSelectedEntity] = createSignal<{
    entity: Entity;
    isVenue: boolean;
  } | null>(null);
  const [creatingEntity, setCreatingEntity] = createSignal(false);
  const [confirmRemoveEntity, setConfirmRemoveEntity] =
    createSignal<Entity | null>(null);
  const [fetchError, setFetchError] = createSignal<string | null>(null);
  const [addingTag, setAddingTag] = createSignal(false);
  const [lightboxSrc, setLightboxSrc] = createSignal<string | null>(null);
  const [lightboxClosing, setLightboxClosing] = createSignal(false);
  const [draftEmbedUrls, setDraftEmbedUrls] = createSignal<
    Array<{ url: string; platform: string; context?: string }> | null
  >(null);
  /** Entity IDs whose embeds were removed during this edit session. */
  const [removedEntityEmbeds, setRemovedEntityEmbeds] = createSignal<Set<string>>(new Set());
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

  const openLightbox = (src: string) => setLightboxSrc(src);
  const closeLightbox = () => {
    setLightboxClosing(true);
    setTimeout(() => {
      setLightboxClosing(false);
      setLightboxSrc(null);
    }, 250);
  };

  createEffect(() => {
    if (!lightboxSrc()) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeLightbox();
    };
    document.addEventListener("keydown", onKey);
    onCleanup(() => document.removeEventListener("keydown", onKey));
  });

  // Inline edit session (replaces PulseEditor overlay)
  function resetEditState() {
    setShowMediaEditModal(false);
    setStagedMedia(null);
    setMediaCommit(null);
    setPendingEntityPatches({});
    setDraftEmbedUrls(null);
    setRemovedEntityEmbeds(new Set<string>());
  }

  const editSession = useEventPageEditSession(
    detail,
    () => detail()?.poster.poster_id,
    {
      onSaveSuccess: async () => {
        resetEditState();
        setSkipCache(true);
        await refetchDetail();
      },
      navigate,
      onCancel: resetEditState,
    },
  );

  editSession.registerPreSaveHook(async () => {
    const pendingMediaCommit = mediaCommit();
    if (pendingMediaCommit) {
      await pendingMediaCommit();
      setMediaCommit(null);
    }

    // Remove event-level embed_urls whose entity embed was removed by the user.
    // Without this, fallback embeds reappear after save + refetch.
    // Read from the draft first so manual embed deletions aren't overwritten.
    const removed = removedEntityEmbeds();
    if (removed.size > 0) {
      const d = detail();
      const eventEmbeds = editSession.draft().embed_urls ?? d?.event.embed_urls;
      if (eventEmbeds?.length) {
        const map = entityEmbedMap();
        const removedUrls = new Set<string>();
        for (const entityId of removed) {
          const embeds = map.get(Number(entityId)) ?? map.get(entityId);
          if (embeds) {
            for (const e of embeds) removedUrls.add(e.url);
          }
        }
        if (removedUrls.size > 0) {
          const filtered = eventEmbeds.filter((e) => !removedUrls.has(e.url));
          editSession.updateDraft("embed_urls", filtered);
        }
      }
    }

    const entityPatches = Object.entries(pendingEntityPatches());
    if (entityPatches.length === 0) return;

    const token = getAccessToken();
    const posterId = detail()?.poster.poster_id;
    if (!token || !posterId) {
      throw new Error("Not authenticated");
    }

    await Promise.all(
      entityPatches.map(([entityId, patch]) =>
        patchEntity(posterId, entityId, patch, token),
      ),
    );
  });

  createEffect(() => {
    if (editSession.isEditing()) return;
    setPendingEntityPatches({});
    setMediaCommit(null);
    setDraftEmbedUrls(null);
    if (!showMediaEditModal()) {
      setStagedMedia(null);
    }
  });

  function stageEntityPatch(
    entityId: string | number,
    patch: EntityPatchPayload,
  ) {
    const key = String(entityId);
    setPendingEntityPatches((previous) => ({
      ...previous,
      [key]: {
        ...previous[key],
        ...patch,
      },
    }));
    editSession.markDirty();
  }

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
    const staged = stagedMedia();
    if (editSession.isEditing() && staged !== null) return staged;
    const media = detail()?.poster_media ?? [];
    // Only inject seed if no real media rows exist (legacy posters without poster_media)
    if (media.length > 0) return media;
    const seed = buildSeedItem(media);
    return seed ? [seed] : [];
  });

  /** Media list for the edit modal — includes seed only when no real media exists. */
  const mediaForModal = createMemo<PosterMedia[]>(() => {
    const staged = stagedMedia();
    if (staged !== null) return staged;
    const media = detail()?.poster_media ?? [];
    if (media.length > 0) return media;
    const seed = buildSeedItem(media);
    return seed ? [seed] : [];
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
    const name = detail()?.venue?.name ?? eventSummary()?.venue_name;
    if (!name) return null;
    const city = detail()?.venue?.google_places?.city ?? venueCity();
    return buildGoogleMapsSearchUrl(name, city);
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
      eventSummary()?.event_type ??
      detail()?.event.type_tags?.[0] ??
      null,
  );
  const editableTags = createMemo(
    () =>
      editSession.draft().atmosphere_tags ??
      detail()?.poster.atmosphere_tags ??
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
  const venueName = createMemo(
    () => detail()?.venue?.name ?? eventSummary()?.venue_name ?? null,
  );
  const venueCity = createMemo(() => {
    const d = detail();
    if (d?.venue?.google_places?.city) return d.venue.google_places.city;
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

  /** Map entity_id → event-level embed URLs for EntitySheet fallback. */
  const entityEmbedMap = createMemo(() => {
    type Embed = { url: string; platform: string; context?: string };
    const d = detail();
    const map = new Map<string | number, Embed[]>();
    if (!d?.event.embed_urls?.length) return map;
    const performers = d.performers ?? [];
    if (!performers.length) return map;

    // Group embeds by context
    const byContext = new Map<string, Embed[]>();
    for (const embed of d.event.embed_urls) {
      const ctx = embed.context ?? "";
      if (!byContext.has(ctx)) byContext.set(ctx, []);
      byContext.get(ctx)!.push(embed);
    }

    // 1. Try matching by event_role ↔ context (distribute by index within role)
    const matched = new Set<string | number>();
    const roleIndex = new Map<string, number>();
    for (const p of performers) {
      if (p.event_role) {
        const embeds = byContext.get(p.event_role);
        if (embeds?.length) {
          const idx = roleIndex.get(p.event_role) ?? 0;
          map.set(p.entity_id, [embeds[idx % embeds.length]]);
          roleIndex.set(p.event_role, idx + 1);
          matched.add(p.entity_id);
        }
      }
    }
    const contextlessEmbeds = byContext.get("") ?? [];

    // Append contextless embeds as secondary fallback for role-matched performers
    // so EntitySheet can use them if the role-matched URL is non-renderable.
    if (contextlessEmbeds.length) {
      let clIdx = 0;
      for (const p of performers) {
        if (!matched.has(p.entity_id)) continue;
        const existing = map.get(p.entity_id) ?? [];
        map.set(p.entity_id, [...existing, contextlessEmbeds[clIdx % contextlessEmbeds.length]]);
        clIdx++;
      }
    }

    if (matched.size === performers.length) return map;

    // 2. Fallback: match headliner embeds by event title, then positional
    const headlinerEmbeds = byContext.get("headliner") ?? [];
    const supportEmbeds = byContext.get("support") ?? [];

    // Try to identify the headliner by matching event title to performer name
    const title = d.event.title?.toLowerCase() ?? "";
    let headlinerIdx = 0;
    if (title && headlinerEmbeds.length) {
      const nameMatch = performers.findIndex(
        (p) => !matched.has(p.entity_id) && title.includes(p.name.toLowerCase()),
      );
      if (nameMatch >= 0) headlinerIdx = nameMatch;
    }

    // Assign headliner embeds to the identified headliner
    if (!matched.has(performers[headlinerIdx].entity_id) && headlinerEmbeds.length) {
      map.set(performers[headlinerIdx].entity_id, headlinerEmbeds);
      matched.add(performers[headlinerIdx].entity_id);
    }

    // Assign support/contextless embeds to remaining unmatched performers.
    // Include both when available so EntitySheet can fall back to contextless
    // if the support URL is non-renderable.
    let supportIdx = 0;
    let contextlessIdx = 0;
    for (const p of performers) {
      if (matched.has(p.entity_id)) continue;
      const embeds: Embed[] = [];
      if (supportEmbeds.length) {
        embeds.push(supportEmbeds[supportIdx % supportEmbeds.length]);
        supportIdx++;
      }
      if (contextlessEmbeds.length) {
        embeds.push(contextlessEmbeds[contextlessIdx % contextlessEmbeds.length]);
        contextlessIdx++;
      }
      if (embeds.length) map.set(p.entity_id, embeds);
    }
    return map;
  });

  /**
   * Lazy oEmbed avatar map: for performers without an existing avatar but with
   * a Spotify embed URL, fetch the thumbnail via the public oEmbed endpoint.
   */
  const [oembedAvatars, setOembedAvatars] = createSignal<
    Map<string | number, string>
  >(new Map());

  createEffect(() => {
    const d = detail();
    if (!d) return;
    const performers = d.performers ?? [];
    const embedMap = entityEmbedMap();
    const toFetch: Array<{ id: string | number; url: string }> = [];
    for (const p of performers) {
      if (getEntityAvatarUrl(p)) continue; // already has avatar
      const embeds = embedMap.get(p.entity_id);
      const spotifyEmbed = embeds?.find((e) => e.platform === "spotify");
      if (spotifyEmbed) toFetch.push({ id: p.entity_id, url: spotifyEmbed.url });
    }
    if (!toFetch.length) return;
    const ac = new AbortController();
    onCleanup(() => ac.abort());
    for (const { id, url } of toFetch) {
      fetchSpotifyOembedThumbnail(url, ac.signal).then((thumb) => {
        if (thumb && !ac.signal.aborted) {
          setOembedAvatars((prev) => {
            const next = new Map(prev);
            next.set(id, thumb);
            return next;
          });
        }
      });
    }
  });

  const aboutExtraParagraphs = createMemo(() => {
    const draftParagraphs = editSession.draft().description_paragraphs;
    if (draftParagraphs !== undefined) return draftParagraphs;
    return aboutParagraphs().slice(1);
  });
  const rawVenue = createMemo(() => detail()?.venue ?? null);
  const rawPerformers = createMemo(() => detail()?.performers ?? []);
  const venue = createMemo(() => {
    const currentVenue = rawVenue();
    if (!currentVenue) return null;
    return applyEntityPatch(
      currentVenue,
      pendingEntityPatches()[String(currentVenue.entity_id)],
    );
  });
  const performers = createMemo(() =>
    rawPerformers().map((entity) =>
      applyEntityPatch(
        entity,
        pendingEntityPatches()[String(entity.entity_id)],
      ),
    ),
  );
  const hasEntities = createMemo(() => !!venue() || performers().length > 0);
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

  const selectedEntityModel = createMemo(() => {
    const selected = selectedEntity();
    if (!selected) return null;
    const entityId = String(selected.entity.entity_id);
    const entity = selected.isVenue
      ? venue()
      : (performers().find(
          (performer) => String(performer.entity_id) === entityId,
        ) ?? selected.entity);
    return entity ? { entity, isVenue: selected.isVenue } : null;
  });

  const [similarEvents] = createResource(
    () => {
      const pid = stablePosterId();
      if (!pid) return null;
      const city = similarCity();
      return city ? { city, excludeId: pid } : null;
    },
    async (input) => {
      if (!input) return [];
      try {
        const r = await fetchEvents({ city: input.city, limit: 8 });
        return r.events
          .filter((e) => e.poster_id !== input.excludeId)
          .slice(0, 4);
      } catch {
        return [];
      }
    },
    { initialValue: [] },
  );

  const isPreviewMode = () => !!params.posterId;

  const handleBack = () => {
    navigate(isPreviewMode() ? "/publish" : "/");
  };

  const activateEntityRef = (target: HTMLElement) => {
    const name = target.dataset.entityName;
    if (!name) return;
    const nameLower = name.toLowerCase();
    // Match against performers
    const match = performers().find((p) => p.name.toLowerCase() === nameLower);
    if (match) {
      setSelectedEntity({ entity: match, isVenue: false });
      return;
    }
    // Match against venue
    const v = venue();
    if (v && v.name.toLowerCase() === nameLower) {
      setSelectedEntity({ entity: v, isVenue: true });
    }
  };

  /** Delegated click handler for [Name](@artist) entity reference links in prose. */
  const handleEntityRefClick = (e: MouseEvent) => {
    const target = (e.target as HTMLElement).closest<HTMLElement>(
      ".event-page-entity-ref",
    );
    if (!target) return;
    e.preventDefault();
    activateEntityRef(target);
  };

  const handleEntityRefKeyDown = (e: KeyboardEvent) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const target = (e.target as HTMLElement).closest<HTMLElement>(
      ".event-page-entity-ref",
    );
    if (!target) return;
    e.preventDefault();
    activateEntityRef(target);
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
            <div class="event-page-poster" style={{ position: "relative" }}>
              <Show
                when={detail()}
                fallback={
                  <div class="flex items-center justify-center w-full h-full">
                    <Spinner size="md" />
                  </div>
                }
              >
                <Show when={posterMedia().length > 0 || stagedMedia() === null}>
                  <PosterMediaGallery
                    media={posterMedia()}
                    fallbackUrl={posterUrl()}
                    title={title()}
                    showNavigation={true}
                    surface="detail"
                    eagerFirstMedia={true}
                    onImageClick={
                      editSession.isEditing() ? undefined : openLightbox
                    }
                  />
                </Show>
                <Show
                  when={posterMedia().length === 0 && stagedMedia() !== null}
                >
                  <div class="event-page-poster-empty">
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.5"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    >
                      <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                      <circle cx="8.5" cy="8.5" r="1.5" />
                      <polyline points="21 15 16 10 5 21" />
                    </svg>
                    <span>No media</span>
                  </div>
                </Show>
                <Show when={editSession.isEditing()}>
                  <button
                    class="media-edit-trigger"
                    onClick={() => setShowMediaEditModal(true)}
                  >
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.5"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    >
                      <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                      <circle cx="8.5" cy="8.5" r="1.5" />
                      <polyline points="21 15 16 10 5 21" />
                    </svg>
                    Edit media
                  </button>
                </Show>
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
                        e.currentTarget.textContent ?? "",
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
                  </div>
                </Show>

                {/* Event type */}
                <Show when={currentEventType() || editSession.isEditing()}>
                  <Show
                    when={editSession.isEditing()}
                    fallback={
                      <p style={{
                        "font-family": "var(--font-mono)",
                        "font-size": "12px",
                        "letter-spacing": "0.04em",
                        "color": "#B8ADA3",
                        "text-transform": "uppercase",
                        "margin": "0 0 4px",
                      }}>
                        {formatEventType(currentEventType())}
                      </p>
                    }
                  >
                    <input
                      ref={(el) => { el.value = currentEventType() ?? ""; }}
                      type="text"
                      style={{
                        "font-family": "var(--font-mono)",
                        "font-size": "12px",
                        "letter-spacing": "0.04em",
                        "text-transform": "uppercase",
                        "color": "#857A70",
                        "background": "transparent",
                        "border": "1px dashed #ccc",
                        "border-radius": "4px",
                        "padding": "2px 6px",
                        "margin": "0 0 4px",
                        "outline": "none",
                        "width": `${Math.max((currentEventType()?.length ?? 10) + 2, 10)}ch`,
                      }}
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
                                  "atmosphere_tags",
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
                              editSession.updateDraft("atmosphere_tags", [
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
                        onClick={handleEntityRefClick}
                        onKeyDown={handleEntityRefKeyDown}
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
                      onClick={() => setShowShareModal(true)}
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
                      onClick={handleEntityRefClick}
                      onKeyDown={handleEntityRefKeyDown}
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
                    <div
                      ref={(el) => {
                        el.innerText = aboutExtraParagraphs().join("\n\n");
                      }}
                      class="event-page-about-editor event-page-editable"
                      contentEditable={true}
                      data-placeholder="Add more details about this event..."
                      onPaste={handlePlainTextPaste}
                      onDrop={handlePlainTextDrop}
                      onInput={(e) => {
                        const text = e.currentTarget.innerText.trim();
                        const paragraphs = text
                          .split(/\n\s*\n/)
                          .map((p) => p.trim())
                          .filter(Boolean);
                        editSession.updateDraft(
                          "description_paragraphs",
                          paragraphs,
                        );
                      }}
                      onBlur={(e) => {
                        const text = e.currentTarget.innerText.trim();
                        const paragraphs = text
                          .split(/\n\s*\n/)
                          .map((p) => p.trim())
                          .filter(Boolean);
                        editSession.updateDraft(
                          "description_paragraphs",
                          paragraphs,
                        );
                      }}
                    />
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
            <Show when={performers().length > 0}>
              <div class="event-page-section">
                <span class="event-page-section-label">Program</span>
                <div class="event-page-section-body">
                  <p
                    innerHTML={renderInlineMarkdown(
                      detail()?.event.lineup_text ??
                        `Featuring ${performers()
                          .map((p) => p.name)
                          .join(
                            ", ",
                          )}${venueName() ? ` at ${venueName()}.` : "."}`,
                    )}
                  />
                </div>
              </div>
            </Show>

            {/* People & Places */}
            <Show when={hasEntities() || editSession.isEditing()}>
              <div class="event-page-section">
                <div class="event-page-section-header-row">
                  <span class="event-page-section-label">People & Places</span>
                  <Show when={editSession.isEditing()}>
                    <button
                      type="button"
                      class="event-page-add-entity-btn"
                      onClick={() => setCreatingEntity(true)}
                    >
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <line x1="12" y1="5" x2="12" y2="19" />
                        <line x1="5" y1="12" x2="19" y2="12" />
                      </svg>
                      <span>Add</span>
                    </button>
                  </Show>
                </div>
                <div class="event-page-entities">
                  <Show when={venue()}>
                    <EntityRow
                      entity={venue()!}
                      isVenue={true}
                      onClick={() =>
                        setSelectedEntity({ entity: venue()!, isVenue: true })
                      }
                    />
                  </Show>
                  <For each={performers()}>
                    {(p) => (
                      <div class="event-page-entity-row-wrapper">
                        <EntityRow
                          entity={p}
                          oembedAvatarUrl={oembedAvatars().get(p.entity_id)}
                          onClick={() =>
                            setSelectedEntity({ entity: p, isVenue: false })
                          }
                        />
                        <Show when={editSession.isEditing()}>
                          <button
                            type="button"
                            class="event-page-entity-remove"
                            title="Remove"
                            onClick={(e) => {
                              e.stopPropagation();
                              setConfirmRemoveEntity(p);
                            }}
                          >
                            &times;
                          </button>
                        </Show>
                      </div>
                    )}
                  </For>
                </div>
              </div>
            </Show>
          </div>

          {/* Sidebar */}
          <div class="event-page-sidebar">
            <Show when={similarEvents().length > 0}>
              <span class="event-page-section-label">Similar Events</span>
              <For each={similarEvents()}>
                {(ev) => <SimilarEventRow event={ev} />}
              </For>
              <a
                class="event-page-explore-link"
                href="/"
                onClick={(e) => {
                  if (
                    !e.metaKey &&
                    !e.ctrlKey &&
                    !e.shiftKey &&
                    e.button === 0
                  ) {
                    e.preventDefault();
                    navigate("/");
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
        <ShareModal
          open={showShareModal()}
          onOpenChange={setShowShareModal}
          event={eventSummary()!}
        />
        <CalendarModal
          open={showCalendarModal()}
          onOpenChange={setShowCalendarModal}
          event={eventSummary()!}
          detail={detail()}
        />
      </Show>
      <Show when={selectedEntityModel()}>
        <EntitySheet
          entity={selectedEntityModel()!.entity}
          isVenue={selectedEntityModel()!.isVenue}
          isEditing={editSession.isEditing()}
          onClose={() => setSelectedEntity(null)}
          onEntityPatch={stageEntityPatch}
          onEntityRefClick={handleEntityRefClick}
          onEntityRefKeyDown={handleEntityRefKeyDown}
          relatedEvents={
            selectedEntityModel()!.isVenue
              ? similarEvents().filter(
                  (e) =>
                    e.venue_name?.toLowerCase() ===
                    selectedEntityModel()!.entity.name.toLowerCase(),
                )
              : similarEvents()
          }
          eventEmbedUrls={entityEmbedMap().get(
            selectedEntityModel()!.entity.entity_id,
          )}
          embedRemoved={removedEntityEmbeds().has(
            String(selectedEntityModel()!.entity.entity_id),
          )}
          onEmbedRemoved={() => {
            const id = String(selectedEntityModel()!.entity.entity_id);
            setRemovedEntityEmbeds((prev) => {
              const next = new Set(prev);
              next.add(id);
              return next;
            });
            editSession.markDirty();
          }}
          oembedAvatarUrl={oembedAvatars().get(
            selectedEntityModel()!.entity.entity_id,
          )}
        />
      </Show>
      <Show when={creatingEntity()}>
        <EntitySheet
          entity={{
            entity_id: "new",
            name: "",
            entity_type: "Artist",
            confidence: null,
            is_musical: true,
            description: null,
            event_role: null,
            social_media: null,
            google_places: null,
            spotify: null,
            soundcloud: null,
            google_kg: null,
            enriched_at: null,
          }}
          isEditing={true}
          isCreating={true}
          onClose={() => setCreatingEntity(false)}
          onCreate={async (name, entityType, opts) => {
            const token = getAccessToken();
            const pid = detail()?.poster.poster_id;
            if (!token || !pid) return;
            try {
              await addEntity(
                pid,
                {
                  name,
                  entity_type: entityType,
                  description: opts?.description,
                },
                token,
              );
              setCreatingEntity(false);
              editSession.markDirty();
              await refetchDetail();
            } catch (err) {
              setCreatingEntity(false);
              showError(
                err instanceof Error ? err.message : "Failed to add entity",
              );
            }
          }}
        />
      </Show>
      <Show when={detail()}>
        <MediaEditModal
          open={showMediaEditModal()}
          onOpenChange={setShowMediaEditModal}
          posterId={detail()!.poster.poster_id}
          media={mediaForModal()}
          onMediaDirty={() => editSession.markDirty()}
          registerCommit={(commit) => storeSignalValue(setMediaCommit, commit)}
          onStagePreview={setStagedMedia}
          onClearPreview={() => {
            setStagedMedia(null);
            setMediaCommit(null);
          }}
        />
      </Show>

      <ConfirmDialog
        open={!!confirmRemoveEntity()}
        onOpenChange={(open) => {
          if (!open) setConfirmRemoveEntity(null);
        }}
        title="Remove entity"
        description={`Remove "${confirmRemoveEntity()?.name ?? ""}" from this event?`}
        confirmText="Remove"
        variant="danger"
        onConfirm={() => {
          const entity = confirmRemoveEntity();
          const token = getAccessToken();
          const pid = detail()?.poster.poster_id;
          if (!entity || !token || !pid) return;
          void (async () => {
            try {
              await removeEntity(pid, entity.entity_id, token);
              setConfirmRemoveEntity(null);
              editSession.markDirty();
              await refetchDetail();
            } catch (err) {
              showError(
                err instanceof Error ? err.message : "Failed to remove entity",
              );
            }
          })();
        }}
      />

      <Footer />

      <Show when={lightboxSrc()}>
        {(src) => (
          <div
            class={`image-lightbox${lightboxClosing() ? " image-lightbox--closing" : ""}`}
            onClick={closeLightbox}
          >
            <img
              src={src()}
              alt={title()}
              class={`image-lightbox-img${lightboxClosing() ? " image-lightbox-img--closing" : ""}`}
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
    <div class="flex flex-col gap-4" style="animation: fade-in 0.3s ease">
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
