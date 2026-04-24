/**
 * Predicate for "the city chip filtered the loaded feed to empty and
 * the server still has more pages" — the trigger for auto-paginating
 * until matching events appear or the feed runs dry. Extracted so the
 * condition is unit-testable away from Solid reactivity.
 *
 * Without this, selecting a chip for a city whose events all sit past
 * the first loaded page renders the EmptyState, which doesn't carry a
 * sentinel — the user cannot scroll their way out.
 */
export interface ShouldAutoLoadMoreArgs {
  searchActive: boolean;
  cityContextSlug: string | null;
  visibleEventsCount: number;
  isLoading: boolean;
  isLoadingMore: boolean;
  hasMore: boolean;
}

export function shouldAutoLoadMoreForCity(args: ShouldAutoLoadMoreArgs): boolean {
  if (args.searchActive) return false;
  if (!args.cityContextSlug) return false;
  if (args.visibleEventsCount > 0) return false;
  if (args.isLoading || args.isLoadingMore) return false;
  if (!args.hasMore) return false;
  return true;
}
