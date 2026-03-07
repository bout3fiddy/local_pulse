import { createEffect, createMemo, createResource, createSignal, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import type { EventDetail, EventSummary, GooglePlacesData, PosterMedia } from '@/types/event';
import { checkCanEdit } from '@/lib/api';
import { fetchEventDetail } from '@/lib/api/events';
import { getDisplayLocation } from '@/utils/event';
import { getAccessToken } from '@/stores/auth';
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
import { submitEventDwellTelemetry, submitEventViewTelemetry } from '@/lib/telemetry';

/**
 * Resolved event content accessors.
 *
 * Groups the display-ready fields derived from an EventSummary + EventDetail pair.
 * These accessors always travel together and represent the fully resolved state
 * needed to render an expanded event view.
 */
export interface ResolvedEventContent {
  displayLocation: Accessor<string | null>;
  resolvedTitle: Accessor<string>;
  resolvedPosterUrl: Accessor<string>;
  resolvedPosterMedia: Accessor<PosterMedia[]>;
  resolvedEventDatetime: Accessor<string | null>;
  resolvedEventDatetimes: Accessor<string[] | null>;
  resolvedVenueMapsUrl: Accessor<string | null | undefined>;
  resolvedVenueOverride: Accessor<
    { name?: string; googlePlaces: GooglePlacesData | null } | undefined
  >;
  resolvedPulseScript: Accessor<string | null | undefined>;
  splitPulseScript: Accessor<{ header: string; body: string }>;
  resolvedTicketingUrl: Accessor<string | null | undefined>;
  eventType: Accessor<string | null>;
}

const BACKDROP_GUARD_MS = 250;
const SPOTIFY_EMBED_URL_REGEX =
  /(?:https?:\/\/)?(?:open\.)?spotify\.com\/(?:embed\/)?(?:artist|track|album|playlist)\/[a-zA-Z0-9]+/i;
const EVENT_TYPE_REGEX = /\*\*Type:\*\*\s*([^\n]+)/i;

const DETAIL_FETCH_ERROR_MESSAGE = 'Failed to load event details';
const DETAIL_REFRESH_ERROR_MESSAGE = 'Failed to refresh event details';
const EDIT_PERMISSION_ERROR_MESSAGE = 'Failed to resolve edit permission';

function resolveEventToken(event: EventSummary): string | undefined {
  if (event.published !== false) return undefined;
  return getAccessToken() || undefined;
}

function fallbackOnError<T>(
  error: unknown,
  fallbackValue: T,
  options: {
    fallbackMessage: string;
    onError?: (error: Error) => void;
  }
): T {
  const resolved = error instanceof Error ? error : new Error(options.fallbackMessage);
  options.onError?.(resolved);
  return fallbackValue;
}

function cacheDetail(event: EventSummary, detail: EventDetail): void {
  setCachedEventDetail(event.poster_id, detail, resolveEventToken(event));
}

function getCachedDetail(event: EventSummary): EventDetail | null {
  return getCachedEventDetail(event.poster_id, resolveEventToken(event));
}

export function useEventDetailState(
  event: Accessor<EventSummary>,
  initialDetail?: Accessor<EventDetail | null | undefined>
) {
  const [detailError, setDetailError] = createSignal<Error | null>(null);
  const [overrideDetail, setOverrideDetail] = createSignal<EventDetail | null>(null);

  const detailFetchKey = createMemo(() => {
    if (initialDetail?.()) return null;
    const currentEvent = event();
    if (currentEvent.published === false) {
      const token = resolveEventToken(currentEvent);
      if (!token) return null;
      return { id: currentEvent.poster_id, token };
    }
    return { id: currentEvent.poster_id, token: undefined as string | undefined };
  });

  const [eventDetail, { refetch: refetchEventDetail }] = createResource(
    () => detailFetchKey(),
    async (input) => {
      if (!input) return null;
      try {
        const detail = await fetchEventDetailCached(input.id, input.token);
        setDetailError(null);
        return detail;
      } catch (error) {
        return fallbackOnError(error, null, {
          fallbackMessage: DETAIL_FETCH_ERROR_MESSAGE,
          onError: setDetailError,
        });
      }
    },
    {
      initialValue: null,
    }
  );

  const resolvedDetail = createMemo(() => {
    const currentEvent = event();
    const cached = getCachedDetail(currentEvent);
    return overrideDetail() ?? initialDetail?.() ?? cached ?? eventDetail();
  });

  const detailLoading = createMemo(() => !initialDetail?.() && eventDetail.loading);

  const fetchLatestDetail = async (targetEvent: EventSummary): Promise<EventDetail | null> => {
    try {
      return await fetchEventDetail(targetEvent.poster_id, resolveEventToken(targetEvent), {
        cache: 'no-store',
      });
    } catch (error) {
      return fallbackOnError(error, null, {
        fallbackMessage: DETAIL_REFRESH_ERROR_MESSAGE,
        onError: (err) => console.warn('Event detail refresh failed:', err),
      });
    }
  };

  const applyDetail = (targetEvent: EventSummary, detail: EventDetail): void => {
    cacheDetail(targetEvent, detail);
    setOverrideDetail(detail);
  };

  const revalidateDetail = async (): Promise<void> => {
    const currentEvent = event();
    const latest = await fetchLatestDetail(currentEvent);
    if (!latest) return;
    applyDetail(currentEvent, latest);
  };

  const refreshDetail = async (content: string) => {
    const current = resolvedDetail();
    const currentEvent = event();

    if (current?.poster) {
      const optimistic: EventDetail = {
        ...current,
        poster: {
          ...current.poster,
          compiled_pulse_script: content,
        },
      };
      applyDetail(currentEvent, optimistic);
    }

    const latest = await fetchLatestDetail(currentEvent);
    if (!latest) return;
    applyDetail(currentEvent, latest);
  };

  createEffect(() => {
    const posterId = event().poster_id;
    if (!posterId) return;
    const unsubscribe = subscribeEventDetailInvalidation((invalidatedPosterIds) => {
      if (!invalidatedPosterIds.includes(posterId)) return;
      void revalidateDetail();
    });
    onCleanup(unsubscribe);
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

export function useEventEditPermission(event: Accessor<EventSummary>, isAuthenticated: Accessor<boolean>) {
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
      } catch (error) {
        return fallbackOnError(error, false, {
          fallbackMessage: EDIT_PERMISSION_ERROR_MESSAGE,
          onError: (err) => console.warn('Edit permission check failed:', err),
        });
      }
    },
    { initialValue: false }
  );

  return createMemo(() => permission() ?? false);
}

export function useEventExpansionUi(event: Accessor<EventSummary>, canEdit: Accessor<boolean>) {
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

export function useEventExpansionTelemetry(event: Accessor<EventSummary>, open: Accessor<boolean>) {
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

export function useBackdropClose(open: Accessor<boolean>, onClose: () => void) {
  let openedAt = 0;

  createEffect(() => {
    if (open()) {
      openedAt = Date.now();
      return;
    }
    openedAt = 0;
  });

  const handleBackdropClick = () => {
    if (openedAt <= 0) {
      return;
    }
    if (Date.now() - openedAt < BACKDROP_GUARD_MS) {
      return;
    }
    onClose();
  };

  return { handleBackdropClick };
}

export function useResolvedEventContent(
  event: Accessor<EventSummary>,
  detail: Accessor<EventDetail | null | undefined>,
  open: Accessor<boolean>
): ResolvedEventContent {
  const displayLocation = createMemo(() => getDisplayLocation(event()));
  const resolvedTitle = createMemo(() => detail()?.event.title ?? event().title);
  const resolvedPosterUrl = createMemo(() => detail()?.poster_url ?? event().poster_url);
  const resolvedPosterMedia = createMemo(() => detail()?.poster_media ?? event().poster_media ?? []);
  const resolvedEventDatetime = createMemo(() => detail()?.event.event_datetime ?? event().event_datetime);
  const resolvedEventDatetimes = createMemo(
    () => detail()?.event.event_datetimes ?? event().event_datetimes
  );
  const resolvedVenueMapsUrl = createMemo(
    () => detail()?.venue?.google_places?.google_maps_uri ?? event().venue_maps_url
  );
  const resolvedVenueOverride = createMemo(() => {
    const venue = detail()?.venue;
    if (!venue?.google_places) return undefined;
    return {
      name: venue.name ?? undefined,
      googlePlaces: venue.google_places,
    };
  });
  const resolvedPulseScript = createMemo(() => detail()?.poster?.compiled_pulse_script);
  const splitPulseScript = createMemo(() => {
    const script = resolvedPulseScript();
    if (!script) return { header: '', body: '' };
    return splitPulseScriptAtFirstSection(script);
  });
  const resolvedTicketingUrl = createMemo(() => detail()?.poster?.ticketing_url);

  createEffect(() => {
    if (!open()) return;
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

  const eventType = createMemo(() => {
    const script = resolvedPulseScript();
    if (!script) return null;
    const match = script.match(EVENT_TYPE_REGEX);
    return match ? match[1].trim() : null;
  });

  return {
    displayLocation,
    resolvedTitle,
    resolvedPosterUrl,
    resolvedPosterMedia,
    resolvedEventDatetime,
    resolvedEventDatetimes,
    resolvedVenueMapsUrl,
    resolvedVenueOverride,
    resolvedPulseScript,
    splitPulseScript,
    resolvedTicketingUrl,
    eventType,
  };
}
