import { Show, createEffect, createSignal, onCleanup } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import type { ExpansionAnchor } from '@/types/expansion';
import { useAuth } from '@/stores/auth';
import PulseScriptRenderer from './PulseScriptRenderer';
import PulseEditor from './PulseEditor';
import ShareModal from './ShareModal';
import { Button, Spinner, ModalShell } from '@/components/ui';
import LikeButton from '@/components/LikeButton';
import EventExpansionPosterPane from '@/components/EventExpansionPosterPane';
import {
  animateCssProperties,
  applyClipStyles,
  computeClipVars as computeClipVarsForViewport,
  EVENT_EXPANSION_ANIMATION_MS,
  type AnimationHandle,
  setCloseButtonHiddenTransform,
  setSecondaryUiVisibility,
} from './eventExpansionAnimationUtils';
import {
  useBackdropClose,
  useEventDetailState,
  useEventEditPermission,
  useEventExpansionTelemetry,
  useEventExpansionUi,
  useResolvedEventContent,
} from './EventExpansion.hooks';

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

function EventExpansion(props: EventExpansionProps) {
  const { isAuthenticated } = useAuth();
  const isOpen = () => props.open ?? true;
  const eventAccessor = () => props.event;
  const detailAccessor = () => props.detail;
  const canEdit = useEventEditPermission(eventAccessor, isAuthenticated);
  useEventExpansionTelemetry(eventAccessor, isOpen);

  let shellRef: HTMLDivElement | undefined;
  let detailPaneRef: HTMLDivElement | undefined;
  let closeBtnRef: HTMLButtonElement | undefined;

  let clipAnimation: AnimationHandle | null = null;
  let uiAnimation: AnimationHandle | null = null;
  let closeStarted = false;
  const [showPulseScript, setShowPulseScript] = createSignal(false);
  const handleClose = () => props.onClose();

  const resetOpenState = () => {
    closeStarted = false;
    clipAnimation?.cancel();
    uiAnimation?.cancel();
  };

  const prefersReducedMotion = (): boolean => {
    if (typeof window === 'undefined') return true;
    if (typeof window.matchMedia !== 'function') return false;
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  };

  const computeAnchorClipVars = (rect: ExpansionAnchor['rect']) => {
    if (typeof window === 'undefined') {
      return { top: 0, right: 0, bottom: 0, left: 0 };
    }
    return computeClipVarsForViewport(rect, window.innerWidth, window.innerHeight);
  };

  const setSecondaryUi = (visible: boolean) => {
    setSecondaryUiVisibility([detailPaneRef], visible);
    setCloseButtonHiddenTransform(closeBtnRef, visible);
  };

  const animateSecondaryUiIn = () => {
    const secondaryTargets = [detailPaneRef, closeBtnRef].filter(Boolean) as HTMLElement[];
    if (secondaryTargets.length === 0) return;
    uiAnimation = animateCssProperties(
      secondaryTargets,
      {
        opacity: ['0', '1'],
        transform: ['translateY(8px)', 'translateY(0px)'],
      },
      {
        delay: EVENT_EXPANSION_ANIMATION_MS.secondaryInDelay,
        duration: EVENT_EXPANSION_ANIMATION_MS.secondaryIn,
        easing: 'outQuad',
      }
    );
  };

  const animateSecondaryUiOut = () => {
    const secondaryTargets = [detailPaneRef, closeBtnRef].filter(Boolean) as HTMLElement[];
    if (secondaryTargets.length === 0) return;
    uiAnimation = animateCssProperties(
      secondaryTargets,
      {
        opacity: ['1', '0'],
        transform: ['translateY(0px)', 'translateY(8px)'],
      },
      {
        duration: EVENT_EXPANSION_ANIMATION_MS.secondaryOut,
        easing: 'inQuad',
      }
    );
  };

  const showSecondaryUiAfterOpen = () => {
    setSecondaryUi(true);
    setShowPulseScript(true);
  };

  const completeClose = () => {
    setShowPulseScript(false);
    props.onClosed?.();
  };

  const runOpenAnimation = (anchor: ExpansionAnchor) => {
    if (!shellRef) return;

    shellRef.style.removeProperty('opacity');
    shellRef.style.removeProperty('transform');

    resetOpenState();

    setSecondaryUi(false);
    setShowPulseScript(false);

    if (anchor.source === 'featured') {
      applyClipStyles(shellRef, { top: 0, right: 0, bottom: 0, left: 0 }, 0, 0);

      if (prefersReducedMotion()) {
        showSecondaryUiAfterOpen();
        return;
      }

      requestAnimationFrame(() => {
        if (!shellRef) return;

        clipAnimation = animateCssProperties(
          shellRef,
          {
            opacity: ['0', '1'],
            transform: ['translateY(18px)', 'translateY(0px)'],
          },
          {
            easing: 'outCubic',
            duration: EVENT_EXPANSION_ANIMATION_MS.openClip,
            onComplete: () => {
              if (!shellRef) return;
              shellRef.style.removeProperty('transform');
              showSecondaryUiAfterOpen();
            },
          }
        );

        animateSecondaryUiIn();
      });
      return;
    }

    const from = computeAnchorClipVars(anchor.rect);
    applyClipStyles(shellRef, from, anchor.radiusPx, 1);

    if (prefersReducedMotion()) {
      applyClipStyles(shellRef, { top: 0, right: 0, bottom: 0, left: 0 }, 0, 0);
      showSecondaryUiAfterOpen();
      return;
    }

    requestAnimationFrame(() => {
      if (!shellRef) return;

      clipAnimation = animateCssProperties(
        shellRef,
        {
        '--clip-top': [`${from.top}px`, '0px'],
        '--clip-right': [`${from.right}px`, '0px'],
        '--clip-bottom': [`${from.bottom}px`, '0px'],
        '--clip-left': [`${from.left}px`, '0px'],
        '--clip-radius': [`${anchor.radiusPx}px`, '0px'],
        '--expansion-border-alpha': ['1', '0'],
      },
        {
          easing: 'outCubic',
          duration: EVENT_EXPANSION_ANIMATION_MS.openClip,
          onComplete: () => {
            showSecondaryUiAfterOpen();
          },
        }
      );

      animateSecondaryUiIn();
    });
  };

  const runCloseAnimation = (anchor: ExpansionAnchor) => {
    if (!shellRef || closeStarted) return;
    closeStarted = true;

    clipAnimation?.cancel();
    uiAnimation?.cancel();
    animateSecondaryUiOut();

    if (anchor.source === 'featured') {
      if (prefersReducedMotion()) {
        completeClose();
        return;
      }

      clipAnimation = animateCssProperties(
        shellRef,
        {
          opacity: ['1', '0'],
          transform: ['translateY(0px)', 'translateY(12px)'],
        },
        {
          easing: 'outQuad',
          duration: EVENT_EXPANSION_ANIMATION_MS.closeFade,
          onComplete: () => {
            if (!shellRef) return;
            shellRef.style.removeProperty('transform');
            completeClose();
          },
        }
      );
      return;
    }

    const to = computeAnchorClipVars(anchor.rect);

    if (prefersReducedMotion()) {
      completeClose();
      return;
    }

    clipAnimation = animateCssProperties(
      shellRef,
      {
        '--clip-top': ['0px', `${to.top}px`],
        '--clip-right': ['0px', `${to.right}px`],
        '--clip-bottom': ['0px', `${to.bottom}px`],
        '--clip-left': ['0px', `${to.left}px`],
        '--clip-radius': ['0px', `${anchor.radiusPx}px`],
        '--expansion-border-alpha': ['0', '1'],
      },
      {
        easing: 'inCubic',
        duration: EVENT_EXPANSION_ANIMATION_MS.closeClip,
        onComplete: () => {
          completeClose();
        },
      }
    );
  };

  const runFadeClose = () => {
    if (!shellRef || closeStarted) return;
    closeStarted = true;

    clipAnimation?.cancel();
    uiAnimation?.cancel();

    if (prefersReducedMotion()) {
      completeClose();
      return;
    }

    clipAnimation = animateCssProperties(
      shellRef,
      {
        opacity: ['1', '0'],
      },
      {
        duration: EVENT_EXPANSION_ANIMATION_MS.closeFade,
        easing: 'outQuad',
        onComplete: () => completeClose(),
      }
    );
  };

  const { detailError, detailLoading, resolvedDetail, refreshDetail, retryDetail } =
    useEventDetailState(eventAccessor, detailAccessor);

  const { showEditor, setShowEditor, showShareModal, setShowShareModal, handleShare } =
    useEventExpansionUi(eventAccessor, canEdit);
  const { handleBackdropClick } = useBackdropClose(isOpen, handleClose);

  const {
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
  } = useResolvedEventContent(eventAccessor, resolvedDetail, isOpen);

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
    shellRef.style.removeProperty('transform');
    applyClipStyles(shellRef, { top: 0, right: 0, bottom: 0, left: 0 }, 0, 0);
    showSecondaryUiAfterOpen();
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
        if (!open) handleClose();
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
        onClick={() => handleClose()}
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
                <Show when={showPulseScript()}>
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
