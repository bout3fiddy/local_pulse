import { Show, createResource, createMemo, createSignal, createEffect, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import type { ExpansionAnchor } from '@/types/expansion';
import { checkCanEdit } from '@/lib/api';
import { fetchEventDetail } from '@/lib/api/events';
import { getDisplayLocation } from '@/utils/event';
import { useAuth, getAccessToken } from '@/stores/auth';
import PulseScriptRenderer from './PulseScriptRenderer';
import PulseEditor from './PulseEditor';
import ShareModal from './ShareModal';
import { Button, Spinner, ModalShell } from '@/components/ui';
import { splitPulseScriptAtFirstSection } from '@/lib/pulse-script/utils';
import { buildSpotifyEmbedUrl } from '@/lib/pulse-script/embeds';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';
import {
  DEFAULT_SPOTIFY_IFRAME_ALLOW,
  DEFAULT_SPOTIFY_IFRAME_TITLE,
  prewarmSpotifyEmbedIframe,
} from '@/lib/spotify/embedPrewarm';
import {
  fetchEventDetailCached,
  getCachedEventDetail,
  setCachedEventDetail,
  subscribeEventDetailInvalidation,
} from '@/lib/cache/eventDetails';
import LikeButton from '@/components/LikeButton';
import { submitEventDwellTelemetry, submitEventViewTelemetry } from '@/lib/telemetry';
import EventExpansionPosterPane from '@/components/EventExpansionPosterPane';
import { animate } from 'animejs';

interface EventExpansionProps {
  open?: boolean;
  event: EventSummary;
  onClose: () => void;
  detail?: EventDetail | null;
  onPublishSuccess?: (posterId: string) => void;
  anchor?: ExpansionAnchor | null;
  closing?: boolean;
  onClosed?: () => void;
}

const BACKDROP_GUARD_MS = 250;
const SPOTIFY_EMBED_URL_REGEX =
  /(?:https?:\/\/)?(?:open\.)?spotify\.com\/(?:embed\/)?(?:artist|track|album|playlist)\/[a-zA-Z0-9]+/i;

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

  const revalidateDetail = async (): Promise<void> => {
    const currentEvent = event();
    const token = currentEvent.published === false ? getAccessToken() || undefined : undefined;
    try {
      const latest = await fetchEventDetail(currentEvent.poster_id, token, { cache: 'no-store' });
      if (latest) {
        setCachedEventDetail(currentEvent.poster_id, latest, token);
        setOverrideDetail(latest);
      }
    } catch {
      // Best-effort revalidation; keep current detail if fetch fails.
    }
  };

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
      const latest = await fetchEventDetail(currentEvent.poster_id, token, {
        cache: 'no-store',
      });
      if (latest) {
        setCachedEventDetail(currentEvent.poster_id, latest, token);
        setOverrideDetail(latest);
      }
    } catch {
      // Best-effort refresh; keep optimistic detail if fetch fails.
    }
  };

  createEffect(() => {
    const posterId = event().poster_id;
    if (!posterId) return;
    const unsubscribe = subscribeEventDetailInvalidation((invalidatedPosterIds) => {
      if (invalidatedPosterIds.includes(posterId)) {
        void revalidateDetail();
      }
    });
    onCleanup(() => unsubscribe());
  });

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

function useEventExpansionTelemetry(event: Accessor<EventSummary>, open: Accessor<boolean>) {
  let currentPosterId: string | null = null;
  let openedAt = 0;

  const recordDwell = (posterId: string | null, startMs: number) => {
    if (!posterId || startMs <= 0) return;
    const dwellMs = Date.now() - startMs;
    if (dwellMs <= 0) return;
    void submitEventDwellTelemetry(posterId, dwellMs);
  };

  createEffect(() => {
    if (!open()) return;
    const posterId = event().poster_id;
    if (!posterId) return;
    if (currentPosterId && currentPosterId !== posterId) {
      recordDwell(currentPosterId, openedAt);
    }
    currentPosterId = posterId;
    openedAt = Date.now();
    void submitEventViewTelemetry(posterId);
  });

  createEffect(() => {
    if (open()) return;
    recordDwell(currentPosterId, openedAt);
    openedAt = 0;
  });

  onCleanup(() => {
    recordDwell(currentPosterId, openedAt);
  });
}

function useBackdropClose(open: Accessor<boolean>, onClose: () => void) {
  let openedAt = 0;

  createEffect(() => {
    if (open()) {
      openedAt = Date.now();
    }
  });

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
  if (!props.event) return null;
  const isOpen = () => props.open ?? true;
  const eventAccessor = () => props.event;
  const detailAccessor = () => props.detail;
  const canEdit = useEventEditPermission(eventAccessor, isAuthenticated);
  useEventExpansionTelemetry(eventAccessor, isOpen);

  let shellRef: HTMLDivElement | undefined;
  let detailPaneRef: HTMLDivElement | undefined;
  let closeBtnRef: HTMLButtonElement | undefined;

  let clipAnimation: ReturnType<typeof animate> | null = null;
  let uiAnimation: ReturnType<typeof animate> | null = null;
  let closeStarted = false;

  const resetOpenState = () => {
    closeStarted = false;
    clipAnimation?.cancel();
    uiAnimation?.cancel();
  };

  // User requested: make the expansion extremely fast (desktop web).
  const OPEN_CLIP_DURATION_MS = 120;
  const CLOSE_CLIP_DURATION_MS = 95;
  const SECONDARY_IN_DELAY_MS = 0;
  const SECONDARY_IN_DURATION_MS = 70;
  const SECONDARY_OUT_DURATION_MS = 55;
  const CLOSE_FADE_DURATION_MS = 80;

  const prefersReducedMotion = (): boolean => {
    if (typeof window === 'undefined') return true;
    if (typeof window.matchMedia !== 'function') return false;
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  };

  const clamp = (value: number, min: number, max: number) =>
    Math.min(max, Math.max(min, value));

  const computeClipVars = (rect: ExpansionAnchor['rect']) => {
    if (typeof window === 'undefined') {
      return { top: 0, right: 0, bottom: 0, left: 0 };
    }

    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const top = clamp(rect.top, 0, vh);
    const left = clamp(rect.left, 0, vw);
    const right = clamp(vw - (rect.left + rect.width), 0, vw);
    const bottom = clamp(vh - (rect.top + rect.height), 0, vh);

    return { top, right, bottom, left };
  };

  const applyClip = (
    vars: { top: number; right: number; bottom: number; left: number },
    radiusPx: number,
    borderAlpha: number
  ) => {
    if (!shellRef) return;
    shellRef.style.setProperty('--clip-top', `${vars.top}px`);
    shellRef.style.setProperty('--clip-right', `${vars.right}px`);
    shellRef.style.setProperty('--clip-bottom', `${vars.bottom}px`);
    shellRef.style.setProperty('--clip-left', `${vars.left}px`);
    shellRef.style.setProperty('--clip-radius', `${radiusPx}px`);
    shellRef.style.setProperty('--expansion-border-alpha', `${borderAlpha}`);
  };

  const setSecondaryUi = (visible: boolean) => {
    const detail = detailPaneRef;
    const closeBtn = closeBtnRef;
    const targets: HTMLElement[] = [];
    if (detail) targets.push(detail);
    if (closeBtn) targets.push(closeBtn);

    targets.forEach((el) => {
      if (visible) {
        el.style.removeProperty('opacity');
        el.style.removeProperty('transform');
      } else {
        el.style.opacity = '0';
        el.style.transform = el === closeBtn ? 'translateY(-6px)' : 'translateY(10px)';
      }
    });
  };

  const runOpenAnimation = (anchor: ExpansionAnchor) => {
    if (!shellRef) return;

    shellRef.style.removeProperty('opacity');

    resetOpenState();

    setSecondaryUi(false);

    const from = computeClipVars(anchor.rect);
    applyClip(from, anchor.radiusPx, 1);

    if (prefersReducedMotion()) {
      applyClip({ top: 0, right: 0, bottom: 0, left: 0 }, 0, 0);
      setSecondaryUi(true);
      return;
    }

    requestAnimationFrame(() => {
      if (!shellRef) return;

      clipAnimation = animate(shellRef, {
        '--clip-top': [`${from.top}px`, '0px'],
        '--clip-right': [`${from.right}px`, '0px'],
        '--clip-bottom': [`${from.bottom}px`, '0px'],
        '--clip-left': [`${from.left}px`, '0px'],
        '--clip-radius': [`${anchor.radiusPx}px`, '0px'],
        '--expansion-border-alpha': ['1', '0'],
        ease: 'outCubic',
        duration: OPEN_CLIP_DURATION_MS,
        onComplete: () => {
          setSecondaryUi(true);
        },
      });

      const secondaryTargets = [detailPaneRef, closeBtnRef].filter(Boolean) as HTMLElement[];
      if (secondaryTargets.length > 0) {
        uiAnimation = animate(secondaryTargets, {
          opacity: [0, 1],
          y: [8, 0],
          delay: SECONDARY_IN_DELAY_MS,
          duration: SECONDARY_IN_DURATION_MS,
          ease: 'outQuad',
        });
      }
    });
  };

  const runCloseAnimation = (anchor: ExpansionAnchor) => {
    if (!shellRef || closeStarted) return;
    closeStarted = true;

    clipAnimation?.cancel();
    uiAnimation?.cancel();

    const to = computeClipVars(anchor.rect);

    const secondaryTargets = [detailPaneRef, closeBtnRef].filter(Boolean) as HTMLElement[];
    if (secondaryTargets.length > 0) {
      animate(secondaryTargets, {
        opacity: [1, 0],
        y: [0, 8],
        duration: SECONDARY_OUT_DURATION_MS,
        ease: 'inQuad',
      });
    }

    if (prefersReducedMotion()) {
      props.onClosed?.();
      return;
    }

    clipAnimation = animate(shellRef, {
      '--clip-top': ['0px', `${to.top}px`],
      '--clip-right': ['0px', `${to.right}px`],
      '--clip-bottom': ['0px', `${to.bottom}px`],
      '--clip-left': ['0px', `${to.left}px`],
      '--clip-radius': ['0px', `${anchor.radiusPx}px`],
      '--expansion-border-alpha': ['0', '1'],
      ease: 'inCubic',
      duration: CLOSE_CLIP_DURATION_MS,
      onComplete: () => {
        props.onClosed?.();
      },
    });
  };

  const runFadeClose = () => {
    if (!shellRef || closeStarted) return;
    closeStarted = true;

    clipAnimation?.cancel();
    uiAnimation?.cancel();

    if (prefersReducedMotion()) {
      props.onClosed?.();
      return;
    }

    clipAnimation = animate(shellRef, {
      opacity: [1, 0],
      duration: CLOSE_FADE_DURATION_MS,
      ease: 'outQuad',
      onComplete: () => props.onClosed?.(),
    });
  };

  const { detailError, detailLoading, resolvedDetail, refreshDetail, retryDetail } =
    useEventDetailState(eventAccessor, detailAccessor);

  const { showEditor, setShowEditor, showShareModal, setShowShareModal, handleShare } =
    useEventExpansionUi(eventAccessor, canEdit);
  const { handleBackdropClick } = useBackdropClose(isOpen, props.onClose);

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
  const splitPulseScript = createMemo(() => {
    const script = resolvedPulseScript();
    if (!script) return { header: '', body: '' };
    return splitPulseScriptAtFirstSection(script);
  });

  const resolvedTicketingUrl = createMemo(() => resolvedDetail()?.poster?.ticketing_url);

  createEffect(() => {
    if (!isOpen()) return;
    const script = resolvedPulseScript();
    if (!script) return;
    const connection = getNavigatorConnection();
    if (!shouldPrefetch(connection)) return;
    const match = script.match(SPOTIFY_EMBED_URL_REGEX);
    if (!match) return;
    const embedUrl = buildSpotifyEmbedUrl(match[0]);
    if (!embedUrl) return;
    prewarmSpotifyEmbedIframe(embedUrl, {
      allow: DEFAULT_SPOTIFY_IFRAME_ALLOW,
      title: DEFAULT_SPOTIFY_IFRAME_TITLE,
    });
  });

  // Extract event type (e.g., "music", "comedy") from pulse script for poster badge
  const eventType = createMemo(() => {
    const script = resolvedPulseScript();
    if (!script) return null;
    const match = script.match(/\*\*Type:\*\*\s*([^\n]+)/i);
    return match ? match[1].trim() : null;
  });

  createEffect(() => {
    const anchor = props.anchor ?? null;
    if (!shellRef || !isOpen() || !anchor) return;
    if (props.closing) return;
    runOpenAnimation(anchor);
  });

  createEffect(() => {
    if (!shellRef || !isOpen() || props.anchor) return;
    if (props.closing) return;

    // URL-opened expansions (no click anchor) should render immediately.
    resetOpenState();
    shellRef.style.removeProperty('opacity');
    applyClip({ top: 0, right: 0, bottom: 0, left: 0 }, 0, 0);
    setSecondaryUi(true);
  });

  createEffect(() => {
    const anchor = props.anchor ?? null;
    if (!shellRef) return;
    if (!props.closing) return;
    if (!anchor) {
      runFadeClose();
      return;
    }
    runCloseAnimation(anchor);
  });

  onCleanup(() => {
    clipAnimation?.cancel();
    uiAnimation?.cancel();
  });

  return (
    <ModalShell
      open={isOpen()}
      onOpenChange={(open) => {
        if (!open) props.onClose();
      }}
      overlayClass="modal-overlay modal-overlay--expansion"
      containerClass="modal-container modal-container--fullscreen"
      contentClass="modal-content modal-content--fullscreen expansion-shell"
      contentProps={{
        ref: (el) => {
          shellRef = el;
        },
      }}
      overlayProps={{ onClick: handleBackdropClick }}
    >
      <button
        type="button"
        class="close-btn absolute top-4 right-4 z-[5]"
        onClick={props.onClose}
        aria-label="Close"
        ref={closeBtnRef}
      />
      <div class="expansion-grid">
        <EventExpansionPosterPane
          posterId={props.event.poster_id}
          posterUrl={resolvedPosterUrl()}
          posterMedia={resolvedPosterMedia()}
          title={resolvedTitle()}
          datetime={resolvedEventDatetime()}
          datetimes={resolvedEventDatetimes()}
          displayLocation={displayLocation()}
          eventType={eventType()}
        />

        <div class="expansion-detail-pane" ref={detailPaneRef}>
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
            <div class="mb-4 event-expansion-actions overflow-x-auto overflow-y-hidden" aria-label="Event actions">
              <div class="flex min-w-max items-center gap-2 pr-1">
                <LikeButton posterId={props.event.poster_id} />

                <Button
                  variant="ghost"
                  size="sm"
                  onClick={handleShare}
                  class="shrink-0 whitespace-nowrap"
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
                    class="shrink-0 whitespace-nowrap"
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
                  <Button
                    variant="warning"
                    size="sm"
                    onClick={() => setShowEditor(true)}
                    class="shrink-0 whitespace-nowrap"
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
                        d="m16.862 4.487 1.687-1.688a1.875 1.875 0 1 1 2.652 2.652L10.582 16.07a4.5 4.5 0 0 1-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 0 1 1.13-1.897l8.932-8.931Zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0 1 15.75 21H5.25A2.25 2.25 0 0 1 3 18.75V8.25A2.25 2.25 0 0 1 5.25 6H10"
                      />
                    </svg>
                    <span>EDIT</span>
                  </Button>
                </Show>
              </div>
            </div>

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
                {/* Header section (title + tags) */}
                <Show when={splitPulseScript().header}>
                  <PulseScriptRenderer
                    markdown={splitPulseScript().header}
                    venueMapsUrl={resolvedVenueMapsUrl() ?? undefined}
                    venueOverride={resolvedVenueOverride()}
                  />
                </Show>

                {/* Body section (lineup, event details, etc.) */}
                <Show when={splitPulseScript().body}>
                  <PulseScriptRenderer
                    markdown={splitPulseScript().body}
                    venueMapsUrl={resolvedVenueMapsUrl() ?? undefined}
                    venueOverride={resolvedVenueOverride()}
                  />
                </Show>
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
