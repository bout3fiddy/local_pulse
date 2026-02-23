import { describe, expect, it, vi } from 'vitest';
import {
  calculateMasonrySpan,
  clampPaginationPage,
  createPosterPaginationScrollMemory,
  getPaginatedItems,
  getPosterGridItemsPerPageForViewport,
  getPosterGridRowsPerPage,
  restoreScrollY,
} from './posterGridUtils';

describe('posterGridUtils', () => {
  it('calculates row counts by viewport/orientation', () => {
    expect(getPosterGridRowsPerPage(390, false)).toBe(10);
    expect(getPosterGridRowsPerPage(700, true)).toBe(3);
    expect(getPosterGridRowsPerPage(1200, false)).toBe(3);
  });

  it('calculates items per page from viewport and orientation', () => {
    expect(getPosterGridItemsPerPageForViewport(390, false)).toBe(20);
    expect(getPosterGridItemsPerPageForViewport(700, true)).toBe(9);
    expect(getPosterGridItemsPerPageForViewport(1200, false)).toBe(12);
  });

  it('clamps pagination pages and slices items safely', () => {
    expect(clampPaginationPage(0, 5)).toBe(1);
    expect(clampPaginationPage(6, 5)).toBe(5);
    expect(getPaginatedItems([1, 2, 3, 4, 5], 2, 2)).toEqual([3, 4]);
    expect(getPaginatedItems([1, 2, 3], 1, 0)).toEqual([1, 2, 3]);
  });

  it('stores and restores per-page scroll positions', () => {
    const memory = createPosterPaginationScrollMemory();

    memory.prepareRestore(1, 2, 900);
    expect(memory.consumeRestore(1)).toBeNull();
    expect(memory.consumeRestore(2)).toEqual({ page: 2, scrollY: 900 });

    memory.prepareRestore(2, 1, 250);
    expect(memory.consumeRestore(1)).toEqual({ page: 1, scrollY: 900 });
    expect(memory.consumeRestore(1)).toBeNull();
  });

  it('calculates masonry spans with a minimum of one row', () => {
    expect(calculateMasonrySpan(0, { rowHeight: 8, rowGap: 16 })).toBe(1);
    expect(calculateMasonrySpan(48, { rowHeight: 8, rowGap: 16 })).toBe(3);
    expect(calculateMasonrySpan(64, { rowHeight: 8, rowGap: 16 })).toBe(4);
  });

  it('restores scroll position without changing caller scroll-behavior styles', () => {
    const scrollSpy = vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined);
    document.documentElement.style.scrollBehavior = 'smooth';
    document.body.style.scrollBehavior = 'smooth';

    restoreScrollY(420);

    expect(scrollSpy).toHaveBeenCalledWith({ top: 420, left: 0, behavior: 'auto' });
    expect(document.documentElement.style.scrollBehavior).toBe('smooth');
    expect(document.body.style.scrollBehavior).toBe('smooth');
    scrollSpy.mockRestore();
  });
});
