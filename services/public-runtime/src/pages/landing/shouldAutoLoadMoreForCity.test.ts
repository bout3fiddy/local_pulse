import { describe, expect, it } from 'vitest';
import { shouldAutoLoadMoreForCity } from './shouldAutoLoadMoreForCity';

const BASE = {
  searchActive: false,
  cityContextSlug: 'rotterdam',
  activeTabIsAll: true,
  visibleEventsCount: 0,
  expectedCityCount: null as number | null,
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

  it('is suppressed when visible events already exist and expectedCityCount is unknown', () => {
    expect(shouldAutoLoadMoreForCity({ ...BASE, visibleEventsCount: 3 })).toBe(false);
  });

  // Regression (Codex P2 on PR #138): on tabs other than "All"
  // (likes, weekend, past, event-type), visibleEvents is further
  // narrowed and can't converge on a city-wide chip count, so the
  // effect would loop until hasMore was exhausted.
  it('is suppressed when the active tab narrows beyond the city', () => {
    expect(
      shouldAutoLoadMoreForCity({
        ...BASE,
        activeTabIsAll: false,
        visibleEventsCount: 1,
        expectedCityCount: 20,
      }),
    ).toBe(false);
  });

  // Regression (Codex P1 on PR #138): without a chip-aware threshold
  // the effect stopped as soon as any match appeared, stranding the
  // user with 1–2 cards below `itemsPerPage` (no sentinel, no Show
  // More) even though the chip advertised many more.
  it('keeps firing while visible is below the expected chip count', () => {
    expect(
      shouldAutoLoadMoreForCity({
        ...BASE,
        visibleEventsCount: 2,
        expectedCityCount: 20,
      }),
    ).toBe(true);
  });

  it('stops once visible reaches the expected chip count', () => {
    expect(
      shouldAutoLoadMoreForCity({
        ...BASE,
        visibleEventsCount: 20,
        expectedCityCount: 20,
      }),
    ).toBe(false);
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
