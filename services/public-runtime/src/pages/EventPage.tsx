import { Show, For, createMemo, createResource, createSignal } from 'solid-js';
import { useParams, useNavigate, A } from '@solidjs/router';
import type { EventDetail, EventSummary, Entity } from '@/types/event';
import { fetchEventDetailBySlug, fetchEvents } from '@/lib/api/events';
import { getAccessToken } from '@/stores/auth';
import { useAuth } from '@/stores/auth';
import { createEventSummaryFromDetail, createEventPath, formatEventType } from '@/utils/event';
import {
  formatFullDate as formatFullDateUtil,
  formatShortDate as formatShortDateUtil,
  formatTime2Digit,
} from '@/utils/date';
import { Header, Footer } from '@/components/layout';
import DateBadge from '@/components/ui/DateBadge';
import PosterMediaGallery from '@/components/PosterMediaGallery';
import ShareModal from '@/components/ShareModal';
import CalendarModal from '@/components/CalendarModal';
import LikeButton from '@/components/LikeButton';
import PulseEditor from '@/components/PulseEditor';
import { Spinner } from '@/components/ui';
import { checkCanEdit } from '@/lib/api';

// ---- Date formatting (thin wrappers around utils/date) ----

function formatFullDate(datetime: string | null): string | null {
  if (!datetime) return null;
  try { return formatFullDateUtil(datetime); }
  catch { return null; }
}

function formatTimeRange(datetime: string | null): string | null {
  if (!datetime) return null;
  const d = new Date(datetime);
  if (Number.isNaN(d.getTime())) return null;
  if (d.getHours() === 0 && d.getMinutes() === 0) return null;
  return formatTime2Digit(datetime);
}

function formatShortDate(datetime: string | null): string | null {
  if (!datetime) return null;
  const result = formatShortDateUtil(datetime);
  return result || null;
}

// ---- Entity helpers ----

function getEntityInitials(name: string): string {
  return name.split(/\s+/).filter(Boolean).map((w) => w[0]).join('').toUpperCase().slice(0, 2);
}

function getEntityAvatarUrl(entity: Entity): string | null {
  return entity.spotify?.images?.[0]?.url ?? entity.soundcloud?.avatar_url ?? null;
}

function getEntityLocation(entity: Entity): string | null {
  const gp = entity.google_places;
  if (!gp) return null;
  if (gp.city && gp.country) return `${gp.city}, ${gp.country}`;
  if (gp.city) return gp.city;
  return gp.address ?? null;
}

/** Build a Google Maps search URL from venue name + city. */
function buildGoogleMapsSearchUrl(venueName: string, city?: string | null): string {
  const q = city ? `${venueName}, ${city}` : venueName;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

function getEntityTypeLabel(entity: Entity): string {
  if (entity.entity_type === 'venue') return 'Venue';
  if (entity.entity_type === 'artist' || entity.entity_type === 'musical_performer') return 'Artist';
  if (entity.event_role) {
    // Humanize: "musical_performer" → "Performer"
    return entity.event_role.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
  }
  return entity.entity_type.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
}

/** Check if a description is just raw social media handles/metadata, not real content. */
function isRawSocialMetadata(desc: string): boolean {
  // If it starts with social platform handles or contains "managed by", it's metadata
  if (/^(instagram:|spotify:|soundcloud:|twitter:|facebook:|managed by)/i.test(desc.trim())) return true;
  // If most of the text is @handles and platform names
  const handleCount = (desc.match(/@\w+/g) || []).length;
  if (handleCount >= 2 && desc.length < 200) return true;
  return false;
}

function getEntitySubtitle(entity: Entity, isVenue: boolean): string | null {
  if (isVenue) return getEntityLocation(entity);
  // Filter out raw social metadata from description
  if (entity.description && !isRawSocialMetadata(entity.description)) {
    return entity.description;
  }
  if (entity.event_role) {
    return entity.event_role.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
  }
  return null;
}

const DANGEROUS_SCHEMES = ['javascript:', 'data:', 'vbscript:'];

function safeUrl(url: string): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  const lower = trimmed.toLowerCase().replace(/\s/g, '');
  if (DANGEROUS_SCHEMES.some((s) => lower.startsWith(s))) return null;
  return trimmed;
}

function getEntitySocialLinks(entity: Entity): Array<{ type: string; url: string }> {
  const links: Array<{ type: string; url: string }> = [];
  const push = (type: string, raw: string | undefined | null) => {
    if (!raw) return;
    const url = safeUrl(raw);
    if (url) links.push({ type, url });
  };
  const sm = entity.social_media;
  push('instagram', sm?.instagram);
  push('spotify', entity.spotify?.url);
  push('soundcloud', entity.soundcloud?.url);
  push('youtube', sm?.youtube);
  push('bandcamp', sm?.bandcamp);
  push('facebook', sm?.facebook);
  push('website', sm?.website);
  if (!links.some((l) => l.type === 'website')) push('website', entity.google_places?.website);
  // Maps link: simple Google Maps search with venue name + city
  if (entity.google_places) {
    const gp = entity.google_places;
    const mapsUrl = buildGoogleMapsSearchUrl(gp.name ?? entity.name, gp.city);
    links.push({ type: 'maps', url: mapsUrl });
  }
  return links;
}

// ---- Tags from EventDetail ----

function collectEventTags(detail: EventDetail): string[] {
  const tags: string[] = [];
  const t = detail.event.overall_theme ?? detail.poster.overall_theme;
  if (t) tags.push(t);
  detail.event.genres?.forEach((g) => { if (!tags.includes(g)) tags.push(g); });
  detail.poster.atmosphere_tags?.slice(0, 4 - tags.length).forEach((a) => {
    if (!tags.includes(a)) tags.push(a);
  });
  return tags.slice(0, 4);
}

// ---- Entity description extraction from pulse script ----

/**
 * Extract description paragraphs for a named entity from the compiled pulse script.
 * Looks for `## Entity: {name}` sections and returns the prose paragraphs within.
 */
function extractEntityDescriptionFromScript(script: string | null | undefined, entityName: string): string | null {
  if (!script) return null;

  // Find the "## Entity: {name}" section (case-insensitive match on entity name)
  const escapedName = entityName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const sectionRe = new RegExp(`^##\\s+Entity:\\s*${escapedName}\\s*$`, 'im');
  const match = sectionRe.exec(script);
  if (!match) return null;

  // Extract content between this heading and the next ## heading (or end of script)
  const startIdx = match.index + match[0].length;
  const nextSection = script.slice(startIdx).search(/^##\s+/m);
  const sectionContent = nextSection > 0
    ? script.slice(startIdx, startIdx + nextSection)
    : script.slice(startIdx);

  // Collect prose paragraphs — skip metadata lines, links, and short lines
  const paragraphs: string[] = [];
  for (const line of sectionContent.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    if (trimmed.startsWith('#')) continue;
    if (trimmed.startsWith('-') && trimmed.includes('**')) continue;  // metadata bullets
    if (/^\*\*[^*]+:\*\*/.test(trimmed)) continue;                   // key-value pairs
    if (/^\[.*\]\(.*\)$/.test(trimmed)) continue;                    // standalone links
    if (/^https?:\/\/\S+$/.test(trimmed)) continue;                 // bare URLs
    if (trimmed.length < 20) continue;
    paragraphs.push(stripMarkdownInline(trimmed));
  }

  return paragraphs.length > 0 ? paragraphs.join('\n\n') : null;
}

// ---- About text: extract from pulse script header (before first ##) ----

const SPOTIFY_URL_RE = /https?:\/\/(?:open\.)?spotify\.com\/(?:embed\/)?(?:artist|track|album|playlist)\/[a-zA-Z0-9]+/;
const SOUNDCLOUD_URL_RE = /https?:\/\/(?:www\.)?soundcloud\.com\/[^\s]+/;

/** Strip markdown inline syntax from text (links, bold, italic, entity refs). */
function stripMarkdownInline(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')  // [text](url) → text
    .replace(/\*\*([^*]+)\*\*/g, '$1')          // **bold** → bold
    .replace(/\*([^*]+)\*/g, '$1')               // *italic* → italic
    .replace(/`([^`]+)`/g, '$1');                 // `code` → code
}

/**
 * Extract plain-text paragraphs from the pulse script header (before first ## section).
 * Returns all paragraphs — caller picks paragraph[0] for hero, paragraph[1+] for about.
 */
function extractAboutParagraphs(detail: EventDetail): string[] {
  // Primary: event.description (single paragraph)
  if (detail.event.description) return [stripMarkdownInline(detail.event.description)];

  const script = detail.poster.compiled_pulse_script;
  if (!script) return [];

  // Only look at the header (before first ## section heading)
  const sectionIdx = script.search(/^##\s+/m);
  const header = sectionIdx > 0 ? script.slice(0, sectionIdx) : script;

  const paragraphs: string[] = [];
  for (const line of header.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    if (trimmed.startsWith('#')) continue;                     // title
    if (trimmed.startsWith('-') && trimmed.includes('**')) continue; // metadata
    if (/^\*\*[^*]+:\*\*/.test(trimmed)) continue;            // key-value
    if (trimmed.startsWith('!') || trimmed.startsWith('[')) continue; // images/links
    if (/^https?:\/\/\S+$/.test(trimmed)) continue;           // bare URLs
    if (trimmed.length > 25) paragraphs.push(trimmed);
  }
  return paragraphs;
}

/**
 * Extract Spotify/SoundCloud embed URLs from anywhere in the pulse script.
 * These get rendered as embeds in the about section.
 */
function extractEmbedUrls(detail: EventDetail): string[] {
  const script = detail.poster.compiled_pulse_script;
  if (!script) return [];
  const urls: string[] = [];
  for (const line of script.split('\n')) {
    const spotifyMatch = SPOTIFY_URL_RE.exec(line);
    if (spotifyMatch) urls.push(spotifyMatch[0]);
    const scMatch = SOUNDCLOUD_URL_RE.exec(line);
    if (scMatch) urls.push(scMatch[0]);
  }
  return urls;
}

// ---- Lightweight inline markdown renderer ----

const TAG_COLORS = ['#3A5A6B', '#B2491F', '#B2491F', '#2D5A3D', '#8A6E2F', '#4A6B5A'];

function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/**
 * Render inline markdown:
 * - [Name](@artist|@venue) → clickable entity reference link
 * - **bold** → colored tag pill
 * - *italic* → colored emphasis text
 * Returns sanitized HTML string.
 */
function renderInlineMarkdown(text: string): string {
  let tagIdx = 0;
  let emIdx = 0;
  // First extract entity refs before escaping (they contain special chars)
  // Replace [Name](@type) with placeholders, escape, then restore
  const entityRefs: string[] = [];
  let processed = text.replace(/\[([^\]]+)\]\(@(\w+)\)/g, (_, name, type) => {
    const idx = entityRefs.length;
    entityRefs.push(
      `<a class="event-page-entity-ref" data-entity-name="${escapeHtml(name)}" data-entity-type="${escapeHtml(type)}">${escapeHtml(name)}</a>`
    );
    return `\x00EREF${idx}\x00`;
  });

  let html = escapeHtml(processed);

  // Restore entity refs
  html = html.replace(/\x00EREF(\d+)\x00/g, (_, idx) => entityRefs[Number(idx)]);

  // **bold** → colored tag
  html = html.replace(/\*\*([^*]+)\*\*/g, (_, content) => {
    const color = TAG_COLORS[tagIdx % TAG_COLORS.length];
    tagIdx++;
    return `<span class="event-page-inline-tag" style="color:${color}">${content}</span>`;
  });
  // *italic* → colored emphasis (not real italic)
  html = html.replace(/\*([^*]+)\*/g, (_, content) => {
    const color = TAG_COLORS[emIdx % TAG_COLORS.length];
    emIdx++;
    return `<span class="event-page-inline-em" style="color:${color}">${content}</span>`;
  });
  return html;
}

/** Build Spotify embed URL from an open.spotify.com URL. */
function buildSpotifyEmbedUrl(url: string): string | null {
  const match = url.match(/spotify\.com\/(?:embed\/)?(artist|track|album|playlist)\/([a-zA-Z0-9]+)/);
  if (!match) return null;
  return `https://open.spotify.com/embed/${match[1]}/${match[2]}?utm_source=generator&theme=0`;
}

/** Build SoundCloud embed URL. */
function buildSoundCloudEmbedUrl(url: string): string | null {
  // Already an embed URL
  const embedMatch = url.match(/w\.soundcloud\.com\/player\/\?url=([^&]+)/);
  if (embedMatch) return url;
  // Regular soundcloud URL
  const scMatch = url.match(/soundcloud\.com\/([a-zA-Z0-9_-]+(?:\/(?:sets\/)?[a-zA-Z0-9_-]+)?)/);
  if (!scMatch) return null;
  return `https://w.soundcloud.com/player/?url=${encodeURIComponent(`https://soundcloud.com/${scMatch[1]}`)}&color=%23704214&auto_play=false&hide_related=true&show_comments=false&show_user=true&show_reposts=false&show_teaser=false`;
}

/** Lightweight embed iframe for Spotify/SoundCloud URLs. */
function EmbedIframe(props: { url: string }) {
  const embedSrc = () => {
    if (SPOTIFY_URL_RE.test(props.url)) return buildSpotifyEmbedUrl(props.url);
    if (SOUNDCLOUD_URL_RE.test(props.url)) return buildSoundCloudEmbedUrl(props.url);
    return null;
  };
  const isSpotify = () => SPOTIFY_URL_RE.test(props.url);

  return (
    <Show when={embedSrc()}>
      <div class="event-page-embed">
        <iframe
          src={embedSrc()!}
          width="100%"
          height={isSpotify() ? '352' : '166'}
          allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
          loading="lazy"
          style="border-radius: 12px; border: 0;"
        />
      </div>
    </Show>
  );
}

// ---- SVG icons ----

function LocationIcon(props: { class?: string }) {
  return (
    <svg class={props.class} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z" />
      <circle cx="12" cy="10" r="3" />
    </svg>
  );
}

function ShareIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="18" cy="5" r="3" /><circle cx="6" cy="12" r="3" /><circle cx="18" cy="19" r="3" />
      <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" /><line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
    </svg>
  );
}

function ChevronRightIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <polyline points="9 18 15 12 9 6" />
    </svg>
  );
}

function ExternalLinkIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M18 13v6a2 2 0 01-2 2H5a2 2 0 01-2-2V8a2 2 0 012-2h6" />
      <polyline points="15 3 21 3 21 9" /><line x1="10" y1="14" x2="21" y2="3" />
    </svg>
  );
}

function InstagramIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <rect x="2" y="2" width="20" height="20" rx="5" ry="5" />
      <path d="M16 11.37A4 4 0 1112.63 8 4 4 0 0116 11.37z" />
      <line x1="17.5" y1="6.5" x2="17.51" y2="6.5" />
    </svg>
  );
}

function SpotifyIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="12" cy="12" r="10" />
      <path d="M8 15c2.5-1 5.5-1 8 .5" />
      <path d="M7 12.5c3-1.5 7-1.5 10 .5" />
      <path d="M6 10c3.5-1.5 8.5-1.5 12 .5" />
    </svg>
  );
}

function SoundCloudIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M3 18v-4m3 4v-6m3 6v-8m3 8V8a4 4 0 014-4c1.5 0 2.8.8 3.5 2H20a2 2 0 010 4h-5v8" />
    </svg>
  );
}

function YouTubeIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M22.54 6.42a2.78 2.78 0 00-1.94-2C18.88 4 12 4 12 4s-6.88 0-8.6.46a2.78 2.78 0 00-1.94 2A29 29 0 001 11.75a29 29 0 00.46 5.33A2.78 2.78 0 003.4 19.1c1.72.46 8.6.46 8.6.46s6.88 0 8.6-.46a2.78 2.78 0 001.94-2 29 29 0 00.46-5.25 29 29 0 00-.46-5.43z" />
      <polygon points="9.75 15.02 15.5 11.75 9.75 8.48 9.75 15.02" />
    </svg>
  );
}

function FacebookIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M18 2h-3a5 5 0 00-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 011-1h3z" />
    </svg>
  );
}


function GlobeIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="12" cy="12" r="10" /><line x1="2" y1="12" x2="22" y2="12" /><path d="M12 2a15.3 15.3 0 014 10 15.3 15.3 0 01-4 10 15.3 15.3 0 01-4-10 15.3 15.3 0 014-10z" />
    </svg>
  );
}

function entityLinkIcon(type: string) {
  switch (type) {
    case 'instagram': return <InstagramIcon />;
    case 'spotify': return <SpotifyIcon />;
    case 'soundcloud': return <SoundCloudIcon />;
    case 'youtube': return <YouTubeIcon />;
    case 'facebook': return <FacebookIcon />;
    case 'maps': return <LocationIcon />;
    case 'bandcamp': return <ExternalLinkIcon />;
    case 'website': default: return <GlobeIcon />;
  }
}

function entityLinkLabel(type: string): string {
  switch (type) {
    case 'instagram': return 'Instagram';
    case 'spotify': return 'Spotify';
    case 'soundcloud': return 'SoundCloud';
    case 'youtube': return 'YouTube';
    case 'facebook': return 'Facebook';
    case 'bandcamp': return 'Bandcamp';
    case 'maps': return 'Directions';
    case 'website': default: return 'Website';
  }
}

// ---- Entity Row ----

/** Deterministic color from entity name for avatar background. */
function entityAvatarColor(name: string): string {
  const colors = ['#2D5A3D', '#4A3B6B', '#6B3A3A', '#3A5A6B', '#5A4A2D', '#3D5A4A', '#5A3A5A'];
  const hash = name.split('').reduce((acc, c) => ((acc << 5) - acc + c.charCodeAt(0)) | 0, 0);
  return colors[Math.abs(hash) % colors.length];
}

function EntityRow(props: { entity: Entity; isVenue?: boolean; onClick?: () => void }) {
  const avatarUrl = () => getEntityAvatarUrl(props.entity);
  const subtitle = () => getEntitySubtitle(props.entity, !!props.isVenue);
  const typeLabel = () => getEntityTypeLabel(props.entity);
  const links = () => getEntitySocialLinks(props.entity);
  const isRound = () => !props.isVenue;

  return (
    <div class="event-page-entity-row" onClick={() => props.onClick?.()}>
      <div
        class="event-page-entity-avatar"
        classList={{ 'event-page-entity-avatar--round': isRound() }}
        style={!avatarUrl() && !props.isVenue ? { background: entityAvatarColor(props.entity.name) } : undefined}
      >
        <Show when={avatarUrl()} fallback={getEntityInitials(props.entity.name)}>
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
            <a class="event-page-entity-action" href={link.url} target="_blank" rel="noopener noreferrer" title={entityLinkLabel(link.type)} onClick={(e) => e.stopPropagation()}>
              {entityLinkIcon(link.type)}
            </a>
          )}
        </For>
      </div>
      <div class="event-page-entity-chevron"><ChevronRightIcon /></div>
    </div>
  );
}

// ---- Entity Sheet (expanded entity detail) ----

function EntitySheet(props: {
  entity: Entity;
  isVenue?: boolean;
  onClose: () => void;
  relatedEvents?: EventSummary[];
  pulseScript?: string | null;
}) {
  const avatarUrl = () => getEntityAvatarUrl(props.entity);
  const location = () => getEntityLocation(props.entity);
  const typeLabel = () => getEntityTypeLabel(props.entity);
  const links = () => getEntitySocialLinks(props.entity);
  const description = () => {
    // Primary: rich description from pulse script entity section
    const scriptDesc = extractEntityDescriptionFromScript(props.pulseScript, props.entity.name);
    if (scriptDesc) return scriptDesc;
    // Fallback: entity.description from DB (if not raw social metadata)
    const d = props.entity.description;
    if (d && !isRawSocialMetadata(d)) return d;
    // Fallback: SoundCloud description
    const scDesc = props.entity.soundcloud?.description;
    if (scDesc && typeof scDesc === 'string' && scDesc.length > 10 && !isRawSocialMetadata(scDesc)) return scDesc;
    // Fallback: Spotify genres as a short bio line
    const genres = props.entity.spotify?.genres;
    if (genres && genres.length > 0) return genres.slice(0, 3).join(', ');
    return null;
  };
  const upcomingLabel = () => `Upcoming at ${props.entity.name}`;

  /** Build a Spotify embed URL from the entity's Spotify artist ID. */
  const spotifyEmbedUrl = () => {
    const sid = props.entity.spotify?.spotify_id;
    if (!sid) return null;
    return `https://open.spotify.com/embed/artist/${sid}?utm_source=generator&theme=0`;
  };

  /** Build a SoundCloud embed URL from the entity's SoundCloud data. */
  const soundcloudEmbedUrl = () => {
    const sc = props.entity.soundcloud;
    if (!sc?.url) return null;
    return `https://w.soundcloud.com/player/?url=${encodeURIComponent(sc.url)}&color=%23704214&auto_play=false&hide_related=true&show_comments=false&show_user=true&show_reposts=false&show_teaser=false`;
  };

  const handleOverlayClick = (e: MouseEvent) => {
    if (e.target === e.currentTarget) props.onClose();
  };

  return (
    <div class="entity-sheet-overlay" onClick={handleOverlayClick}>
      <div class="entity-sheet">
        {/* Header */}
        <div class="entity-sheet-header">
          <span class="entity-sheet-type">{typeLabel()}</span>
          <button type="button" class="entity-sheet-close" onClick={props.onClose} aria-label="Close">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {/* Info */}
        <div class="entity-sheet-info">
          <h2 class="entity-sheet-name">{props.entity.name}</h2>
          <Show when={location()}>
            <div class="entity-sheet-location">
              <LocationIcon />
              <span>{location()}</span>
            </div>
          </Show>
          <Show when={description()}>
            <div class="entity-sheet-description">
              <For each={description()!.split('\n\n')}>
                {(para) => <p>{para}</p>}
              </For>
            </div>
          </Show>
        </div>

        {/* Social action buttons */}
        <Show when={links().length > 0}>
          <div class="entity-sheet-actions">
            <For each={links()}>
              {(link) => (
                <a class="entity-sheet-action-btn" href={link.url} target="_blank" rel="noopener noreferrer">
                  {entityLinkIcon(link.type)}
                  <span>{entityLinkLabel(link.type)}</span>
                </a>
              )}
            </For>
          </div>
        </Show>

        {/* Spotify / SoundCloud embed */}
        <Show when={spotifyEmbedUrl()}>
          <div class="entity-sheet-embed">
            <iframe
              src={spotifyEmbedUrl()!}
              width="100%"
              height="152"
              allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
              loading="lazy"
              style="border-radius: 12px; border: 0;"
            />
          </div>
        </Show>
        <Show when={!spotifyEmbedUrl() && soundcloudEmbedUrl()}>
          <div class="entity-sheet-embed">
            <iframe
              width="100%"
              height="166"
              scrolling="no"
              allow="autoplay"
              src={soundcloudEmbedUrl()!}
              loading="lazy"
              style="border-radius: 12px; border: 0;"
            />
          </div>
        </Show>

        {/* Upcoming events at this venue */}
        <Show when={props.isVenue && props.relatedEvents && props.relatedEvents.length > 0}>
          <div class="entity-sheet-upcoming">
            <span class="entity-sheet-upcoming-label">{upcomingLabel()}</span>
            <For each={props.relatedEvents}>
              {(ev) => (
                <A class="entity-sheet-event-row" href={createEventPath(ev)}>
                  <div class="entity-sheet-date-badge">
                    <DateBadge datetime={ev.event_datetime} datetimes={ev.event_datetimes} />
                  </div>
                  <div class="entity-sheet-event-info">
                    <span class="entity-sheet-event-title">{ev.title}</span>
                    <Show when={ev.event_type}>
                      <span class="entity-sheet-event-type">{ev.event_type}</span>
                    </Show>
                  </div>
                  <div class="entity-sheet-event-chevron"><ChevronRightIcon /></div>
                </A>
              )}
            </For>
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
    return parts.join(' · ');
  };
  const tagLine = () => {
    const tags: string[] = [];
    if (props.event.event_type) tags.push(formatEventType(props.event.event_type) ?? props.event.event_type);
    props.event.atmosphere_tags?.slice(0, 2).forEach((t) => {
      if (!tags.some((x) => x.toLowerCase() === t.toLowerCase())) tags.push(t);
    });
    return tags.slice(0, 2).join(' · ');
  };

  return (
    <A class="event-page-similar-row" href={eventPath()}>
      <div class="event-page-similar-thumb">
        <Show when={props.event.poster_url}>
          <img src={props.event.poster_url} alt={props.event.title} loading="lazy" />
        </Show>
      </div>
      <div class="event-page-similar-info">
        <span class="event-page-similar-title">{props.event.title}</span>
        <Show when={venueMeta()}><span class="event-page-similar-meta">{venueMeta()}</span></Show>
        <Show when={tagLine()}><span class="event-page-similar-tags">{tagLine()}</span></Show>
      </div>
    </A>
  );
}

// ---- Main EventPage ----

function EventPage() {
  const params = useParams<{ eventSlug: string; citySlug?: string }>();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const [showShareModal, setShowShareModal] = createSignal(false);
  const [showCalendarModal, setShowCalendarModal] = createSignal(false);
  const [showEditor, setShowEditor] = createSignal(false);
  const [selectedEntity, setSelectedEntity] = createSignal<{ entity: Entity; isVenue: boolean } | null>(null);
  const [fetchError, setFetchError] = createSignal<string | null>(null);

  const [detail, { refetch: refetchDetail }] = createResource(
    () => ({ slug: params.eventSlug, citySlug: params.citySlug ?? null, token: getAccessToken() || undefined }),
    async (input) => {
      if (!input.slug) return null;
      setFetchError(null);
      try {
        return await fetchEventDetailBySlug(input.slug, { citySlug: input.citySlug, token: input.token });
      } catch (err) {
        setFetchError(err instanceof Error ? err.message : 'Failed to load event');
        return null;
      }
    }
  );

  const eventSummary = createMemo<EventSummary | null>(() => {
    const d = detail();
    return d ? createEventSummaryFromDetail(d) : null;
  });

  const [canEdit] = createResource(
    () => {
      const d = detail();
      if (!d || !isAuthenticated()) return null;
      const token = getAccessToken();
      return token ? { posterId: d.poster.poster_id, token } : null;
    },
    async (input) => {
      if (!input) return false;
      try { return (await checkCanEdit(input.posterId, input.token)).can_edit; }
      catch { return false; }
    },
    { initialValue: false }
  );

  // Resolved fields from structured EventDetail — no PulseScript
  const title = createMemo(() => detail()?.event.title ?? '');
  const posterUrl = createMemo(() => detail()?.poster_url ?? '');
  const posterMedia = createMemo(() => detail()?.poster_media ?? []);
  const datetime = createMemo(() => detail()?.event.event_datetime ?? null);
  const datetimes = createMemo(() => detail()?.event.event_datetimes ?? null);
  const venueMapsUrl = createMemo(() => {
    const name = detail()?.venue?.name ?? eventSummary()?.venue_name;
    if (!name) return null;
    const city = detail()?.venue?.google_places?.city ?? venueCity();
    return buildGoogleMapsSearchUrl(name, city);
  });
  const ticketingUrl = createMemo(() => safeUrl(detail()?.poster?.ticketing_url ?? ''));
  const tags = createMemo(() => detail() ? collectEventTags(detail()!) : []);
  const venueName = createMemo(() => detail()?.venue?.name ?? eventSummary()?.venue_name ?? null);
  const venueCity = createMemo(() => {
    const d = detail();
    if (d?.venue?.google_places?.city) return d.venue.google_places.city;
    const s = eventSummary();
    if (s?.venue_city) return s.venue_city;
    // Use city slug from URL (clean, no postal codes) — convert hyphens to spaces and title-case
    if (params.citySlug) {
      return params.citySlug
        .split('-')
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' ');
    }
    return null;
  });
  const fullDate = createMemo(() => formatFullDate(datetime()));
  const timeRange = createMemo(() => formatTimeRange(datetime()));
  const aboutParagraphs = createMemo(() => detail() ? extractAboutParagraphs(detail()!) : []);
  const embedUrls = createMemo(() => detail() ? extractEmbedUrls(detail()!) : []);
  const aboutExtraParagraphs = createMemo(() => aboutParagraphs().slice(1));
  const venue = createMemo(() => detail()?.venue ?? null);
  const performers = createMemo(() => detail()?.performers ?? []);
  const hasEntities = createMemo(() => !!venue() || performers().length > 0);

  // Similar events: same city, exclude self.
  // Use citySlug from URL as primary source since venue.google_places.city is often null.
  const similarCity = createMemo(() => {
    if (params.citySlug) return params.citySlug;
    return venueCity();
  });

  const [similarEvents] = createResource(
    () => {
      const s = eventSummary();
      if (!s) return null;
      const city = similarCity();
      return city ? { city, excludeId: s.poster_id } : null;
    },
    async (input) => {
      if (!input) return [];
      try {
        const r = await fetchEvents({ city: input.city, limit: 8 });
        return r.events.filter((e) => e.poster_id !== input.excludeId).slice(0, 4);
      } catch { return []; }
    },
    { initialValue: [] }
  );

  const handleBack = () => {
    navigate('/');
  };

  /** Delegated click handler for [Name](@artist) entity reference links in prose. */
  const handleEntityRefClick = (e: MouseEvent) => {
    const target = (e.target as HTMLElement).closest<HTMLElement>('.event-page-entity-ref');
    if (!target) return;
    e.preventDefault();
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

  return (
    <div class="event-page">
      <Header backLabel="Back to events" onBack={handleBack} />

      {/* Hero — only render when loading or data exists */}
      <Show when={detail() || detail.loading}>
      <div class="event-page-hero">
        <div class="event-page-bound event-page-hero-inner">
          <div class="event-page-poster">
            <Show when={detail()} fallback={
              <div class="flex items-center justify-center w-full h-full"><Spinner size="md" /></div>
            }>
              <PosterMediaGallery
                media={posterMedia()}
                fallbackUrl={posterUrl()}
                title={title()}
                showNavigation={true}
                surface="detail"
                eagerFirstMedia={true}
              />
            </Show>
          </div>

          <div class="event-page-info">
            <Show when={detail()} fallback={<InfoSkeleton />}>
              {/* Date */}
              <div class="event-page-datetime-group">
                <div class="event-page-date-badge">
                  <DateBadge datetime={datetime()} datetimes={datetimes()} showTba={true} onClick={() => setShowCalendarModal(true)} />
                </div>
                <div class="event-page-datetime-text">
                  <Show when={fullDate()}><span class="event-page-datetime-primary">{fullDate()}</span></Show>
                  <Show when={timeRange()}><span class="event-page-datetime-secondary">{timeRange()}</span></Show>
                </div>
              </div>

              <h1 class="event-page-title">{title()}</h1>

              {/* Venue */}
              <Show when={venueName()}>
                <div class="event-page-venue-row">
                  <LocationIcon class="event-page-venue-icon" />
                  <Show when={venueMapsUrl()} fallback={
                    <><span class="event-page-venue-name">{venueName()}</span>
                    <Show when={venueCity()}><span class="event-page-venue-city">· {venueCity()}</span></Show></>
                  }>
                    <a href={venueMapsUrl()!} target="_blank" rel="noopener noreferrer">
                      <span class="event-page-venue-name">{venueName()}</span>
                    </a>
                    <Show when={venueCity()}><span class="event-page-venue-city">· {venueCity()}</span></Show>
                  </Show>
                </div>
              </Show>

              {/* Tags */}
              <Show when={tags().length > 0}>
                <div class="event-page-tags">
                  <For each={tags()}>{(tag) => <span class="event-page-tag">{tag}</span>}</For>
                </div>
              </Show>

              {/* Description (desktop only per Paper design) */}
              <Show when={aboutParagraphs().length > 0}>
                <p class="event-page-description" innerHTML={renderInlineMarkdown(aboutParagraphs()[0])} onClick={handleEntityRefClick} />
              </Show>

              {/* Actions */}
              <div class="event-page-actions">
                <Show when={ticketingUrl()}>
                  <a class="event-page-btn-primary" href={ticketingUrl()!} target="_blank" rel="noopener noreferrer">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M16.5 6v.75m0 3v.75m0 3v.75m0 3V18m-9-5.25h5.25M7.5 15h3M3.375 5.25c-.621 0-1.125.504-1.125 1.125v3.026a2.999 2.999 0 010 5.198v3.026c0 .621.504 1.125 1.125 1.125h17.25c.621 0 1.125-.504 1.125-1.125v-3.026a2.999 2.999 0 010-5.198V6.375c0-.621-.504-1.125-1.125-1.125H3.375z" />
                    </svg>
                    Score Tickets
                  </a>
                </Show>
                <Show when={detail()}>
                  <LikeButton posterId={detail()!.poster.poster_id} class="event-page-btn-secondary" />
                </Show>
                <button type="button" class="event-page-btn-secondary" onClick={() => setShowShareModal(true)}>
                  <ShareIcon /><span>Share</span>
                </button>
                <Show when={canEdit()}>
                  <button type="button" class="event-page-btn-secondary" onClick={() => setShowEditor(true)}>
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                      <path d="m16.862 4.487 1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z" />
                      <path d="M19.5 7.125 16.862 4.487" />
                    </svg>
                    <span>Edit</span>
                  </button>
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
            <Show when={aboutExtraParagraphs().length > 0 || embedUrls().length > 0}>
              <div class="event-page-section">
                <span class="event-page-section-label">About this event</span>
                <div class="event-page-section-body event-page-about-prose" onClick={handleEntityRefClick}>
                  <For each={aboutExtraParagraphs()}>
                    {(para) => <p innerHTML={renderInlineMarkdown(para)} />}
                  </For>
                  <For each={embedUrls()}>
                    {(url) => <EmbedIframe url={url} />}
                  </For>
                </div>
              </div>
            </Show>

            {/* Program */}
            <Show when={performers().length > 0}>
              <div class="event-page-section">
                <span class="event-page-section-label">Program</span>
                <div class="event-page-section-body">
                  <p>
                    Featuring {performers().map((p) => p.name).join(', ')}
                    {venueName() ? ` at ${venueName()}.` : '.'}
                  </p>
                </div>
              </div>
            </Show>

            {/* People & Places */}
            <Show when={hasEntities()}>
              <div class="event-page-section">
                <span class="event-page-section-label">People & Places</span>
                <div class="event-page-entities">
                  <Show when={venue()}><EntityRow entity={venue()!} isVenue={true} onClick={() => setSelectedEntity({ entity: venue()!, isVenue: true })} /></Show>
                  <For each={performers()}>{(p) => <EntityRow entity={p} onClick={() => setSelectedEntity({ entity: p, isVenue: false })} />}</For>
                </div>
              </div>
            </Show>
          </div>

          {/* Sidebar */}
          <div class="event-page-sidebar">
            <Show when={similarEvents().length > 0}>
              <span class="event-page-section-label">Similar Events</span>
              <For each={similarEvents()}>{(ev) => <SimilarEventRow event={ev} />}</For>
              <a class="event-page-explore-link" href="/" onClick={(e) => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) { e.preventDefault(); navigate('/'); } }}>
                Explore similar <ChevronRightIcon />
              </a>
            </Show>
          </div>
        </div>
      </Show>

      {/* Error or not found — clean centered state */}
      <Show when={!detail() && !detail.loading}>
        <div class="flex flex-col items-center justify-center flex-1 py-24 gap-5" style="min-height: 50vh">
          <Show when={fetchError()} fallback={
            <span class="font-mono text-xs tracking-widest uppercase" style="color: #B8ADA3; letter-spacing: 0.12em">Event not found</span>
          }>
            <span class="font-mono text-xs tracking-widest uppercase" style="color: #B8ADA3; letter-spacing: 0.12em">Something went wrong</span>
            <button type="button" class="event-page-btn-secondary" onClick={() => void refetchDetail()}>Retry</button>
          </Show>
          <button type="button" class="event-page-back-btn" onClick={handleBack}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6" /></svg>
            Back to events
          </button>
        </div>
      </Show>

      {/* Modals */}
      <Show when={eventSummary()}>
        <ShareModal open={showShareModal()} onOpenChange={setShowShareModal} event={eventSummary()!} />
        <CalendarModal open={showCalendarModal()} onOpenChange={setShowCalendarModal} event={eventSummary()!} detail={detail()} />
      </Show>
      <Show when={showEditor() && detail()}>
        <PulseEditor
          posterId={detail()!.poster.poster_id}
          initialContent={detail()!.poster.compiled_pulse_script ?? ''}
          onClose={() => setShowEditor(false)}
          onSaveSuccess={() => { void refetchDetail(); }}
          isPublished={eventSummary()?.published !== false}
        />
      </Show>
      <Show when={selectedEntity()}>
        <EntitySheet
          entity={selectedEntity()!.entity}
          isVenue={selectedEntity()!.isVenue}
          onClose={() => setSelectedEntity(null)}
          relatedEvents={similarEvents()}
          pulseScript={detail()?.poster.compiled_pulse_script}
        />
      </Show>

      <Footer />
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
