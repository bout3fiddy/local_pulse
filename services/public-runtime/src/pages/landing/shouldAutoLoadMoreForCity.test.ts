import { describe, expect, it } from 'vitest';
import { shouldAutoLoadMoreForCity } from './shouldAutoLoadMoreForCity';

const BASE = {
  searchActive: false,
  cityContextSlug: 'rotterdam',
  visibleEventsCount: 0,
  isLoading: false,
  isLoadingMore: false,
  hasMore: true,
  loadMoreFailed: false,
};

describe('shouldAutoLoadMoreForCity', () => {
  it('fires when a city chip filters to empty and the server has more', () => {
    expect(shouldAutoLoadMoreForCity(BASE)).toBe(true);
  });

  it('is suppressed while search is active', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, searchActive: true })).toBe(false);
  });

  it('is suppressed when no city chip is selected', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, cityContextSlug: null })).toBe(false);
  });

  it('is suppressed when visible events already exist', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, visibleEventsCount: 3 })).toBe(false);
  });

  it('is suppressed while initial page is loading', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, isLoading: true })).toBe(false);
  });

  it('is suppressed while a loadMore is in flight', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, isLoadingMore: true })).toBe(false);
  });

  it('is suppressed when the server has no more pages', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, hasMore: false })).toBe(false);
  });

  // Regression (Codex P1 on PR #138): without a failure-latch gate,
  // the auto-fill effect re-fires on every `isLoadingMore` transition
  // (true → false) and hammers the endpoint indefinitely when cursor
  // fetches are rejecting.
  it('is suppressed once a cursor fetch has failed', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, loadMoreFailed: true })).toBe(false);
  });
});
