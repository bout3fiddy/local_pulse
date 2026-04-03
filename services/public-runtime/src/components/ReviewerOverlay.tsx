import { createSignal, createEffect, onCleanup, Show, untrack } from 'solid-js';
import { useAuth } from '@/stores/auth';
import { isModalOpen } from '@/stores/modal';
import {
  fetchReviewerStatus,
  submitReviewerFeedback,
  type BreadcrumbEntry,
} from '@/lib/api/reviewer';
import { showSuccess, showError } from '@/lib/toast/runtime';
import Button from '@/components/ui/Button';

const BREADCRUMB_LIMIT = 20;
const SCROLL_THROTTLE_MS = 1000;

interface AnnotationTarget {
  x: number;
  y: number;
  selector: string | null;
  tag: string | null;
  text: string | null;
}

const TEXTAREA_CLASSES =
  'w-full px-4 py-3 font-mono text-sm bg-bg-secondary border rounded ' +
  'text-fg-primary placeholder:text-fg-tertiary ' +
  'focus:outline-none focus-visible:outline focus-visible:outline-2 ' +
  'focus-visible:outline-[var(--color-focus-ring)] focus-visible:outline-offset-2 ' +
  'transition-colors border-border focus:border-accent-blue resize-none';

const POPUP_WIDTH = 320;
const POPUP_HEIGHT_EST = 280;
const POPUP_MARGIN = 16;

const REVIEW_MODE_STYLES = `
[data-review-mode] .profile-trigger {
  border-color: hsl(0 76% 43%) !important;
  animation: reviewer-pulse 1.5s ease-in-out infinite;
}
@keyframes reviewer-pulse {
  0%, 100% { box-shadow: 0 0 0 0 hsl(0 76% 43% / 0.5); }
  50% { box-shadow: 0 0 0 5px hsl(0 76% 43% / 0); }
}
`;

function generateSelector(el: Element): string | null {
  const parts: string[] = [];
  let current: Element | null = el;
  while (current && current !== document.body && parts.length < 10) {
    let selector = current.tagName.toLowerCase();
    if (current.id) {
      selector += `#${current.id}`;
      parts.unshift(selector);
      break;
    }
    const classes = Array.from(current.classList)
      .filter((c) => !c.startsWith('_'))
      .slice(0, 3);
    if (classes.length > 0) {
      selector += `.${classes.join('.')}`;
    }
    const parent = current.parentElement;
    if (parent) {
      const siblings = Array.from(parent.children).filter(
        (c) => c.tagName === current!.tagName,
      );
      if (siblings.length > 1) {
        const index = siblings.indexOf(current) + 1;
        selector += `:nth-of-type(${index})`;
      }
    }
    parts.unshift(selector);
    current = current.parentElement;
  }
  return parts.length > 0 ? parts.join(' > ') : null;
}

function clampPopupPosition(x: number, y: number): { left: number; top: number } {
  const vw = window.innerWidth;
  const vh = window.innerHeight;

  // Try placing to the right and below the click
  let left = x + POPUP_MARGIN;
  let top = y + POPUP_MARGIN;

  // Flip horizontally if it would overflow
  if (left + POPUP_WIDTH > vw - POPUP_MARGIN) {
    left = x - POPUP_WIDTH - POPUP_MARGIN;
  }
  // Flip vertically if it would overflow
  if (top + POPUP_HEIGHT_EST > vh - POPUP_MARGIN) {
    top = y - POPUP_HEIGHT_EST - POPUP_MARGIN;
  }

  // Final clamp to keep fully within viewport
  left = Math.max(POPUP_MARGIN, Math.min(left, vw - POPUP_WIDTH - POPUP_MARGIN));
  top = Math.max(POPUP_MARGIN, Math.min(top, vh - POPUP_HEIGHT_EST - POPUP_MARGIN));

  return { left, top };
}

export default function ReviewerOverlay() {
  const auth = useAuth();
  const [isReviewer, setIsReviewer] = createSignal(false);
  const [reviewMode, setReviewMode] = createSignal(false);
  const [target, setTarget] = createSignal<AnnotationTarget | null>(null);
  const [comment, setComment] = createSignal('');
  const [submitting, setSubmitting] = createSignal(false);
  const [cursorPos, setCursorPos] = createSignal<{ x: number; y: number } | null>(null);

  // --- Breadcrumb ring buffer (always active for reviewers) ---
  const breadcrumbs: BreadcrumbEntry[] = [];

  function pushBreadcrumb(entry: BreadcrumbEntry) {
    breadcrumbs.push(entry);
    if (breadcrumbs.length > BREADCRUMB_LIMIT) breadcrumbs.shift();
  }

  function drainBreadcrumbs(): BreadcrumbEntry[] {
    return breadcrumbs.splice(0);
  }

  // Collect clicks, navigations, and scroll breadcrumbs when reviewer is active
  createEffect(() => {
    if (!isReviewer()) return;

    const onClick = (e: MouseEvent) => {
      // Skip clicks that are part of the feedback flow itself
      if (reviewMode()) return;
      if ((e.target as HTMLElement)?.closest?.('.reviewer-capture-overlay, [data-reviewer-popup]'))
        return;
      const el = e.target as Element | null;
      pushBreadcrumb({
        t: Math.floor(Date.now() / 1000),
        type: 'click',
        selector: (el ? generateSelector(el) : undefined) ?? undefined,
        text: el?.textContent?.trim().slice(0, 80) || undefined,
      });
    };

    let lastScrollT = 0;
    const onScroll = () => {
      const now = Date.now();
      if (now - lastScrollT < SCROLL_THROTTLE_MS) return;
      lastScrollT = now;
      pushBreadcrumb({
        t: Math.floor(now / 1000),
        type: 'scroll',
        y: Math.round(window.scrollY),
      });
    };

    // Track SPA navigations via popstate + pushState/replaceState
    let lastUrl = location.href;
    const recordNavIfChanged = () => {
      if (location.href !== lastUrl) {
        pushBreadcrumb({
          t: Math.floor(Date.now() / 1000),
          type: 'navigate',
          url: location.href,
        });
        lastUrl = location.href;
      }
    };

    const origPushState = history.pushState.bind(history);
    const origReplaceState = history.replaceState.bind(history);
    history.pushState = function (...args) {
      origPushState(...args);
      recordNavIfChanged();
    };
    history.replaceState = function (...args) {
      origReplaceState(...args);
      recordNavIfChanged();
    };

    // Seed initial navigate breadcrumb
    pushBreadcrumb({
      t: Math.floor(Date.now() / 1000),
      type: 'navigate',
      url: location.href,
    });

    document.addEventListener('click', onClick, true);
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('popstate', recordNavIfChanged);

    onCleanup(() => {
      document.removeEventListener('click', onClick, true);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('popstate', recordNavIfChanged);
      history.pushState = origPushState;
      history.replaceState = origReplaceState;
    });
  });

  function cancelAnnotation() {
    setTarget(null);
    setComment('');
  }

  const userId = () => auth.user()?.id ?? null;
  let fetchVersion = 0;
  createEffect(() => {
    if (!auth.initialized() || !userId()) {
      setIsReviewer(false);
      setReviewMode(false);
      cancelAnnotation();
      return;
    }
    const version = ++fetchVersion;
    untrack(() => {
      fetchReviewerStatus()
        .then((res) => {
          if (version === fetchVersion) setIsReviewer(res.is_reviewer);
        })
        .catch(() => {
          if (version === fetchVersion) setIsReviewer(false);
        });
    });
  });

  // Toggle data attribute + inject styles for profile-trigger animated border
  createEffect(() => {
    if (reviewMode()) {
      document.documentElement.setAttribute('data-review-mode', '');
      let styleEl = document.getElementById('reviewer-overlay-styles');
      if (!styleEl) {
        styleEl = document.createElement('style');
        styleEl.id = 'reviewer-overlay-styles';
        styleEl.textContent = REVIEW_MODE_STYLES;
        document.head.appendChild(styleEl);
      }
      onCleanup(() => {
        document.documentElement.removeAttribute('data-review-mode');
        document.getElementById('reviewer-overlay-styles')?.remove();
      });
    } else {
      document.documentElement.removeAttribute('data-review-mode');
      document.getElementById('reviewer-overlay-styles')?.remove();
    }
  });

  // Hide the native cursor and track mouse position for the floating pencil.
  // Uses inline styles on html+body (highest specificity) plus a stylesheet
  // fallback so no element can show the native cursor during capture mode.
  // Turn off review mode when reviewer status drops (e.g. fetch rejection),
  // so the cursor-hide effect doesn't stay active without a keyboard toggle.
  createEffect(() => {
    if (!isReviewer()) setReviewMode(false);
  });

  createEffect(() => {
    if (isReviewer() && reviewMode() && !target()) {
      document.documentElement.style.setProperty('cursor', 'none', 'important');
      document.body.style.setProperty('cursor', 'none', 'important');
      document.getElementById('reviewer-hide-cursor')?.remove();
      const hideCursor = document.createElement('style');
      hideCursor.id = 'reviewer-hide-cursor';
      hideCursor.textContent = '* { cursor: none !important; }';
      document.head.appendChild(hideCursor);

      let rafId = 0;
      const onMove = (e: MouseEvent) => {
        cancelAnimationFrame(rafId);
        rafId = requestAnimationFrame(() => setCursorPos({ x: e.clientX, y: e.clientY }));
      };
      const onLeave = () => setCursorPos(null);

      document.addEventListener('mousemove', onMove);
      document.addEventListener('mouseleave', onLeave);

      onCleanup(() => {
        cancelAnimationFrame(rafId);
        document.removeEventListener('mousemove', onMove);
        document.removeEventListener('mouseleave', onLeave);
        document.documentElement.style.removeProperty('cursor');
        document.body.style.removeProperty('cursor');
        hideCursor.remove();
        setCursorPos(null);
      });
    } else {
      setCursorPos(null);
    }
  });

  // Keyboard listener — only active for reviewers
  createEffect(() => {
    if (!isReviewer()) return;

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && (e.key === '.' || e.code === 'Period')) {
        e.preventDefault();
        if (isModalOpen()) return;
        if (target()) {
          cancelAnnotation();
          return;
        }
        setReviewMode((prev) => !prev);
      }

      if (e.key === 'Escape') {
        if (target()) {
          e.preventDefault();
          cancelAnnotation();
        } else if (reviewMode()) {
          e.preventDefault();
          setReviewMode(false);
        }
      }
    };

    document.addEventListener('keydown', onKeyDown);
    onCleanup(() => document.removeEventListener('keydown', onKeyDown));
  });

  function handleOverlayClick(e: MouseEvent) {
    e.preventDefault();
    e.stopPropagation();

    const x = e.clientX;
    const y = e.clientY;

    const overlayEl = e.currentTarget as HTMLElement;
    overlayEl.style.pointerEvents = 'none';
    const hitTarget = document.elementFromPoint(x, y);
    overlayEl.style.pointerEvents = 'auto';

    if (!hitTarget) return;

    setTarget({
      x,
      y,
      selector: generateSelector(hitTarget),
      tag: hitTarget.tagName.toLowerCase(),
      text: (hitTarget.textContent || '').trim().slice(0, 200) || null,
    });
  }

  async function handleSubmit() {
    const t = target();
    const text = comment().trim();
    if (!t || !text) return;

    setSubmitting(true);
    try {
      await submitReviewerFeedback({
        page_url: window.location.href,
        element_selector: t.selector,
        element_tag: t.tag,
        element_text: t.text,
        click_x: t.x,
        click_y: t.y,
        viewport_width: window.innerWidth,
        viewport_height: window.innerHeight,
        comment: text,
        breadcrumbs: [...breadcrumbs],
        // Browser diagnostics
        user_agent: navigator.userAgent,
        screen_width: window.screen.width,
        screen_height: window.screen.height,
        device_pixel_ratio: window.devicePixelRatio,
      });
      drainBreadcrumbs(); // Clear only after successful submit
      showSuccess('Feedback saved');
      cancelAnnotation();
      setReviewMode(false);
    } catch {
      showError('Failed to save feedback');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Show when={isReviewer()}>
      <Show when={reviewMode() && !target()}>
        <div
          class="reviewer-capture-overlay fixed inset-0 z-[9998]"
          onClick={handleOverlayClick}
        />
      </Show>

      <Show when={reviewMode() && cursorPos()}>
        {(pos) => (
          <svg
            class="fixed left-0 top-0 pointer-events-none z-[10000]"
            style={`transform:translate3d(${pos().x - 2}px,${pos().y - 22}px,0)`}
            width="24"
            height="24"
            viewBox="0 0 24 24"
            fill="none"
            stroke-width="1.5"
            stroke="#222"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="m16.862 4.487 1.687-1.688a1.875 1.875 0 1 1 2.652 2.652L6.832 19.82a4.5 4.5 0 0 1-1.897 1.13l-2.685.8.8-2.685a4.5 4.5 0 0 1 1.13-1.897L16.863 4.487Zm0 0L19.5 7.125"
            />
          </svg>
        )}
      </Show>

      <Show when={target()}>
        {(t) => {
          const pos = () => clampPopupPosition(t().x, t().y);
          return (
            <div
              data-reviewer-popup
              class="fixed z-[9999] w-80 bg-bg-primary border border-border rounded-lg shadow-xl p-4"
              style={`left:${pos().left}px;top:${pos().top}px`}
            >
              <textarea
                class={TEXTAREA_CLASSES}
                rows={4}
                placeholder="What's the issue?"
                value={comment()}
                onInput={(e) => setComment(e.currentTarget.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Escape') {
                    e.preventDefault();
                    e.stopPropagation();
                    cancelAnnotation();
                  }
                }}
                autofocus
              />

              <div class="flex justify-end gap-2 mt-3">
                <Button variant="ghost" size="sm" onClick={cancelAnnotation}>
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  loading={submitting()}
                  disabled={!comment().trim()}
                  onClick={handleSubmit}
                >
                  Submit
                </Button>
              </div>
            </div>
          );
        }}
      </Show>
    </Show>
  );
}
