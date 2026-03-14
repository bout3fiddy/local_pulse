import { Show, For, createMemo, createResource, createSignal } from 'solid-js';
import { useParams, useNavigate } from '@solidjs/router';
import type { EventDetail, EventSummary, Entity } from '@/types/event';
import { fetchEventDetailBySlug, fetchEvents } from '@/lib/api/events';
import { getAccessToken } from '@/stores/auth';
import { useAuth } from '@/stores/auth';
import { createEventSummaryFromDetail, createEventPath, formatEventType } from '@/utils/event';
import { Header, Footer } from '@/components/layout';
import DateBadge from '@/components/ui/DateBadge';
import PosterMediaGallery from '@/components/PosterMediaGallery';
import ShareModal from '@/components/ShareModal';
import PulseEditor from '@/components/PulseEditor';
import { Button, Spinner } from '@/components/ui';
import { checkCanEdit } from '@/lib/api';

// ---- Date formatting ----

function formatFullDate(datetime: string | null): string | null {
  if (!datetime) return null;
  const d = new Date(datetime);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString('en-US', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

function formatTimeRange(datetime: string | null): string | null {
  if (!datetime) return null;
  const d = new Date(datetime);
  if (Number.isNaN(d.getTime())) return null;
  if (d.getHours() === 0 && d.getMinutes() === 0) return null;
  return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false });
}

function formatShortDate(datetime: string | null): string | null {
  if (!datetime) return null;
  const d = new Date(datetime);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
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
  return gp.city ?? gp.address ?? null;
}

function getEntityTypeLabel(entity: Entity): string {
  if (entity.entity_type === 'venue') return 'Venue';
  if (entity.entity_type === 'artist') return 'Artist';
  return entity.event_role ?? entity.entity_type;
}

function getEntitySubtitle(entity: Entity, isVenue: boolean): string | null {
  if (isVenue) return getEntityLocation(entity);
  return entity.description ?? entity.event_role ?? null;
}

function getEntitySocialLinks(entity: Entity): Array<{ type: string; url: string }> {
  const links: Array<{ type: string; url: string }> = [];
  const sm = entity.social_media;
  if (sm?.instagram) links.push({ type: 'instagram', url: sm.instagram });
  if (sm?.website) links.push({ type: 'website', url: sm.website });
  if (!links.some((l) => l.type === 'website') && entity.google_places?.website) {
    links.push({ type: 'website', url: entity.google_places.website });
  }
  if (entity.google_places?.google_maps_uri) {
    links.push({ type: 'maps', url: entity.google_places.google_maps_uri });
  }
  if (entity.spotify?.url) links.push({ type: 'spotify', url: entity.spotify.url });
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

// ---- About text: extract from description + pulse script ----

/** Strip markdown inline syntax from text (links, bold, italic, entity refs). */
function stripMarkdownInline(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')  // [text](url) → text
    .replace(/\*\*([^*]+)\*\*/g, '$1')          // **bold** → bold
    .replace(/\*([^*]+)\*/g, '$1')               // *italic* → italic
    .replace(/`([^`]+)`/g, '$1');                 // `code` → code
}

function extractAboutText(detail: EventDetail): string[] {
  // Primary source: event description
  if (detail.event.description) return [stripMarkdownInline(detail.event.description)];

  // Fallback: pull plain-text paragraphs from pulse script body
  const script = detail.poster.compiled_pulse_script;
  if (!script) return [];

  const paragraphs: string[] = [];
  for (const line of script.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    if (trimmed.startsWith('#')) continue;
    if (trimmed.startsWith('-') && trimmed.includes('**')) continue;
    if (trimmed.startsWith('!')) continue;
    if (trimmed.startsWith('## Entity:')) break;
    if (/^\*\*[^*]+:\*\*/.test(trimmed)) continue;
    if (trimmed.length > 30) paragraphs.push(stripMarkdownInline(trimmed));
  }
  return paragraphs.slice(0, 3);
}

// ---- SVG icons ----

function LocationIcon() {
  return (
    <svg class="event-page-venue-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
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

// ---- Entity Row ----

/** Deterministic color from entity name for avatar background. */
function entityAvatarColor(name: string): string {
  const colors = ['#2D5A3D', '#4A3B6B', '#6B3A3A', '#3A5A6B', '#5A4A2D', '#3D5A4A', '#5A3A5A'];
  const hash = name.split('').reduce((acc, c) => ((acc << 5) - acc + c.charCodeAt(0)) | 0, 0);
  return colors[Math.abs(hash) % colors.length];
}

function EntityRow(props: { entity: Entity; isVenue?: boolean }) {
  const avatarUrl = () => getEntityAvatarUrl(props.entity);
  const subtitle = () => getEntitySubtitle(props.entity, !!props.isVenue);
  const typeLabel = () => getEntityTypeLabel(props.entity);
  const links = () => getEntitySocialLinks(props.entity);
  const isRound = () => !props.isVenue;

  return (
    <div class="event-page-entity-row">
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
            <a class="event-page-entity-action" href={link.url} target="_blank" rel="noopener noreferrer" title={link.type} onClick={(e) => e.stopPropagation()}>
              <Show when={link.type === 'instagram'} fallback={<ExternalLinkIcon />}>
                <InstagramIcon />
              </Show>
            </a>
          )}
        </For>
      </div>
      <div class="event-page-entity-chevron"><ChevronRightIcon /></div>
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
    <a class="event-page-similar-row" href={eventPath()}>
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
    </a>
  );
}

// ---- Main EventPage ----

function EventPage() {
  const params = useParams<{ eventSlug: string; citySlug?: string }>();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const [showShareModal, setShowShareModal] = createSignal(false);
  const [showEditor, setShowEditor] = createSignal(false);

  const [detail, { refetch: refetchDetail }] = createResource(
    () => ({ slug: params.eventSlug, citySlug: params.citySlug ?? null, token: getAccessToken() || undefined }),
    async (input) => {
      if (!input.slug) return null;
      try {
        return await fetchEventDetailBySlug(input.slug, { citySlug: input.citySlug, token: input.token });
      } catch { return null; }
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
  const venueMapsUrl = createMemo(() => detail()?.venue?.google_places?.google_maps_uri ?? null);
  const ticketingUrl = createMemo(() => detail()?.poster?.ticketing_url ?? null);
  const tags = createMemo(() => detail() ? collectEventTags(detail()!) : []);
  const venueName = createMemo(() => detail()?.venue?.name ?? eventSummary()?.venue_name ?? null);
  const venueCity = createMemo(() => {
    const d = detail();
    if (d?.venue?.google_places?.city) return d.venue.google_places.city;
    const s = eventSummary();
    if (s?.venue_city) return s.venue_city;
    // Fallback: extract city from location string (last comma-separated part)
    const loc = d?.event.location ?? s?.location;
    if (loc) {
      const parts = loc.split(',');
      return parts.length > 1 ? parts[parts.length - 1].trim() : parts[0].trim();
    }
    return null;
  });
  const fullDate = createMemo(() => formatFullDate(datetime()));
  const timeRange = createMemo(() => formatTimeRange(datetime()));
  const aboutParagraphs = createMemo(() => detail() ? extractAboutText(detail()!) : []);
  const venue = createMemo(() => detail()?.venue ?? null);
  const performers = createMemo(() => detail()?.performers ?? []);
  const hasEntities = createMemo(() => !!venue() || performers().length > 0);

  // Similar events: same city, exclude self
  const [similarEvents] = createResource(
    () => {
      const s = eventSummary();
      if (!s) return null;
      const city = venueCity();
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
    if (window.history.length > 1) navigate(-1);
    else navigate('/');
  };

  return (
    <div class="event-page">
      <Header backLabel="Back to events" onBack={handleBack} />

      {/* Hero */}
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
                  <DateBadge datetime={datetime()} datetimes={datetimes()} showTba={true} />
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
                  <LocationIcon />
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
                <p class="event-page-description">{aboutParagraphs()[0]}</p>
              </Show>

              {/* Actions */}
              <div class="event-page-actions">
                <Show when={ticketingUrl()}>
                  <a class="event-page-btn-primary" href={ticketingUrl()!} target="_blank" rel="noopener noreferrer">Get Tickets</a>
                </Show>
                <button type="button" class="event-page-btn-secondary">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M20.84 4.61a5.5 5.5 0 00-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 00-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 000-7.78z" /></svg>
                  <span>Like</span>
                </button>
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

      {/* Content (main + sidebar) */}
      <Show when={detail()}>
        <div class="event-page-bound event-page-content-inner">
          <div class="event-page-main">
            {/* About */}
            <Show when={aboutParagraphs().length > 0}>
              <div class="event-page-section">
                <span class="event-page-section-label">About this event</span>
                <div class="event-page-section-body">
                  <For each={aboutParagraphs()}>
                    {(p) => <p>{p}</p>}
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
                  <Show when={venue()}><EntityRow entity={venue()!} isVenue={true} /></Show>
                  <For each={performers()}>{(p) => <EntityRow entity={p} />}</For>
                </div>
              </div>
            </Show>
          </div>

          {/* Sidebar */}
          <div class="event-page-sidebar">
            <Show when={similarEvents().length > 0}>
              <span class="event-page-section-label">Similar Events</span>
              <For each={similarEvents()}>{(ev) => <SimilarEventRow event={ev} />}</For>
              <a class="event-page-explore-link" href="/" onClick={(e) => { e.preventDefault(); navigate('/'); }}>
                Explore similar <ChevronRightIcon />
              </a>
            </Show>
          </div>
        </div>
      </Show>

      {/* Loading / not found */}
      <Show when={!detail() && !detail.loading}>
        <div class="flex flex-col items-center justify-center py-20 gap-6">
          <div class="font-mono text-sm text-fg-tertiary tracking-widest uppercase">Event not found</div>
          <Button variant="action" size="sm" onClick={handleBack}>Back to events</Button>
        </div>
      </Show>

      {/* Modals */}
      <Show when={eventSummary()}>
        <ShareModal open={showShareModal()} onOpenChange={setShowShareModal} event={eventSummary()!} />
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
