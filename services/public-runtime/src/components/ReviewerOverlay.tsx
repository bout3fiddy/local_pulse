import { createSignal, createEffect, onCleanup, Show, untrack } from 'solid-js';
import { useAuth } from '@/stores/auth';
import { isModalOpen } from '@/stores/modal';
import { fetchReviewerStatus, submitReviewerFeedback } from '@/lib/api/reviewer';
import { showSuccess, showError } from '@/lib/toast/runtime';
import Button from '@/components/ui/Button';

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

const WAND_CURSOR_SVG = `url("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 640 640' width='24' height='24' fill='%23222'><path d='M462.5 76.2L374.3 164.4L475.6 265.7L563.8 177.5C571.6 169.6 576 159 576 148C576 137 571.6 126.4 563.8 118.5L521.5 76.2C513.6 68.4 503 64 492 64C481 64 470.4 68.4 462.5 76.2zM340.4 198.3L76.2 462.5C68.4 470.4 64 481 64 492C64 503 68.4 513.6 76.2 521.5L118.5 563.8C126.4 571.6 137 576 148 576C159 576 169.6 571.6 177.5 563.8L441.7 299.6L340.4 198.3z'/></svg>") 2 22, crosshair`;

const REVIEW_MODE_STYLES = `
[data-review-mode] .profile-trigger {
  border-color: hsl(0 76% 43%) !important;
  animation: reviewer-pulse 1.5s ease-in-out infinite;
}
[data-review-mode] .reviewer-capture-overlay,
[data-review-mode] .reviewer-capture-overlay * {
  cursor: ${WAND_CURSOR_SVG} !important;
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
    } else {
      document.documentElement.removeAttribute('data-review-mode');
      document.getElementById('reviewer-overlay-styles')?.remove();
    }
  });

  // Keyboard listener — only active for reviewers
  createEffect(() => {
    if (!isReviewer()) return;

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key === '.') {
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
      });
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

      <Show when={target()}>
        {(t) => {
          const pos = () => clampPopupPosition(t().x, t().y);
          return (
            <div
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
