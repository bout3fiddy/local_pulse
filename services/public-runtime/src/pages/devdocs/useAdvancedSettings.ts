/**
 * Shared `runWithoutScrollJump` helper for the `/dev` developer docs page.
 * Consumers: `./DevDocs.tsx` and nested doc-section components that
 * trigger state changes during scroll.
 */

type UseAdvancedSettingsResult = {
  runWithoutScrollJump: (action: () => void) => void;
};

const applyInstantScroll = (targetTop: number) => {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;

  const html = document.documentElement;
  const body = document.body;
  const previousHtmlBehavior = html.style.scrollBehavior;
  const previousBodyBehavior = body.style.scrollBehavior;

  html.style.scrollBehavior = 'auto';
  body.style.scrollBehavior = 'auto';
  window.scrollTo({ top: targetTop, left: 0, behavior: 'auto' });
  html.style.scrollBehavior = previousHtmlBehavior;
  body.style.scrollBehavior = previousBodyBehavior;
};

const scheduleScrollRestore = (capturedScrollY: number) => {
  if (typeof window === 'undefined' || capturedScrollY < 48) return;

  const tryRestore = () => {
    if (window.scrollY > capturedScrollY + 32) return;
    if (Math.abs(window.scrollY - capturedScrollY) <= 2) return;
    applyInstantScroll(capturedScrollY);
  };

  // First pass in the next paint to avoid visible top-jump flicker.
  window.requestAnimationFrame(() => {
    tryRestore();
  });

  [16, 80, 180].forEach((delay) => {
    window.setTimeout(() => {
      tryRestore();
    }, delay);
  });
};

export const useAdvancedSettings = (): UseAdvancedSettingsResult => {
  const runWithoutScrollJump = (action: () => void) => {
    if (typeof window === 'undefined') {
      action();
      return;
    }

    const capturedScrollY = window.scrollY;
    action();
    scheduleScrollRestore(capturedScrollY);
  };

  return {
    runWithoutScrollJump,
  };
};
