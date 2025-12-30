import { Show, For, createResource, onMount, onCleanup, createMemo, createSignal, createEffect } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import { fetchEventDetail, checkCanEdit } from '@/lib/api';
import { formatCompactDate, formatTime2Digit } from '@/utils/date';
import { getDisplayLocation, getEventType, createEventSlug, stripTitleFromMarkdown } from '@/utils/event';
import { useAuth, getAccessToken } from '@/stores/auth';
import PulseScriptRenderer from './PulseScriptRenderer';
import PulseEditor from './PulseEditor';
import { DateBadge, Button, Spinner } from '@/components/ui';

interface EventExpansionProps {
  event: EventSummary;
  onClose: () => void;
  detail?: EventDetail | null;
}

function EventExpansion(props: EventExpansionProps) {
  const { isAuthenticated } = useAuth();
  const [showEditor, setShowEditor] = createSignal(false);
  const [canEdit, setCanEdit] = createSignal(false);

  const [eventDetail] = createResource(
    () => (props.detail ? null : props.event.poster_id),
    async (posterId) => (posterId ? fetchEventDetail(posterId) : null)
  );
  const resolvedDetail = createMemo(() => props.detail ?? eventDetail());
  const detailLoading = createMemo(() => !props.detail && eventDetail.loading);

  createEffect(() => {
    if (isAuthenticated() && props.event.poster_id) {
      const token = getAccessToken();
      if (token) {
        checkCanEdit(props.event.poster_id, token)
          .then(result => setCanEdit(result.can_edit))
          .catch(() => setCanEdit(false));
      }
    } else {
      setCanEdit(false);
    }
  });

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      props.onClose();
    }
  };

  onMount(() => {
    document.addEventListener('keydown', handleKeyDown);
    document.body.classList.add('modal-open');
  });

  onCleanup(() => {
    document.removeEventListener('keydown', handleKeyDown);
    document.body.classList.remove('modal-open');
  });

  const handleShare = (): void => {
    const slug = createEventSlug(props.event);
    const url = `${window.location.origin}/#${slug}`;

    if (navigator.share) {
      navigator.share({
        title: props.event.title,
        url: url,
      });
    } else {
      navigator.clipboard.writeText(url);
    }
  };

  const handleBackdropClick = (e: MouseEvent) => {
    if ((e.target as HTMLElement).classList.contains('modal-backdrop')) {
      props.onClose();
    }
  };

  const displayLocation = createMemo(() => getDisplayLocation(props.event));
  const resolvedTitle = createMemo(() => resolvedDetail()?.event.title ?? props.event.title);
  const resolvedPosterUrl = createMemo(() => resolvedDetail()?.poster_url ?? props.event.poster_url);
  const resolvedEventDatetime = createMemo(
    () => resolvedDetail()?.event.event_datetime ?? props.event.event_datetime
  );
  const resolvedEventDatetimes = createMemo(
    () => resolvedDetail()?.event.event_datetimes ?? props.event.event_datetimes
  );

  const genreTags = createMemo(() => {
    const detail = resolvedDetail();
    if (!detail) return [];

    const tags: string[] = [];
    if (detail.event.genres) tags.push(...detail.event.genres);
    if (detail.vision_context?.genres) tags.push(...detail.vision_context.genres);
    if (detail.vision_context?.genre_hints) tags.push(...detail.vision_context.genre_hints);

    return [...new Set(tags)].slice(0, 6);
  });

  const moodTags = createMemo(() => {
    const detail = resolvedDetail();
    if (!detail) return [];

    const tags: string[] = [];
    if (detail.event.moods) tags.push(...detail.event.moods);
    if (detail.vision_context?.moods) tags.push(...detail.vision_context.moods);
    if (detail.vision_context?.atmosphere_tags) tags.push(...detail.vision_context.atmosphere_tags);

    return [...new Set(tags)].slice(0, 5);
  });

  const eventType = createMemo(() => {
    const detail = resolvedDetail();
    return detail?.vision_context?.event_type ??
           detail?.event.overall_theme ??
           getEventType(props.event);
  });

  return (
    <div
      class="modal-backdrop"
      onClick={handleBackdropClick}
    >
      <div class="relative w-full max-w-6xl max-h-[90vh] m-4 bg-bg-primary border border-border overflow-hidden shadow-[0_25px_100px_rgba(0,0,0,0.8)]">
        <button
          type="button"
          class="absolute top-4 right-4 z-(--z-dropdown) size-10 flex items-center justify-center bg-bg-tertiary border border-border text-fg-tertiary text-lg font-mono cursor-pointer transition-transform duration-200 hover:rotate-90 hover:bg-accent-red hover:border-accent-red hover:text-white"
          onClick={props.onClose}
          aria-label="Close"
        >
          ✕
        </button>

        <div class="expansion-grid">
          <div class="relative overflow-hidden bg-bg-secondary">
            <div class="relative w-full h-full">
              <img
                src={resolvedPosterUrl()}
                alt={resolvedTitle()}
                class="w-full h-full object-cover"
              />

              <DateBadge
                datetime={resolvedEventDatetime()}
                datetimes={resolvedEventDatetimes()}
              />

              <Show when={displayLocation()}>
                <div class="absolute bottom-4 left-4 z-[2] px-4 py-2 font-mono text-sm font-bold uppercase tracking-wide bg-accent-cyan text-bg-primary shadow-brutal-sm">
                  <span>{displayLocation()}</span>
                </div>
              </Show>
            </div>
          </div>

          <div class="flex flex-col p-8 overflow-y-auto max-h-[90vh]">
            <Show
              when={!detailLoading() && resolvedDetail()}
              fallback={
                <div class="flex flex-col items-center justify-center py-20 gap-4">
                  <Spinner size="md" />
                  <div class="font-mono text-sm text-fg-tertiary tracking-widest">LOADING...</div>
                </div>
              }
            >
              <h1 class="font-mono text-2xl font-bold leading-tight mb-4 text-accent-yellow tracking-wide">{resolvedTitle().toUpperCase()}</h1>

              <div class="flex items-center gap-3 mb-4">
                <Button variant="ghost" size="sm" onClick={handleShare} class="bg-bg-tertiary">
                  <span>📤</span>
                  <span>SHARE</span>
                </Button>

                <Show when={canEdit()}>
                  <Button variant="warning" size="sm" onClick={() => setShowEditor(true)}>
                    <span>✏️</span>
                    <span>EDIT</span>
                  </Button>
                </Show>

                <Show when={eventType()}>
                  <span class="inline-flex items-center px-2 py-1 border border-accent-cyan text-accent-cyan font-mono text-[10px] font-semibold uppercase tracking-wide">{eventType()!.toUpperCase()}</span>
                </Show>
              </div>

              <Show when={genreTags().length > 0}>
                <div class="flex flex-wrap gap-1.5 mb-2">
                  <For each={genreTags()}>
                    {(tag) => (
                      <span class="inline-flex items-center px-2 py-0.5 bg-bg-tertiary border border-accent-cyan text-accent-cyan font-mono text-[10px] font-semibold uppercase tracking-wide">{tag.toUpperCase()}</span>
                    )}
                  </For>
                </div>
              </Show>

              <Show when={moodTags().length > 0}>
                <div class="flex flex-wrap gap-1.5 mb-2">
                  <For each={moodTags()}>
                    {(tag) => (
                      <span class="inline-flex items-center px-2 py-0.5 bg-bg-tertiary border border-accent-purple text-accent-purple font-mono text-[10px] font-semibold uppercase tracking-wide">{tag.toUpperCase()}</span>
                    )}
                  </For>
                </div>
              </Show>

              <div class="w-full my-4 bg-border h-0.5" />

              <div class="flex-1">
                <Show
                  when={resolvedDetail()?.poster?.compiled_pulse_script}
                  fallback={<FallbackEventContent event={resolvedDetail()!} />}
                >
                  <PulseScriptRenderer
                    markdown={stripTitleFromMarkdown(resolvedDetail()!.poster!.compiled_pulse_script!)}
                  />
                </Show>
              </div>
            </Show>
          </div>
        </div>
      </div>

      <Show when={showEditor() && resolvedDetail()?.poster?.compiled_pulse_script}>
        <PulseEditor
          posterId={props.event.poster_id}
          initialContent={resolvedDetail()!.poster!.compiled_pulse_script!}
          onClose={() => setShowEditor(false)}
        />
      </Show>
    </div>
  );
}

function FallbackEventContent(props: { event: any }) {
  const event = () => props.event.event;
  const venue = () => props.event.venue;
  const performers = () => props.event.performers || [];

  return (
    <div class="flex flex-col gap-6">
      <Show when={event().description}>
        <p class="text-fg-secondary leading-relaxed">{event().description}</p>
      </Show>

      <div class="flex flex-col gap-2">
        <span class="font-mono text-xs font-bold text-fg-tertiary uppercase tracking-widest mb-2">[ EVENT INFO ]</span>

        <Show when={event().event_datetime}>
          <div class="grid-info-row py-2 border-b border-border">
            <span class="font-mono text-xs font-bold text-accent-green uppercase tracking-wide">DATE</span>
            <span class="text-fg-primary text-sm">{formatCompactDate(event().event_datetime)}</span>
          </div>
          <div class="grid-info-row py-2 border-b border-border">
            <span class="font-mono text-xs font-bold text-accent-green uppercase tracking-wide">TIME</span>
            <span class="text-fg-primary text-sm">{formatTime2Digit(event().event_datetime)}</span>
          </div>
        </Show>

        <Show when={event().pricing}>
          <div class="grid-info-row py-2 border-b border-border">
            <span class="font-mono text-xs font-bold text-accent-green uppercase tracking-wide">PRICE</span>
            <span class="text-fg-primary text-sm">{event().pricing}</span>
          </div>
        </Show>

        <Show when={event().ticketing_url}>
          <div class="grid-info-row py-2">
            <span class="font-mono text-xs font-bold text-accent-green uppercase tracking-wide">TICKETS</span>
            <span class="text-fg-primary text-sm">
              <a href={event().ticketing_url} target="_blank" rel="noopener noreferrer" class="text-accent-cyan no-underline hover:text-accent-green hover:underline transition-colors">
                Get Tickets →
              </a>
            </span>
          </div>
        </Show>
      </div>

      <Show when={venue()}>
        <div class="flex flex-col gap-2">
          <span class="font-mono text-xs font-bold text-fg-tertiary uppercase tracking-widest mb-2">[ VENUE ]</span>
          <div class="font-mono text-base font-bold text-accent-green uppercase tracking-wide">🏛 {venue().name.toUpperCase()}</div>
          <Show when={venue().google_places?.address}>
            <div class="flex flex-col gap-1">
              <a
                href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(venue().google_places.address)}`}
                target="_blank"
                rel="noopener noreferrer"
                class="inline-block px-3 py-1.5 border-2 border-accent-cyan text-accent-cyan font-mono text-sm font-medium bg-bg-primary shadow-brutal-sm transition-all duration-200 cursor-pointer hover:bg-accent-cyan-15 hover:translate-x-px hover:translate-y-px"
              >
                {venue().google_places.address}
              </a>
            </div>
          </Show>
        </div>
      </Show>

      <Show when={performers().length > 0}>
        <div class="flex flex-col gap-2">
          <span class="font-mono text-xs font-bold text-fg-tertiary uppercase tracking-widest mb-2">[ ARTISTS ]</span>
          <div class="flex flex-col gap-3">
            <For each={performers().slice(0, 5)}>
              {(artist: any) => (
                <div class="p-4 bg-bg-tertiary border border-border">
                  <span class="font-mono text-sm font-bold text-fg-primary uppercase">◆ {artist.name.toUpperCase()}</span>
                  <Show when={artist.description}>
                    <p class="text-fg-secondary text-sm mt-2">{artist.description}</p>
                  </Show>
                </div>
              )}
            </For>
          </div>
        </div>
      </Show>
    </div>
  );
}

export default EventExpansion;
