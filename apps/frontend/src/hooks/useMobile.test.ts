import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MOBILE_BREAKPOINT, useMobile } from './useMobile';

describe('useMobile', () => {
  const originalInnerWidth = window.innerWidth;

  afterEach(() => {
    Object.defineProperty(window, 'innerWidth', {
      value: originalInnerWidth,
      writable: true,
    });
    vi.restoreAllMocks();
  });

  function setWindowWidth(width: number): void {
    Object.defineProperty(window, 'innerWidth', {
      value: width,
      writable: true,
    });
  }

  it('exports MOBILE_BREAKPOINT constant', () => {
    expect(MOBILE_BREAKPOINT).toBe(768);
  });

  it('returns true for mobile width on mount', async () => {
    setWindowWidth(375);

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const isMobile = useMobile();

        // Trigger the onMount effect
        queueMicrotask(() => {
          expect(isMobile()).toBe(true);
          dispose();
          resolve();
        });
      });
    });
  });

  it('returns false for desktop width on mount', async () => {
    setWindowWidth(1024);

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const isMobile = useMobile();

        queueMicrotask(() => {
          expect(isMobile()).toBe(false);
          dispose();
          resolve();
        });
      });
    });
  });

  it('returns false at exactly the breakpoint', async () => {
    setWindowWidth(MOBILE_BREAKPOINT);

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const isMobile = useMobile();

        queueMicrotask(() => {
          expect(isMobile()).toBe(false);
          dispose();
          resolve();
        });
      });
    });
  });

  it('returns true just below the breakpoint', async () => {
    setWindowWidth(MOBILE_BREAKPOINT - 1);

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const isMobile = useMobile();

        queueMicrotask(() => {
          expect(isMobile()).toBe(true);
          dispose();
          resolve();
        });
      });
    });
  });

  it('initializes with false before mount check', () => {
    createRoot((dispose) => {
      const isMobile = useMobile();

      // Before onMount runs, the initial value is false
      expect(isMobile()).toBe(false);

      dispose();
    });
  });
});
