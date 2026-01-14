import { Show, For, createResource, createMemo, createSignal, createEffect } from 'solid-js';
import type { Accessor } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import { checkCanEdit } from '@/lib/api';
import { fetchEventDetail } from '@/lib/api/events';
import { getDisplayLocation } from '@/utils/event';
import { getInitials } from '@/utils/text';
import { useAuth, getAccessToken } from '@/stores/auth';
import PulseScriptRenderer from './PulseScriptRenderer';
import PosterMediaGallery from './PosterMediaGallery';
import PulseEditor from './PulseEditor';
import ShareModal from './ShareModal';
import { DateBadge, Button, Spinner, ModalShell } from '@/components/ui';
import {
  fetchEventDetailCached,
  getCachedEventDetail,
  setCachedEventDetail,
} from '@/lib/cache/eventDetails';
import LikeButton from '@/components/LikeButton';
import { submitEventViewTelemetry } from '@/lib/telemetry';

interface EventExpansionProps {
  event: EventSummary;
  onClose: () => void;
  detail?: EventDetail | null;
  onPublishSuccess?: (posterId: string) => void;
}

const BACKDROP_GUARD_MS = 250;

function useEventDetailState(
  event: Accessor<EventSummary>,
  initialDetail?: Accessor<EventDetail | null | undefined>
) {
  const [detailError, setDetailError] = createSignal<Error | null>(null);
  const [overrideDetail, setOverrideDetail] = createSignal<EventDetail | null>(null);

  const detailFetchKey = createMemo(() => {
    if (initialDetail?.()) return null;
    const currentEvent = event();
    if (currentEvent.published === false) {
      const token = getAccessToken();
      if (!token) return null;
      return { id: currentEvent.poster_id, token };
    }
    return { id: currentEvent.poster_id, token: undefined as string | undefined };
  });

  const [eventDetail, { refetch: refetchEventDetail }] = createResource(
    () => detailFetchKey(),
    async (input) => {
      if (!input) return null;
      const token = input.token;
      try {
        const detail = await fetchEventDetailCached(input.id, token);
        setDetailError(null);
        return detail;
      } catch (err) {
        setDetailError(err instanceof Error ? err : new Error('Failed to load event'));
        return null;
      }
    },
    {
      initialValue: null,
    }
  );

  const resolvedDetail = createMemo(() => {
    const currentEvent = event();
    const token = currentEvent.published === false ? getAccessToken() || undefined : undefined;
    const cached = getCachedEventDetail(currentEvent.poster_id, token);
    return overrideDetail() ?? initialDetail?.() ?? cached ?? eventDetail();
  });

  const detailLoading = createMemo(() => !initialDetail?.() && eventDetail.loading);

  const refreshDetail = async (content: string) => {
    const current = resolvedDetail();
    const currentEvent = event();
    const token = currentEvent.published === false ? getAccessToken() || undefined : undefined;
    if (current?.poster) {
      const optimistic: EventDetail = {
        ...current,
        poster: {
          ...current.poster,
          compiled_pulse_script: content,
        },
      };
      setCachedEventDetail(currentEvent.poster_id, optimistic, token);
      setOverrideDetail(optimistic);
    }

    try {
      const latest = await fetchEventDetail(currentEvent.poster_id, token);
      if (latest) {
        setCachedEventDetail(currentEvent.poster_id, latest, token);
        setOverrideDetail(latest);
      }
    } catch {
      // Best-effort refresh; keep optimistic detail if fetch fails.
    }
  };

  const retryDetail = () => {
    setOverrideDetail(null);
    setDetailError(null);
    void refetchEventDetail();
  };

  return {
    detailError,
    detailLoading,
    resolvedDetail,
    refreshDetail,
    retryDetail,
  };
}

function useEventEditPermission(event: Accessor<EventSummary>, isAuthenticated: Accessor<boolean>) {
  const permissionKey = createMemo(() => {
    const posterId = event().poster_id;
    if (!isAuthenticated() || !posterId) return null;
    const token = getAccessToken();
    if (!token) return null;
    return { posterId, token };
  });

  const [permission] = createResource(
    () => permissionKey(),
    async (input) => {
      if (!input) return false;
      try {
        const result = await checkCanEdit(input.posterId, input.token);
        return result.can_edit;
      } catch {
        return false;
      }
    },
    { initialValue: false }
  );

  return createMemo(() => permission() ?? false);
}

function useEventExpansionUi(event: Accessor<EventSummary>, canEdit: Accessor<boolean>) {
  const [showEditor, setShowEditor] = createSignal(false);
  const [autoOpenEditor, setAutoOpenEditor] = createSignal(false);
  const [showShareModal, setShowShareModal] = createSignal(false);
  const isDraft = createMemo(() => event().published === false);

  createEffect(() => {
    event().poster_id;
    const shouldAutoOpen = isDraft();
    setShowEditor(false);
    setAutoOpenEditor(shouldAutoOpen);
  });

  createEffect(() => {
    if (!autoOpenEditor() || !isDraft() || !canEdit()) {
      return;
    }
    setShowEditor(true);
    setAutoOpenEditor(false);
  });

  const handleShare = (): void => {
    setShowShareModal(true);
  };

  return {
    showEditor,
    setShowEditor,
    showShareModal,
    setShowShareModal,
    handleShare,
  };
}

function useEventExpansionTelemetry(event: Accessor<EventSummary>) {
  createEffect(() => {
    const posterId = event().poster_id;
    if (!posterId) return;
    void submitEventViewTelemetry(posterId);
  });
}

function useBackdropClose(onClose: () => void) {
  const openedAt = Date.now();

  const handleBackdropClick = () => {
    if (Date.now() - openedAt < BACKDROP_GUARD_MS) {
      return;
    }
    onClose();
  };

  return { handleBackdropClick };
}

function EventExpansion(props: EventExpansionProps) {
  const { isAuthenticated } = useAuth();
  const eventAccessor = () => props.event;
  const detailAccessor = () => props.detail;
  const canEdit = useEventEditPermission(eventAccessor, isAuthenticated);
  useEventExpansionTelemetry(eventAccessor);

  const { detailError, detailLoading, resolvedDetail, refreshDetail, retryDetail } =
    useEventDetailState(eventAccessor, detailAccessor);

  const { showEditor, setShowEditor, showShareModal, setShowShareModal, handleShare } =
    useEventExpansionUi(eventAccessor, canEdit);
  const { handleBackdropClick } = useBackdropClose(props.onClose);

  const displayLocation = createMemo(() => getDisplayLocation(props.event));
  const resolvedTitle = createMemo(() => resolvedDetail()?.event.title ?? props.event.title);
  const resolvedPosterUrl = createMemo(
    () => resolvedDetail()?.poster_url ?? props.event.poster_url
  );
  const resolvedPosterMedia = createMemo(
    () => resolvedDetail()?.poster_media ?? props.event.poster_media ?? []
  );
  const resolvedEventDatetime = createMemo(
    () => resolvedDetail()?.event.event_datetime ?? props.event.event_datetime
  );
  const resolvedEventDatetimes = createMemo(
    () => resolvedDetail()?.event.event_datetimes ?? props.event.event_datetimes
  );
  const resolvedVenueMapsUrl = createMemo(
    () => resolvedDetail()?.venue?.google_places?.google_maps_uri ?? props.event.venue_maps_url
  );
  const resolvedVenueOverride = createMemo(() => {
    const venue = resolvedDetail()?.venue;
    if (!venue?.google_places) return undefined;
    return {
      name: venue.name ?? undefined,
      googlePlaces: venue.google_places,
    };
  });
  const resolvedPulseScript = createMemo(() => resolvedDetail()?.poster?.compiled_pulse_script);

  type CuratorEntry = NonNullable<EventDetail['poster']['curators']>[number];
  type ArtistCreditEntry = NonNullable<EventDetail['poster']['artist_credits']>[number];

  const resolvedCurators = createMemo(() => {
    const curators = resolvedDetail()?.poster?.curators ?? [];
    return curators.filter(
      (curator) => curator && (curator.curator_id || curator.display_name || curator.avatar_url)
    );
  });

  const resolvedArtistCredits = createMemo(() => {
    const credits = resolvedDetail()?.poster?.artist_credits ?? [];
    return credits.filter((credit) => credit && credit.name);
  });

  const groupedArtistCredits = createMemo(() => {
    const groups = new Map<string, ArtistCreditEntry[]>();
    resolvedArtistCredits().forEach((credit) => {
      const role = credit.role?.trim() || 'Artwork';
      if (!groups.has(role)) {
        groups.set(role, []);
      }
      groups.get(role)?.push(credit);
    });
    return Array.from(groups.entries()).map(([role, credits]) => ({ role, credits }));
  });

  const getCuratorName = (curator: CuratorEntry): string => {
    return curator.display_name?.trim() || 'Curator';
  };

  const getCuratorInitials = (curator: CuratorEntry): string => getInitials(curator.display_name);

  const resolvedTicketingUrl = createMemo(() => resolvedDetail()?.poster?.ticketing_url);

  // Extract event type (e.g., "music", "comedy") from pulse script for poster badge
  const eventType = createMemo(() => {
    const script = resolvedPulseScript();
    if (!script) return null;
    const match = script.match(/\*\*Type:\*\*\s*([^\n]+)/i);
    return match ? match[1].trim() : null;
  });

  return (
    <ModalShell
      open={true}
      onOpenChange={(open) => {
        if (!open) props.onClose();
      }}
      containerClass="modal-container modal-container--fullscreen"
      contentClass="modal-content modal-content--fullscreen expansion-shell"
      overlayProps={{ onClick: handleBackdropClick }}
    >
      <button
        type="button"
        class="close-btn absolute top-4 right-4 z-[5]"
        onClick={props.onClose}
        aria-label="Close"
      />
      <div class="expansion-grid">
        <div class="relative overflow-hidden bg-bg-secondary">
          <div class="relative w-full h-full">
            <PosterMediaGallery
              media={resolvedPosterMedia()}
              fallbackUrl={resolvedPosterUrl()}
              title={resolvedTitle()}
              viewTransitionName={`poster-${props.event.poster_id}`}
            />

            <DateBadge datetime={resolvedEventDatetime()} datetimes={resolvedEventDatetimes()} />

            <Show when={displayLocation()}>
              <div class="expansion-bottom-badge absolute bottom-4 left-4 z-[2] px-4 py-2 font-mono text-sm font-bold uppercase tracking-wide bg-accent-blue text-bg-primary rounded shadow-soft-sm">
                <span>{displayLocation()}</span>
              </div>
            </Show>

            <Show when={eventType()}>
              <div class="expansion-bottom-badge absolute bottom-4 right-4 z-[2] px-4 py-2 font-mono text-sm font-bold uppercase tracking-wide bg-accent-cyan text-bg-primary rounded shadow-soft-sm">
                <span>{eventType()}</span>
              </div>
            </Show>
          </div>
        </div>

        <div class="expansion-detail-pane">
          <Show
            when={!detailLoading() && resolvedDetail()}
            fallback={
              <Show
                when={detailError()}
                fallback={
                  <div class="flex flex-col items-center justify-center py-20 gap-4">
                    <Spinner size="md" />
                    <div class="font-mono text-sm text-fg-tertiary tracking-widest">LOADING...</div>
                  </div>
                }
              >
                <div class="flex flex-col items-center justify-center py-20 gap-6">
                  <div class="font-mono text-sm text-fg-tertiary tracking-widest uppercase">
                    Unable to load event details
                  </div>
                  <div class="flex items-center gap-3">
                    <Button variant="ghost" size="sm" onClick={props.onClose}>
                      Close
                    </Button>
                    <Button variant="action" size="sm" onClick={retryDetail}>
                      Retry
                    </Button>
                  </div>
                </div>
              </Show>
            }
          >
            <div class="flex items-center justify-between mb-4">
              <div class="flex items-center gap-2">
                <LikeButton posterId={props.event.poster_id} />

                <Button variant="ghost" size="sm" onClick={handleShare}>
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke-width={1.5}
                    stroke="currentColor"
                    class="size-5"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      d="M7.217 10.907a2.25 2.25 0 1 0 0 2.186m0-2.186c.18.324.283.696.283 1.093s-.103.77-.283 1.093m0-2.186 9.566-5.314m-9.566 7.5 9.566 5.314m0 0a2.25 2.25 0 1 0 3.935 2.186 2.25 2.25 0 0 0-3.935-2.186Zm0-12.814a2.25 2.25 0 1 0 3.933-2.185 2.25 2.25 0 0 0-3.933 2.185Z"
                    />
                  </svg>
                  <span>SHARE</span>
                </Button>

                <Show when={resolvedTicketingUrl()}>
                  <Button
                    as="a"
                    href={resolvedTicketingUrl()!}
                    target="_blank"
                    rel="noopener noreferrer"
                    variant="action"
                    size="sm"
                  >
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke-width={1.5}
                      stroke="currentColor"
                      class="size-5"
                    >
                      <path
                        stroke-linecap="round"
                        stroke-linejoin="round"
                        d="M16.5 6v.75m0 3v.75m0 3v.75m0 3V18m-9-5.25h5.25M7.5 15h3M3.375 5.25c-.621 0-1.125.504-1.125 1.125v3.026a2.999 2.999 0 0 1 0 5.198v3.026c0 .621.504 1.125 1.125 1.125h17.25c.621 0 1.125-.504 1.125-1.125v-3.026a2.999 2.999 0 0 1 0-5.198V6.375c0-.621-.504-1.125-1.125-1.125H3.375Z"
                      />
                    </svg>
                    <span>GET TICKETS</span>
                  </Button>
                </Show>

                <Show when={canEdit()}>
                  <Button variant="warning" size="sm" onClick={() => setShowEditor(true)}>
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke-width={1.5}
                      stroke="currentColor"
                      class="size-5"
                    >
                      <path
                        stroke-linecap="round"
                        stroke-linejoin="round"
                        d="m16.862 4.487 1.687-1.688a1.875 1.875 0 1 1 2.652 2.652L10.582 16.07a4.5 4.5 0 0 1-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 0 1 1.13-1.897l8.932-8.931Zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0 1 15.75 21H5.25A2.25 2.25 0 0 1 3 18.75V8.25A2.25 2.25 0 0 1 5.25 6H10"
                      />
                    </svg>
                    <span>EDIT</span>
                  </Button>
                </Show>
              </div>
            </div>

            <Show when={resolvedCurators().length || groupedArtistCredits().length}>
              <div class="event-credits-panel">
                <Show when={resolvedCurators().length}>
                  <div class="event-credit-row">
                    <span class="event-credit-label">Curated by</span>
                    <div class="curator-avatar-stack" role="list" aria-label="Curators">
                      <For each={resolvedCurators()}>
                        {(curator, index) => {
                          const avatar = (
                            <div
                              class="curator-avatar curator-avatar--sm"
                              style={{ '--stack-index': index() }}
                              role="listitem"
                              aria-label={getCuratorName(curator)}
                              title={getCuratorName(curator)}
                            >
                              <Show
                                when={curator.avatar_url}
                                fallback={
                                  <span class="curator-avatar-fallback">
                                    {getCuratorInitials(curator)}
                                  </span>
                                }
                              >
                                <img
                                  src={curator.avatar_url!}
                                  alt={getCuratorName(curator)}
                                  class="curator-avatar-image"
                                  loading="lazy"
                                />
                              </Show>
                            </div>
                          );

                          if (curator.curator_id) {
                            return (
                              <a
                                href={`/curators/${curator.curator_id}`}
                                class="curator-avatar-link"
                              >
                                {avatar}
                              </a>
                            );
                          }

                          return avatar;
                        }}
                      </For>
                    </div>
                    <div class="event-credit-names">
                      <For each={resolvedCurators()}>
                        {(curator, index) => (
                          <>
                            <Show when={index() > 0}>
                              <span class="event-credit-separator">/</span>
                            </Show>
                            <Show
                              when={curator.curator_id}
                              fallback={<span>{getCuratorName(curator)}</span>}
                            >
                              <a href={`/curators/${curator.curator_id}`} class="event-credit-link">
                                {getCuratorName(curator)}
                              </a>
                            </Show>
                          </>
                        )}
                      </For>
                    </div>
                  </div>
                </Show>
                <Show when={groupedArtistCredits().length}>
                  <div class="event-credit-row event-credit-row--stacked">
                    <span class="event-credit-label">Artwork</span>
                    <div class="event-credit-groups">
                      <For each={groupedArtistCredits()}>
                        {(group) => (
                          <div class="event-credit-group">
                            <span class="event-credit-role">{group.role}</span>
                            <span class="event-credit-names">
                              <For each={group.credits}>
                                {(credit, index) => (
                                  <>
                                    <Show when={index() > 0}>
                                      <span class="event-credit-separator">/</span>
                                    </Show>
                                    <Show when={credit.slug} fallback={<span>{credit.name}</span>}>
                                      <a href={`/artists/${credit.slug}`} class="event-credit-link">
                                        {credit.name}
                                      </a>
                                    </Show>
                                  </>
                                )}
                              </For>
                            </span>
                          </div>
                        )}
                      </For>
                    </div>
                  </div>
                </Show>
              </div>
            </Show>

            <div class="flex-1">
              <Show
                when={resolvedPulseScript()}
                fallback={
                  <div class="flex items-center justify-center py-12">
                    <span class="font-mono text-sm text-fg-tertiary tracking-widest uppercase">
                      Pulse script unavailable
                    </span>
                  </div>
                }
              >
                <PulseScriptRenderer
                  markdown={resolvedPulseScript()!}
                  venueMapsUrl={resolvedVenueMapsUrl() ?? undefined}
                  venueOverride={resolvedVenueOverride()}
                />
              </Show>
            </div>
          </Show>
        </div>
      </div>

      <Show when={showEditor()}>
        <PulseEditor
          posterId={props.event.poster_id}
          initialContent={resolvedPulseScript() ?? ''}
          onClose={() => setShowEditor(false)}
          onSaveSuccess={refreshDetail}
          onPublishSuccess={props.onPublishSuccess}
          isPublished={props.event.published !== false}
        />
      </Show>

      <ShareModal open={showShareModal()} onOpenChange={setShowShareModal} event={props.event} />
    </ModalShell>
  );
}

export default EventExpansion;
