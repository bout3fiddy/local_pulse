import { type Accessor, createEffect, type Setter } from 'solid-js';
import { PAST_EVENTS_TAB, WEEKEND_TAB, type FilterTab } from '@/components/EventFilterTabs';
import type { EventSummary } from '@localpulse/api-contracts';
import { isSearchTimeIntent } from './searchCriteria';
import type { useLandingSearch } from './useLandingSearch';

type LandingSearchApi = ReturnType<typeof useLandingSearch>;

interface LandingUrlSyncArgs {
  readonly search: LandingSearchApi;
  readonly activeTab: Accessor<FilterTab>;
  readonly setActiveTab: Setter<FilterTab>;
  readonly events: Accessor<readonly EventSummary[]>;
  readonly isLoading: Accessor<boolean>;
  readonly user: Accessor<unknown>;
}

const MANAGED_KEYS = ['q', 'tab', 'time', 'city'] as const;

const isSpecialTab = (tab: string): boolean =>
  tab === PAST_EVENTS_TAB || tab === WEEKEND_TAB || tab.startsWith('city:');

const scrubManagedParams = (keys: readonly string[]): void => {
  const params = new URLSearchParams(window.location.search);
  for (const key of keys) params.delete(key);
  const qs = params.toString();
  const url = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
  window.history.replaceState(window.history.state, '', url);
};

/**
 * Restore `q` / `tab` / `time` / `city` from the URL on mount and keep
 * the URL in sync with the active search/filter state. Unmanaged query
 * params (UTM tags, etc.) are preserved — only the four managed keys
 * are touched.
 *
 * The `likes` tab needs the user to be signed in, so its restore defers
 * to an auth-aware effect. Non-special event-type tabs are validated
 * against the loaded feed before being applied; unknown values are
 * scrubbed from the URL once the feed finishes loading.
 */
export function useLandingUrlSync(args: LandingUrlSyncArgs): void {
  const isBrowser = typeof window !== 'undefined';
  if (!isBrowser) return;

  const urlParams = new URLSearchParams(window.location.search);
  const q = urlParams.get('q');
  const tab = urlParams.get('tab') as FilterTab | null;
  const time = urlParams.get('time');
  const city = urlParams.get('city');

  if (q) args.search.handleSearchInput(q);
  if (isSearchTimeIntent(time)) args.search.handleSearchTimeIntentChange(time);
  if (city) args.search.handleSearchCityChange(city);

  if (tab && tab !== 'all' && tab !== 'likes') {
    let settled = false;
    createEffect(() => {
      if (settled) return;
      const loaded = args.events();
      if (!loaded.length) return;
      const knownEventTypes = new Set(
        loaded.map((e) => e.event_type).filter((v): v is string => Boolean(v)),
      );
      if (isSpecialTab(tab) || knownEventTypes.has(tab)) {
        settled = true;
        args.setActiveTab(tab);
      } else if (!args.isLoading()) {
        settled = true;
        scrubManagedParams(['tab']);
      }
    });
  }

  if (tab === 'likes') {
    createEffect(() => {
      if (args.user()) args.setActiveTab('likes');
    });
  }

  if (q || time || city) args.search.handleSearchSubmit();

  // Keep URL in sync with active search/filter state. Unmanaged params
  // are preserved; managed keys are deleted and re-written from the
  // current state each time the effect fires.
  createEffect(() => {
    const params = new URLSearchParams(window.location.search);
    for (const key of MANAGED_KEYS) params.delete(key);

    const submittedQuery = args.search.searchSubmittedQuery();
    const currentTab = args.activeTab();
    const currentTime = args.search.searchTimeIntent();
    const currentCity = args.search.searchCity();

    if (submittedQuery) params.set('q', submittedQuery);
    if (currentTab && currentTab !== 'all') params.set('tab', currentTab);
    if (currentTime) params.set('time', currentTime);
    if (currentCity) params.set('city', currentCity);

    const qs = params.toString();
    const url = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    window.history.replaceState(window.history.state, '', url);
  });
}
