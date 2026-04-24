/**
 * Focused tests for the restoration escape hatch added in Fix 9. The
 * rest of the hook's behaviour (click-to-load, sentinel observer) is
 * covered by higher-level landing tests.
 */
import { describe, expect, it } from "vitest";
import { createRoot, createSignal } from "solid-js";

import { useInfiniteScrollPagination } from "./useInfiniteScrollPagination";

describe("restoreVisibleCount", () => {
  it("lifts visibleCount to the requested value and enables infinite scroll", () => {
    createRoot((dispose) => {
      const [items] = createSignal(Array.from({ length: 30 }, (_, i) => i));
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 5,
        loading: () => false,
      });

      pagination.restoreVisibleCount(20);
      expect(pagination.visibleCount()).toBe(20);
      expect(pagination.infiniteScrollEnabled()).toBe(true);
      expect(pagination.visibleItems().length).toBe(20);

      dispose();
    });
  });

  it("clamps to the item list length", () => {
    createRoot((dispose) => {
      const [items] = createSignal(Array.from({ length: 10 }, (_, i) => i));
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 5,
        loading: () => false,
      });

      pagination.restoreVisibleCount(999);
      expect(pagination.visibleCount()).toBe(10);
      dispose();
    });
  });

  it("floors to items-per-page when the saved count is smaller", () => {
    createRoot((dispose) => {
      const [items] = createSignal(Array.from({ length: 30 }, (_, i) => i));
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 8,
        loading: () => false,
      });

      pagination.restoreVisibleCount(3);
      expect(pagination.visibleCount()).toBe(8);
      // Below perPage → don't switch on infinite scroll.
      expect(pagination.infiniteScrollEnabled()).toBe(false);
      dispose();
    });
  });

  it("ignores negative or non-finite counts", () => {
    createRoot((dispose) => {
      const [items] = createSignal(Array.from({ length: 30 }, (_, i) => i));
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 10,
        loading: () => false,
      });

      const before = pagination.visibleCount();
      pagination.restoreVisibleCount(-5);
      pagination.restoreVisibleCount(Number.NaN);
      expect(pagination.visibleCount()).toBe(before);
      dispose();
    });
  });

  it("survives the async empty→populated transition that fires after restore", async () => {
    await createRoot(async (dispose) => {
      const [items, setItems] = createSignal<number[]>([]);
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 8,
        loading: () => false,
      });

      // Parent onMount would call restoreVisibleCount before the resource
      // resolves. Simulate that ordering.
      pagination.restoreVisibleCount(24);
      expect(pagination.visibleCount()).toBe(24);

      // Resource resolves — `props.events` flips from [] to 40 items.
      setItems(Array.from({ length: 40 }, (_, i) => i));
      await new Promise((r) => setTimeout(r, 0));
      expect(pagination.visibleCount()).toBe(24);
      expect(pagination.infiniteScrollEnabled()).toBe(true);

      dispose();
    });
  });

  it("holds the restored count through the cache→fresh-fetch transition", async () => {
    // Back-nav path: the resource hands us cached items synchronously, the
    // parent onMount restores the pre-nav visible count, and then ~100ms
    // later the fresh fetch resolves with a new array reference for what
    // is effectively the same list. Without one-shot suppression the
    // reset effect would clobber the restored count back to perPage.
    await createRoot(async (dispose) => {
      const cached = Array.from({ length: 50 }, (_, i) => ({ id: `c-${i}` }));
      const fresh = Array.from({ length: 50 }, (_, i) => ({ id: `c-${i}` }));
      const [items, setItems] = createSignal(cached);
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 12,
        loading: () => false,
      });

      pagination.restoreVisibleCount(21);
      expect(pagination.visibleCount()).toBe(21);

      setItems(fresh);
      await new Promise((r) => setTimeout(r, 0));
      expect(pagination.visibleCount()).toBe(21);
      expect(pagination.infiniteScrollEnabled()).toBe(true);

      dispose();
    });
  });

  it("still resets when items change between two populated lists", async () => {
    await createRoot(async (dispose) => {
      const [items, setItems] = createSignal(Array.from({ length: 30 }, (_, i) => i));
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 8,
        loading: () => false,
      });

      pagination.handleShowMore();
      pagination.handleShowMore();
      expect(pagination.visibleCount()).toBeGreaterThan(8);

      // Simulate a filter/sort change: different reference, both populated.
      setItems(Array.from({ length: 50 }, (_, i) => i + 100));
      await new Promise((r) => setTimeout(r, 0));
      expect(pagination.visibleCount()).toBe(8);
      expect(pagination.infiniteScrollEnabled()).toBe(false);

      dispose();
    });
  });

  // Regression (Codex P2): if the expected cache→fresh-fetch transition
  // never arrives (refresh fails, no new array produced), the
  // suppression flag used to leak and silently swallow the NEXT real
  // filter/tab change. A bounded timer now drops the suppression; this
  // test simulates the timeout firing via a monkey-patched setTimeout
  // handle so it runs synchronously without a real 5s wait.
  it("drops leaked suppression after the bounded timeout", async () => {
    const realSetTimeout = globalThis.setTimeout;
    const realClearTimeout = globalThis.clearTimeout;
    let captured: (() => void) | null = null;
    (globalThis as unknown as { setTimeout: typeof globalThis.setTimeout }).setTimeout = ((
      fn: () => void,
      _ms?: number,
    ) => {
      captured = fn;
      // Return a non-zero sentinel so `clearTimeout` compares cleanly.
      return 1 as unknown as ReturnType<typeof globalThis.setTimeout>;
    }) as typeof globalThis.setTimeout;
    (globalThis as unknown as { clearTimeout: typeof globalThis.clearTimeout }).clearTimeout = (() => {
      captured = null;
    }) as typeof globalThis.clearTimeout;

    try {
      await createRoot(async (dispose) => {
        const seed = Array.from({ length: 30 }, (_, i) => ({ id: `s-${i}` }));
        const [items, setItems] = createSignal(seed);
        const pagination = useInfiniteScrollPagination({
          items,
          itemsPerPage: () => 8,
          loading: () => false,
        });

        pagination.restoreVisibleCount(21);
        expect(pagination.visibleCount()).toBe(21);

        // Fire the guard timer manually — simulates 5s elapsing with
        // no fresh-fetch having arrived yet.
        expect(captured).not.toBeNull();
        captured!();

        // The user now changes a filter — items ref flips to a new list.
        // Pre-fix: suppression leaked → reset skipped. Post-fix: the
        // fired timer already cleared suppression → reset applies.
        setItems(Array.from({ length: 40 }, (_, i) => ({ id: `t-${i}` })));
        await Promise.resolve();
        expect(pagination.visibleCount()).toBe(8);
        expect(pagination.infiniteScrollEnabled()).toBe(false);

        dispose();
      });
    } finally {
      globalThis.setTimeout = realSetTimeout;
      globalThis.clearTimeout = realClearTimeout;
    }
  });
});

describe("filterKey", () => {
  // Regression (Codex P2 on PR #138): clearing a filter whose
  // filtered rows happen to be a strict prefix of the baseline feed
  // must NOT benefit from the prefix-append preservation. Without the
  // explicit filterKey gate, visibleCount leaked across filter
  // transitions.
  it("forces a reset when filterKey moves, even if items extended by prefix", async () => {
    await createRoot(async (dispose) => {
      const baseline = Array.from({ length: 40 }, (_, i) => ({ id: `e-${i}` }));
      const filtered = baseline.slice(0, 3);
      const [items, setItems] = createSignal(filtered);
      const [filterKey, setFilterKey] = createSignal("city:amsterdam");
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 8,
        loading: () => false,
        filterKey,
      });

      pagination.handleShowMore();
      pagination.handleShowMore();
      expect(pagination.infiniteScrollEnabled()).toBe(true);

      setFilterKey("city:");
      setItems(baseline);
      await Promise.resolve();

      expect(pagination.visibleCount()).toBe(8);
      expect(pagination.infiniteScrollEnabled()).toBe(false);

      dispose();
    });
  });

  // Complements the regression above: with filterKey unchanged, the
  // prefix-append preservation still works for server loadMore pages.
  it("preserves state when filterKey unchanged and items grow by prefix", async () => {
    await createRoot(async (dispose) => {
      const first = Array.from({ length: 20 }, (_, i) => ({ id: `e-${i}` }));
      const [items, setItems] = createSignal(first);
      const [filterKey] = createSignal("baseline");
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 8,
        loading: () => false,
        filterKey,
      });

      pagination.handleShowMore();
      pagination.handleShowMore();
      const before = pagination.visibleCount();
      expect(before).toBeGreaterThan(8);

      const appended = Array.from({ length: 10 }, (_, i) => ({ id: `e-new-${i}` }));
      setItems([...first, ...appended]);
      await Promise.resolve();

      expect(pagination.visibleCount()).toBe(before);
      expect(pagination.infiniteScrollEnabled()).toBe(true);

      dispose();
    });
  });
});

describe("prefix-append preserves pagination state", () => {
  it("keeps visibleCount + infinite-scroll when items grow by strict prefix", async () => {
    // Landing-page loadMore contract: the accumulator rebuilds the
    // items array (`[...prev, ...new]`) so the reference flips, but
    // every row already on screen is the same object instance. Without
    // the prefix check the reset effect would clobber visibleCount
    // back to perPage the instant loadMore() resolved, undoing the
    // user's scroll.
    await createRoot(async (dispose) => {
      const first = Array.from({ length: 20 }, (_, i) => ({ id: `e-${i}` }));
      const [items, setItems] = createSignal(first);
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 8,
        loading: () => false,
      });

      pagination.handleShowMore();
      pagination.handleShowMore();
      const beforeCount = pagination.visibleCount();
      expect(beforeCount).toBeGreaterThan(8);
      expect(pagination.infiniteScrollEnabled()).toBe(true);

      // loadMore resolves: original 20 rows reused by reference, 10 new rows appended.
      const more = Array.from({ length: 10 }, (_, i) => ({ id: `e-new-${i}` }));
      setItems([...first, ...more]);
      await Promise.resolve();

      expect(pagination.visibleCount()).toBe(beforeCount);
      expect(pagination.infiniteScrollEnabled()).toBe(true);

      dispose();
    });
  });
});

describe("onLoadMore", () => {
  it("fires only when loadNextPage brings the view within one page of the end", () => {
    createRoot((dispose) => {
      const [items] = createSignal(Array.from({ length: 40 }, (_, i) => i));
      const seen: number[] = [];
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 8,
        loading: () => false,
        onLoadMore: () => {
          seen.push(pagination.visibleCount());
        },
      });

      // perPage=8, items=40. After 1st/2nd showMore: 16, 24 — still > one
      // page from the end, no callback. Third hits 32: length-32=8 <= 8 →
      // fires. Fourth hits 40: length-40=0 <= 8 → fires again.
      pagination.handleShowMore();
      pagination.handleShowMore();
      expect(seen.length).toBe(0);
      pagination.handleShowMore();
      expect(seen).toEqual([32]);
      pagination.handleShowMore();
      expect(seen).toEqual([32, 40]);

      dispose();
    });
  });

  it("is optional — omitted callback is a no-op", () => {
    createRoot((dispose) => {
      const [items] = createSignal(Array.from({ length: 10 }, (_, i) => i));
      const pagination = useInfiniteScrollPagination({
        items,
        itemsPerPage: () => 5,
        loading: () => false,
      });
      expect(() => pagination.handleShowMore()).not.toThrow();
      dispose();
    });
  });
});
