/**
 * Persist + restore landing-list pagination state across back navigation.
 *
 * Problem (Fix 9): on the landing page the user clicks "Show More" twice,
 * scrolls down, clicks into an event, then "Back to events". The SPA
 * router re-mounts Landing; `useInfiniteScrollPagination` re-initialises
 * `visibleCount = perPage` (first page only), and Solid's default scroll
 * behaviour snaps to Y=0. Both pieces of state are lost.
 *
 * This hook:
 *   1. Snapshots `visibleCount` + `window.scrollY` to sessionStorage
 *      right before the user leaves to an event detail page.
 *   2. On mount of the next visit to the same route, reads the snapshot
 *      and returns the `initialVisibleCount` so the pagination hook can
 *      render the same number of rows it had before — THEN restores the
 *      scroll position across a retry window so the Y coordinate lands
 *      on a node that actually exists.
 *
 * Two things race against a single scrollTo call on re-mount:
 *   a) Solid Router's default scroll reset runs AFTER Landing's onMount
 *      and resets window.scrollY to 0.
 *   b) Masonry item spans + CSS aspect-ratio image placeholders grow the
 *      document asynchronously. On the first frame after mount, the doc
 *      is still short, so a single scrollTo(2323) gets silently clamped
 *      to the current max-scroll — landing the viewport near the old
 *      "Show More" button instead of where the user actually was.
 *
 * We survive both by re-asserting the target over a short retry window
 * of rAFs. Once we've landed AND the doc is tall enough, we stop.
 *
 * TTL: 30 minutes. After that the snapshot is stale — the list has
 * probably moved; start fresh.
 *
 * Storage: sessionStorage. Survives tab reloads within the session but
 * not across browser close. No server-side state, no device sync.
 */
import { onMount } from "solid-js";
import { useBeforeLeave, useLocation } from "@solidjs/router";

const STORAGE_PREFIX = "lp:list-scroll:";
const TTL_MS = 30 * 60 * 1000;
/** Upper bound on the scroll-restore retry window. Long enough to survive
 * router scroll resets and masonry layout settling; short enough that it
 * never fights a user who starts scrolling right after back-nav. */
const SCROLL_RESTORE_TIMEOUT_MS = 800;
/** Pixel tolerance when deciding whether we've "landed" at the target. */
const SCROLL_TOLERANCE_PX = 2;

interface Snapshot {
  readonly visibleCount: number;
  readonly scrollY: number;
  readonly savedAt: number;
}

export interface ListScrollRestorationOptions {
  /** Unique key per list (`"landing"` on the home page). Used as the
   * sessionStorage entry. Keep it short — these persist across page
   * reloads within a session. */
  readonly key: string;
  /** Predicate that returns true when navigation target is one we should
   * remember the scroll for (an event detail click). Navigating to any
   * other route clears the snapshot so later back navigations don't
   * restore stale positions. */
  readonly shouldPreserve: (nextPath: string) => boolean;
  /** Current visible count — read when the user leaves so we know how
   * many rows were expanded. */
  readonly getVisibleCount: () => number;
  /** Called once on mount if a non-stale snapshot exists. Implement by
   * calling the pagination hook's "load to N rows" method. */
  readonly onRestoreVisibleCount: (visibleCount: number) => void;
}

export function useListScrollRestoration(
  options: ListScrollRestorationOptions,
): void {
  const location = useLocation();
  const storageKey = `${STORAGE_PREFIX}${options.key}`;

  onMount(() => {
    if (typeof window === "undefined") return;
    const snapshot = readSnapshot(storageKey);
    if (!snapshot) return;
    options.onRestoreVisibleCount(snapshot.visibleCount);
    restoreScrollWithRetry(snapshot.scrollY);
  });

  useBeforeLeave((event) => {
    if (typeof window === "undefined") return;
    const nextPath = describeNavigationTarget(event.to);
    if (nextPath !== null && options.shouldPreserve(nextPath)) {
      writeSnapshot(storageKey, {
        visibleCount: options.getVisibleCount(),
        scrollY: window.scrollY,
        savedAt: Date.now(),
      });
    } else {
      clearSnapshot(storageKey);
    }
    // Silence unused `location` warning — exposing it lets callers scope
    // the snapshot to a route + query string if they ever need to (e.g.
    // different tabs on the same landing page).
    void location.pathname;
  });
}

/** Re-assert `scrollTo(targetY)` across rAFs until either the viewport
 * lands at the target (confirmed on the next frame so we override any
 * router-side reset) or the retry budget is exhausted. Exposed for
 * testing. */
export function restoreScrollWithRetry(
  targetY: number,
  win: Window = window,
  now: () => number = () => performance.now(),
): void {
  if (!Number.isFinite(targetY) || targetY < 0) return;
  const startedAt = now();
  let landedFrames = 0;
  const tryScroll = () => {
    if (now() - startedAt > SCROLL_RESTORE_TIMEOUT_MS) return;
    const docEl = win.document.documentElement;
    const maxScroll = Math.max(0, docEl.scrollHeight - win.innerHeight);
    const reachable = Math.min(targetY, maxScroll);
    if (Math.abs(win.scrollY - reachable) > SCROLL_TOLERANCE_PX) {
      win.scrollTo({ top: reachable, behavior: "auto" });
    }
    const reachedTarget =
      maxScroll >= targetY - SCROLL_TOLERANCE_PX &&
      Math.abs(win.scrollY - targetY) <= SCROLL_TOLERANCE_PX;
    if (reachedTarget) {
      // Require one confirmation frame so a late scroll reset (router's
      // (0, 0)) fired AFTER our first scroll still gets overridden.
      landedFrames += 1;
      if (landedFrames >= 2) return;
    } else {
      landedFrames = 0;
    }
    win.requestAnimationFrame(tryScroll);
  };
  win.requestAnimationFrame(tryScroll);
}

/** Normalize `@solidjs/router`'s `BeforeLeaveEventArgs["to"]`. It may be
 * a string path, a URL-like object, or a history delta (number). Return
 * `null` when the target is opaque (a history-delta back/forward), since
 * we can't tell where the user is going. */
function describeNavigationTarget(
  to: string | number | { pathname?: string },
): string | null {
  if (typeof to === "string") return to;
  if (typeof to === "number") return null;
  if (to && typeof to.pathname === "string") return to.pathname;
  return null;
}

function readSnapshot(key: string): Snapshot | null {
  try {
    const raw = window.sessionStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<Snapshot>;
    if (
      typeof parsed.visibleCount !== "number" ||
      typeof parsed.scrollY !== "number" ||
      typeof parsed.savedAt !== "number"
    ) {
      return null;
    }
    if (Date.now() - parsed.savedAt > TTL_MS) {
      window.sessionStorage.removeItem(key);
      return null;
    }
    return parsed as Snapshot;
  } catch {
    return null;
  }
}

function writeSnapshot(key: string, snapshot: Snapshot): void {
  try {
    window.sessionStorage.setItem(key, JSON.stringify(snapshot));
  } catch {
    /* quota / disabled — silently drop */
  }
}

function clearSnapshot(key: string): void {
  try {
    window.sessionStorage.removeItem(key);
  } catch {
    /* disabled — silently drop */
  }
}
