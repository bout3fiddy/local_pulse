import { type Accessor, createEffect, createMemo, createSignal } from 'solid-js';
import type { EventSummary } from '@localpulse/api-contracts';

/** The minimal `useLandingSearch` surface this hook actually reads. */
interface LandingSearchView {
  readonly searchActive: Accessor<boolean>;
  readonly searchLoading: Accessor<boolean>;
  readonly searchError: Accessor<string | null>;
}

interface LandingEmptyStateArgs {
  readonly search: LandingSearchView;
  readonly visibleEvents: Accessor<readonly EventSummary[]>;
  readonly isLoading: Accessor<boolean>;
  readonly baselineErrorMessage: Accessor<string | null>;
}

interface LandingEmptyState {
  readonly showEmptyState: Accessor<boolean>;
}

/**
 * Derive the "show empty-state placeholder" flag from the search,
 * baseline, and visible-events signals.
 *
 * Browse mode: empty only when the baseline finished loading without
 * error and produced zero rows.
 *
 * Search mode: never empty while an error or results are present; on a
 * loading re-search we only show empty if the previous search was also
 * empty — that guard prevents the skeleton grid from flashing between
 * two queries that both returned nothing.
 */
export function useLandingEmptyState(args: LandingEmptyStateArgs): LandingEmptyState {
  const [searchWasEmpty, setSearchWasEmpty] = createSignal(false);

  createEffect(() => {
    if (!args.search.searchActive()) {
      setSearchWasEmpty(false);
      return;
    }
    if (args.search.searchLoading() || args.search.searchError()) return;
    setSearchWasEmpty(args.visibleEvents().length === 0);
  });

  const showEmptyState = createMemo(() => {
    const hasResults = args.visibleEvents().length > 0;

    if (!args.search.searchActive()) {
      return !args.isLoading() && !args.baselineErrorMessage() && !hasResults;
    }

    if (args.search.searchError() || hasResults) return false;
    return !args.search.searchLoading() || searchWasEmpty();
  });

  return { showEmptyState };
}
