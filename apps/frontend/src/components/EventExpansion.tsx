import { Show, createResource, onMount, onCleanup, createMemo, createSignal, createEffect } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import { checkCanEdit } from '@/lib/api';
import { createEventSlug, getDisplayLocation } from '@/utils/event';
import { useAuth, getAccessToken } from '@/stores/auth';
import PulseScriptRenderer from './PulseScriptRenderer';
import PulseEditor from './PulseEditor';
import { DateBadge, Button, Spinner } from '@/components/ui';
import { fetchEventDetailCached, getCachedEventDetail } from '@/lib/cache/eventDetails';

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
    async (posterId) => (posterId ? fetchEventDetailCached(posterId) : null)
  );
  const resolvedDetail = createMemo(() => {
    const cached = getCachedEventDetail(props.event.poster_id);
    return props.detail ?? cached ?? eventDetail();
  });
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

  return (
    <div
      class="modal-backdrop"
      onClick={handleBackdropClick}
    >
      <div class="relative w-full h-full bg-bg-primary overflow-hidden">
        <button
          type="button"
          class="close-btn absolute top-4 right-4 z-(--z-dropdown)"
          onClick={props.onClose}
          aria-label="Close"
        />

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

          <div class="flex flex-col p-8 overflow-y-auto h-full">
            <Show
              when={!detailLoading() && resolvedDetail()}
              fallback={
                <div class="flex flex-col items-center justify-center py-20 gap-4">
                  <Spinner size="md" />
                  <div class="font-mono text-sm text-fg-tertiary tracking-widest">LOADING...</div>
                </div>
              }
            >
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
              </div>

              <div class="flex-1">
                <Show
                  when={resolvedDetail()?.poster?.compiled_pulse_script}
                  fallback={
                    <div class="flex items-center justify-center py-12">
                      <span class="font-mono text-sm text-fg-tertiary tracking-widest uppercase">
                        Pulse script unavailable
                      </span>
                    </div>
                  }
                >
                  <PulseScriptRenderer
                    markdown={resolvedDetail()!.poster!.compiled_pulse_script!}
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

export default EventExpansion;
