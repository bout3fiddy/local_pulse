import { createSignal, type Accessor } from 'solid-js';

type UseAdvancedSettingsResult = {
  mobileContentsOpen: Accessor<boolean>;
  setMobileContentsOpen: (value: boolean) => void;
  startupChecklistOpen: Accessor<boolean>;
  setStartupChecklistOpen: (value: boolean | ((prev: boolean) => boolean)) => boolean;
  transportEnvelopeOpen: Accessor<boolean>;
  setTransportEnvelopeOpen: (value: boolean | ((prev: boolean) => boolean)) => boolean;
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
  const [mobileContentsOpen, setMobileContentsOpen] = createSignal(false);
  const [transportEnvelopeOpen, setTransportEnvelopeOpen] = createSignal(false);
  const [startupChecklistOpen, setStartupChecklistOpen] = createSignal(false);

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
    mobileContentsOpen,
    setMobileContentsOpen,
    startupChecklistOpen,
    setStartupChecklistOpen,
    transportEnvelopeOpen,
    setTransportEnvelopeOpen,
    runWithoutScrollJump,
  };
};
