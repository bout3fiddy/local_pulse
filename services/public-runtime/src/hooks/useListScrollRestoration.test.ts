/**
 * Regression tests for the scroll restoration retry window. The original
 * 2-rAF-then-scroll implementation lost to (a) the SPA router resetting
 * scroll to 0 after Landing mounted and (b) masonry/image layout still
 * settling on the first frame, which silently clamped the target.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { restoreScrollWithRetry } from "./useListScrollRestoration";

interface FakeWindow {
  scrollY: number;
  innerHeight: number;
  document: { documentElement: { scrollHeight: number } };
  scrollTo: (opts: { top: number; behavior: string }) => void;
  requestAnimationFrame: (cb: () => void) => number;
  scrollToCalls: Array<{ top: number }>;
}

function createFakeWindow(init: {
  scrollHeight: number;
  innerHeight?: number;
}): FakeWindow {
  const innerHeight = init.innerHeight ?? 1000;
  const win: FakeWindow = {
    scrollY: 0,
    innerHeight,
    document: {
      documentElement: { scrollHeight: init.scrollHeight },
    },
    scrollTo: (opts) => {
      win.scrollToCalls.push({ top: opts.top });
      const max = Math.max(
        0,
        win.document.documentElement.scrollHeight - win.innerHeight,
      );
      win.scrollY = Math.min(Math.max(0, opts.top), max);
    },
    requestAnimationFrame: (cb: () => void) => {
      queueMicrotask(cb);
      return 0;
    },
    scrollToCalls: [],
  };
  return win;
}

async function flushMicrotasks(): Promise<void> {
  // Two awaits cover rAF-in-microtask chains with multiple hops.
  for (let i = 0; i < 200; i++) {
    await Promise.resolve();
  }
}

describe("restoreScrollWithRetry", () => {
  let now = 0;
  const nowFn = () => now;

  beforeEach(() => {
    now = 0;
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("scrolls to target when doc is already tall enough", async () => {
    const win = createFakeWindow({ scrollHeight: 4000 });
    restoreScrollWithRetry(2323, win as unknown as Window, nowFn);
    await flushMicrotasks();
    expect(win.scrollY).toBe(2323);
  });

  it("waits for the doc to grow before committing the final scroll", async () => {
    // Short doc initially (think: 12 cards rendered, masonry spans not
    // yet measured); grows after a few frames as layout settles.
    const win = createFakeWindow({ scrollHeight: 2106 });
    let frame = 0;
    const origRaf = win.requestAnimationFrame;
    win.requestAnimationFrame = (cb) => {
      frame += 1;
      if (frame === 4) {
        win.document.documentElement.scrollHeight = 4000;
      }
      return origRaf(cb);
    };

    restoreScrollWithRetry(2323, win as unknown as Window, nowFn);
    await flushMicrotasks();
    expect(win.scrollY).toBe(2323);
  });

  it("re-asserts target when a late router reset snaps scroll back to 0", async () => {
    // Simulates Solid Router's scroll reset landing AFTER our first
    // scrollTo call. Without the retry loop the viewport would stay at 0.
    const win = createFakeWindow({ scrollHeight: 4000 });
    let frame = 0;
    const origRaf = win.requestAnimationFrame;
    win.requestAnimationFrame = (cb) => {
      frame += 1;
      // After our first retry-frame sets scrollY to target, the router
      // fires its reset. We expect the retry loop to push us back.
      if (frame === 2) {
        win.scrollY = 0;
      }
      return origRaf(cb);
    };

    restoreScrollWithRetry(2323, win as unknown as Window, nowFn);
    await flushMicrotasks();
    expect(win.scrollY).toBe(2323);
  });

  it("stops retrying once the wall-clock budget is exhausted", async () => {
    // Doc never grows enough; we clamp to the max available and stop.
    const win = createFakeWindow({ scrollHeight: 1500, innerHeight: 1000 });
    now = 0;
    const origRaf = win.requestAnimationFrame;
    win.requestAnimationFrame = (cb) => {
      now += 16; // advance "time" with each frame
      return origRaf(cb);
    };

    restoreScrollWithRetry(5000, win as unknown as Window, nowFn);
    await flushMicrotasks();
    expect(win.scrollY).toBe(500); // max reachable
    // Retry budget is ~800ms / 16ms ≈ 50 frames; sanity-check we did
    // finite work and didn't hang.
    expect(win.scrollToCalls.length).toBeLessThan(200);
    expect(win.scrollToCalls.length).toBeGreaterThanOrEqual(1);
  });

  it("does nothing for non-finite or negative targets", async () => {
    const win = createFakeWindow({ scrollHeight: 4000 });
    restoreScrollWithRetry(Number.NaN, win as unknown as Window, nowFn);
    restoreScrollWithRetry(-10, win as unknown as Window, nowFn);
    await flushMicrotasks();
    expect(win.scrollToCalls).toEqual([]);
    expect(win.scrollY).toBe(0);
  });
});
