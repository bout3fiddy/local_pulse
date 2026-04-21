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
});
