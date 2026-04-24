/**
 * Predicate for "the city chip filter wants more pages" — triggers
 * auto-pagination whenever the currently-loaded filtered feed is
 * shorter than the chip's authoritative count (or, when that count
 * is unknown, while it is still empty). Either condition is bounded
 * by `hasMore` and the error latch, so the loop terminates.
 *
 * Without auto-fill here, a city whose events only sit past the first
 * loaded page would render the EmptyState — or worse, a partial set
 * of 1–2 cards below `itemsPerPage` — with no sentinel / Show More
 * control, and the user would be stuck until they cleared the chip.
 */
export interface ShouldAutoLoadMoreArgs {
  searchActive: boolean;
  cityContextSlug: string | null;
  /** True only for the unfiltered "All" tab. Other tabs (likes,
   *  weekend, past, event-type) narrow `visibleEvents` further than
   *  the city chip's count covers, so `visibleEventsCount` can never
   *  converge on `expectedCityCount` and the effect would spin until
   *  `hasMore` was exhausted. Keep the auto-fill scoped to the
   *  tab-free view. */
  activeTabIsAll: boolean;
  visibleEventsCount: number;
  /** Authoritative count for the selected chip, as returned by the
   *  server city-counts endpoint. `null` when unknown — the
   *  predicate falls back to the narrower "only while empty"
   *  termination condition. */
  expectedCityCount: number | null;
  isLoading: boolean;
  isLoadingMore: boolean;
  hasMore: boolean;
  /** True once a prior cursor fetch failed. Gates the auto-retry so a
   *  persistently-failing endpoint doesn't spin the effect into a
   *  hot loop on every `isLoadingMore` transition. Cleared when the
   *  next user-initiated loadMore or a first-page refetch succeeds. */
  loadMoreFailed: boolean;
}

export function shouldAutoLoadMoreForCity(args: ShouldAutoLoadMoreArgs): boolean {
  if (args.searchActive) return false;
  if (!args.cityContextSlug) return false;
  if (!args.activeTabIsAll) return false;
  if (args.isLoading || args.isLoadingMore) return false;
  if (!args.hasMore) return false;
  if (args.loadMoreFailed) return false;
  if (args.expectedCityCount !== null) {
    return args.visibleEventsCount < args.expectedCityCount;
  }
  return args.visibleEventsCount === 0;
}
