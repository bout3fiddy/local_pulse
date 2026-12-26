import {
  For,
  Show,
  createEffect,
  createMemo,
  createResource,
  createSignal,
  onCleanup,
  type Resource,
} from 'solid-js';
import { A, useLocation, useNavigate, useSearchParams } from '@solidjs/router';
import type { EventSummary } from '@localpulse/api-contracts';
import { Header, Footer } from '@/components/layout';
import { fetchCatalog, type CatalogCity, type CatalogResponse } from '@/lib/api/catalog';
import { fetchEventsOnDay } from '@/lib/api/events';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useMobile } from '@/design-system';
import InkTide from '@/components/ui/InkTide';
import InkVignette from '@/components/ui/InkVignette';
import ActiveCitiesInk from './ActiveCitiesInk';
import ChevronDownIcon from './ChevronDownIcon';
import TonightPosters from './TonightPosters';
import UtrechtHero from './UtrechtHero';
import {
  addDaysToKey,
  formatCount,
  formatCountryWithArticle,
  formatNumber,
  formatShortDayHeading,
  formatWeekRangeLabel,
  getEventPrimaryIsoForDay,
  getEventStartMinutes,
  getZonedDayKey,
  groupCitiesByCountry,
} from './catalogTimeUtils';

// What the last visit showed. Coming back renders it straight away at full height, which is
// what lets the browser restore the scroll position; fresh numbers follow.
let lastCatalog: CatalogResponse | undefined;
let lastTonight: { day: string; events: EventSummary[] } | undefined;

export default function CatalogHome() {
  usePageTitle(() => 'Events by city');
  const navigate = useNavigate();
  const [searchParams] = useSearchParams<{ country?: string }>();
  const location = useLocation();
  const isMobile = useMobile();
  const [titlePassed, setTitlePassed] = createSignal(false);

  const todayKey = createMemo(() => getZonedDayKey(new Date()) ?? '2026-12-26');
  const tomorrowKey = createMemo(() => addDaysToKey(todayKey(), 1));
  // `next_week_count` is a rolling week that starts today, not the calendar week.
  const nextSevenDaysEndKey = createMemo(() => addDaysToKey(todayKey(), 6));

  // An anchor can only be reached once everything above it has rendered, so those visits
  // wait for the data. Otherwise the hero should not be held back by the catalog.
  const waitsForData = Boolean(location.hash);

  const [catalog, { refetch: refetchCatalog }] = createResource(
    async () => (lastCatalog = await fetchCatalog()),
    lastCatalog && { initialValue: lastCatalog },
  );
  // Reading a failed resource throws and would replace the page with the app-level error
  // screen; reading a pending one suspends the route. Every read goes through these guards.
  const readable = (resource: Resource<unknown>) =>
    !resource.error && (waitsForData || resource.state === 'ready' || resource.state === 'refreshing');
  const catalogData = () => (readable(catalog) ? catalog() : undefined);

  const [tonightEventsResource] = createResource(
    todayKey,
    async (day) => {
      try {
        const events = await fetchEventsOnDay(day);
        lastTonight = { day, events };
        return events;
      } catch {
        return [] as EventSummary[];
      }
    },
    lastTonight?.day === todayKey() ? { initialValue: lastTonight.events } : {},
  );

  // Jump to city state
  const [jumpQuery, setJumpQuery] = createSignal('');
  const [jumpOpen, setJumpOpen] = createSignal(false);
  const [jumpIndex, setJumpIndex] = createSignal(0);
  let jumpContainerRef: HTMLDivElement | undefined;

  createEffect(() => {
    if (!jumpOpen()) return;
    const onPointerDown = (e: MouseEvent) => {
      if (jumpContainerRef && !jumpContainerRef.contains(e.target as Node)) {
        setJumpOpen(false);
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    onCleanup(() => document.removeEventListener('mousedown', onPointerDown));
  });

  // Directory state
  const [directoryOrder, setDirectoryOrder] = createSignal<'country' | 'az'>('country');
  const [expandedCountries, setExpandedCountries] = createSignal<Record<string, boolean>>({});
  const [hasInitializedExpanded, setHasInitializedExpanded] = createSignal(false);

  // Later tonight country filter
  const [selectedTonightCountry, setSelectedTonightCountry] = createSignal<string | null>(null);
  const [tonightMenuOpen, setTonightMenuOpen] = createSignal(false);
  let tonightPickerRef: HTMLDivElement | undefined;

  createEffect(() => {
    if (!tonightMenuOpen()) return;
    const onPointerDown = (e: MouseEvent) => {
      if (tonightPickerRef && !tonightPickerRef.contains(e.target as Node)) {
        setTonightMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setTonightMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    onCleanup(() => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    });
  });

  const cities = createMemo(() => catalogData()?.cities ?? []);

  const topActiveCities = createMemo(() =>
    cities()
      .filter((city) => city.today_count > 0)
      .sort((a, b) => b.upcoming_count - a.upcoming_count || a.city.localeCompare(b.city))
      .slice(0, 6),
  );

  const countryGroups = createMemo(() => groupCitiesByCountry(cities()));

  const citiesAlpha = createMemo(() =>
    [...cities()].sort((a, b) => a.city.localeCompare(b.city)),
  );

  // Default expand the ?country= param or the country with the most upcoming events
  createEffect(() => {
    const groups = countryGroups();
    if (groups.length === 0 || hasInitializedExpanded()) return;
    const paramCountry = searchParams.country?.trim();
    const matched = paramCountry
      ? groups.find((g) => g.country.toLowerCase() === paramCountry.toLowerCase())
      : undefined;
    const topGroup =
      matched ??
      [...groups].sort((a, b) => b.upcomingCount - a.upcomingCount)[0];
    if (topGroup) {
      setExpandedCountries({ [topGroup.country]: true });
    }
    setHasInitializedExpanded(true);
  });

  const activeTonightCountry = createMemo(() => {
    const chosen = selectedTonightCountry();
    const groups = countryGroups();
    if (chosen && groups.some((g) => g.country === chosen)) return chosen;
    const byToday = [...groups].sort(
      (a, b) => b.todayCount - a.todayCount || b.upcomingCount - a.upcomingCount,
    );
    return byToday[0]?.country ?? '';
  });

  const jumpMatches = createMemo(() => {
    const q = jumpQuery().trim().toLowerCase();
    const all = cities();
    if (!q) return topActiveCities();
    return all
      .filter(
        (c) =>
          c.city.toLowerCase().includes(q) ||
          c.country.toLowerCase().includes(q) ||
          c.slug.toLowerCase().includes(q),
      )
      .sort((a, b) => {
        const aStarts = a.city.toLowerCase().startsWith(q) ? 0 : 1;
        const bStarts = b.city.toLowerCase().startsWith(q) ? 0 : 1;
        if (aStarts !== bStarts) return aStarts - bStarts;
        return b.upcoming_count - a.upcoming_count;
      })
      .slice(0, 8);
  });

  const navigateToCity = (city: CatalogCity) => {
    setJumpOpen(false);
    setJumpQuery('');
    navigate(`/cities/${city.slug}`);
  };

  const handleJumpKeyDown = (e: KeyboardEvent) => {
    const matches = jumpMatches();
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setJumpOpen(true);
      setJumpIndex((i) => Math.min(matches.length - 1, i + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setJumpIndex((i) => Math.max(0, i - 1));
    } else if (e.key === 'Enter') {
      const target = matches[jumpIndex()] ?? matches[0];
      if (target) {
        e.preventDefault();
        navigateToCity(target);
      }
    } else if (e.key === 'Escape') {
      setJumpOpen(false);
    }
  };

  const toggleCountry = (country: string) => {
    setExpandedCountries((prev) => ({ ...prev, [country]: !prev[country] }));
  };

  // Tonight filtering by country & start time (prefer >= 21:00, fallback >= 18:00)
  const tonightCountryGroup = createMemo(() =>
    countryGroups().find((g) => g.country === activeTonightCountry()) ?? null,
  );

  const tonightCityNameSet = createMemo(() => {
    const group = tonightCountryGroup();
    if (!group) return new Set<string>();
    return new Set(group.cities.map((c) => c.city.toLowerCase()));
  });

  const tonightEventsForCountry = createMemo(() => {
    const all = (readable(tonightEventsResource) && tonightEventsResource()) || [];
    const allowedCities = tonightCityNameSet();
    const scoped =
      allowedCities.size > 0
        ? all.filter((ev) => ev.venue_city && allowedCities.has(ev.venue_city.toLowerCase()))
        : all;

    // A repeating event's main date can be another day, so read today's own start time.
    const startMinutes = (ev: EventSummary) =>
      getEventStartMinutes(getEventPrimaryIsoForDay(ev, todayKey()));

    const sorted = [...scoped].sort((a, b) => {
      const minA = startMinutes(a) ?? 0;
      const minB = startMinutes(b) ?? 0;
      return minA - minB || a.title.localeCompare(b.title);
    });

    const late = sorted.filter((ev) => {
      const m = startMinutes(ev);
      return m !== null && m >= 21 * 60;
    });
    if (late.length > 0) {
      return { fromLabel: '21:00', events: late };
    }

    const evening = sorted.filter((ev) => {
      const m = startMinutes(ev);
      return m !== null && m >= 18 * 60;
    });
    if (evening.length > 0) {
      return { fromLabel: '18:00', events: evening };
    }

    return { fromLabel: '18:00', events: sorted };
  });

  const visibleTonightEvents = createMemo(() =>
    tonightEventsForCountry().events.slice(0, isMobile() ? 6 : 9),
  );

  const todayByCity = createMemo(() => {
    const group = tonightCountryGroup();
    if (!group) return [];
    return [...group.cities]
      .filter((c) => c.today_count > 0)
      .sort((a, b) => b.today_count - a.today_count || a.city.localeCompare(b.city))
      .slice(0, 5);
  });

  const footerCity = createMemo(() => {
    const all = cities();
    return (
      all.find((c) => c.slug === 'utrecht') ??
      topActiveCities()[0] ?? { city: 'Utrecht', slug: 'utrecht' }
    );
  });

  const jumpToDirectoryCountry = (country: string) => {
    setDirectoryOrder('country');
    setExpandedCountries((prev) => ({ ...prev, [country]: true }));
    document.getElementById('directory')?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div class="catalog-page">
      <Header emergent revealed={titlePassed()} />
      <UtrechtHero onTitlePassed={setTitlePassed} />

      <main class="catalog-main">
        <header class="catalog-home-headline">
          <h1 class="catalog-page-title">Events by city</h1>
          <Show
            when={catalogData()}
            fallback={
              <Show when={!catalog.error}>
                <p class="catalog-home-subtitle">Checking what’s on</p>
              </Show>
            }
          >
            {(data) => (
              <p class="catalog-home-subtitle">
                {formatCount(data().total_events, 'upcoming event')} in{' '}
                {formatCount(data().total_cities, 'city', 'cities')}
              </p>
            )}
          </Show>
        </header>

        <Show when={catalog.error}>
          <div class="catalog-error-banner" role="alert">
            <p>Couldn’t load the city list just now.</p>
            <button
              type="button"
              class="catalog-retry-btn"
              onClick={() => refetchCatalog()}
            >
              Try again
            </button>
          </div>
        </Show>

        <Show when={catalogData()}>
          {/* Most active cities */}
          <section class="catalog-section catalog-active-section" aria-labelledby="most-active-heading">
            <div class="catalog-active-toolbar">
              <h2 id="most-active-heading" class="catalog-section-heading catalog-desktop-only">
                Busy today
              </h2>

              <div class="catalog-jump-box ink-box" ref={jumpContainerRef}>
                <input
                  type="text"
                  class="catalog-jump-input"
                  placeholder="Pick a city"
                  aria-label="Pick a city"
                  aria-expanded={jumpOpen()}
                  aria-autocomplete="list"
                  value={jumpQuery()}
                  onFocus={() => {
                    setJumpOpen(true);
                    setJumpIndex(0);
                  }}
                  onInput={(e) => {
                    setJumpQuery(e.currentTarget.value);
                    setJumpOpen(true);
                    setJumpIndex(0);
                  }}
                  onKeyDown={handleJumpKeyDown}
                />
                <Show when={jumpOpen() && jumpQuery().trim().length > 0}>
                  <div class="catalog-jump-dropdown" role="listbox" aria-label="Matching cities">
                    <Show
                      when={jumpMatches().length > 0}
                      fallback={<div class="catalog-jump-empty">No city by that name</div>}
                    >
                      <For each={jumpMatches()}>
                        {(city, idx) => (
                          <button
                            type="button"
                            role="option"
                            aria-selected={idx() === jumpIndex()}
                            class="catalog-jump-option"
                            classList={{ 'catalog-jump-option--active': idx() === jumpIndex() }}
                            onMouseEnter={() => setJumpIndex(idx())}
                            onClick={() => navigateToCity(city)}
                          >
                            <span class="catalog-jump-option-city">
                              {city.city}
                              <span class="catalog-jump-option-country">{city.country}</span>
                            </span>
                            <span class="catalog-jump-option-count catalog-tabular">
                              {formatNumber(city.upcoming_count)}
                            </span>
                          </button>
                        )}
                      </For>
                    </Show>
                  </div>
                </Show>
              </div>
            </div>

            <Show when={topActiveCities().length > 0}>
              <div class="catalog-active-table">
              <ActiveCitiesInk />
              <div class="catalog-active-head">
                <div class="catalog-active-col-city">
                  <span class="catalog-desktop-only catalog-col-head-label">City</span>
                  <h2 class="catalog-mobile-only catalog-mobile-table-heading">
                    Busy today
                  </h2>
                </div>
                <div class="catalog-active-col-num catalog-active-col-today">
                  <span class="catalog-col-head-label">Today</span>
                  <span class="catalog-col-head-sub catalog-desktop-only">
                    {formatShortDayHeading(todayKey())}
                  </span>
                </div>
                <div class="catalog-active-col-num catalog-desktop-only">
                  <span class="catalog-col-head-label">Tomorrow</span>
                  <span class="catalog-col-head-sub">
                    {formatShortDayHeading(tomorrowKey())}
                  </span>
                </div>
                <div class="catalog-active-col-num catalog-desktop-only">
                  <span class="catalog-col-head-label">Next 7 days</span>
                  <span class="catalog-col-head-sub">
                    {formatWeekRangeLabel(todayKey(), nextSevenDaysEndKey(), true)}
                  </span>
                </div>
                <div class="catalog-active-col-num catalog-active-col-upcoming">
                  <span class="catalog-col-head-label">Upcoming</span>
                  <span class="catalog-col-head-sub catalog-desktop-only">All dates</span>
                </div>
              </div>

              <For each={topActiveCities()}>
                {(city) => (
                  <div class="catalog-active-row">
                    <div class="catalog-active-col-city catalog-active-city-cell">
                      <A href={`/cities/${city.slug}`} class="catalog-active-city-link">
                        {city.city}
                      </A>
                      <span class="catalog-active-city-country catalog-desktop-only">
                        {city.country}
                      </span>
                      <span class="catalog-active-city-venues catalog-desktop-only">
                        {formatCount(city.venue_count, 'venue')}
                      </span>
                      <span class="catalog-active-city-meta catalog-mobile-only">
                        {city.country}, {formatCount(city.venue_count, 'venue')}
                      </span>
                    </div>

                    <div class="catalog-active-col-num catalog-active-col-today">
                      <A
                        href={`/cities/${city.slug}?date=today`}
                        class="catalog-active-count catalog-active-count--today catalog-tabular"
                        classList={{ 'catalog-active-count--zero': city.today_count === 0 }}
                      >
                        {formatNumber(city.today_count)}
                      </A>
                    </div>
                    <div class="catalog-active-col-num catalog-desktop-only">
                      <A
                        href={`/cities/${city.slug}?date=tomorrow`}
                        class="catalog-active-count catalog-tabular"
                        classList={{ 'catalog-active-count--zero': city.tomorrow_count === 0 }}
                      >
                        {formatNumber(city.tomorrow_count)}
                      </A>
                    </div>
                    <div class="catalog-active-col-num catalog-desktop-only">
                      <A
                        href={`/cities/${city.slug}`}
                        class="catalog-active-count catalog-tabular"
                        classList={{ 'catalog-active-count--zero': city.next_week_count === 0 }}
                      >
                        {formatNumber(city.next_week_count)}
                      </A>
                    </div>
                    <div class="catalog-active-col-num catalog-active-col-upcoming">
                      <A
                        href={`/cities/${city.slug}`}
                        class="catalog-active-count catalog-tabular"
                      >
                        {formatNumber(city.upcoming_count)}
                      </A>
                    </div>
                  </div>
                )}
              </For>
              </div>
            </Show>
          </section>

          {/* Later tonight */}
          <Show when={visibleTonightEvents().length > 0 || todayByCity().length > 0}>
            <section class="catalog-section catalog-tonight-section">
              <InkTide edge="top" />
              <div class="catalog-tonight-header">
                <div class="catalog-tonight-title-row">
                  <h2 class="catalog-tonight-heading">
                    <span class="catalog-desktop-only">
                      Later tonight, from {tonightEventsForCountry().fromLabel}
                    </span>
                    <span class="catalog-mobile-only">Later tonight</span>
                  </h2>
                  <InkVignette name="notes" onBand class="catalog-tonight-notes" />
                </div>

                <div class="catalog-tonight-controls">
                  <span class="catalog-tonight-meta catalog-desktop-only">
                    {formatNumber(visibleTonightEvents().length)} of today’s{' '}
                    {formatCount(tonightCountryGroup()?.todayCount ?? 0, 'event')}
                    <Show when={countryGroups().length === 1}>
                      {' '}
                      in {formatCountryWithArticle(activeTonightCountry())}
                    </Show>
                    <Show when={countryGroups().length > 3}> in</Show>
                  </span>
                  <span class="catalog-tonight-meta catalog-mobile-only">
                    From {tonightEventsForCountry().fromLabel}
                    <Show when={countryGroups().length === 1}>
                      , in {formatCountryWithArticle(activeTonightCountry())}
                    </Show>
                    <Show when={countryGroups().length > 3}>, in</Show>
                  </span>

                  <Show when={countryGroups().length > 1 && countryGroups().length <= 3}>
                    <div
                      class="catalog-tonight-countries"
                      role="tablist"
                      aria-label="Country for tonight"
                    >
                      <For each={countryGroups()}>
                        {(group) => (
                          <button
                            type="button"
                            role="tab"
                            aria-selected={activeTonightCountry() === group.country}
                            class="catalog-tonight-country-tab"
                            classList={{
                              'catalog-tonight-country-tab--active':
                                activeTonightCountry() === group.country,
                            }}
                            onClick={() => setSelectedTonightCountry(group.country)}
                          >
                            {group.country}
                          </button>
                        )}
                      </For>
                    </div>
                  </Show>

                  <Show when={countryGroups().length > 3}>
                    <div class="catalog-tonight-country-picker" ref={tonightPickerRef}>
                      <button
                        type="button"
                        class="catalog-tonight-country-btn"
                        aria-haspopup="menu"
                        aria-expanded={tonightMenuOpen()}
                        aria-label="Country for tonight"
                        onClick={() => setTonightMenuOpen((open) => !open)}
                      >
                        <span>{formatCountryWithArticle(activeTonightCountry())}</span>
                        <ChevronDownIcon />
                      </button>
                      <Show when={tonightMenuOpen()}>
                        <div
                          class="catalog-tonight-country-popover"
                          role="menu"
                          aria-label="Country for tonight"
                        >
                          <For each={countryGroups()}>
                            {(group) => (
                              <button
                                type="button"
                                role="menuitemradio"
                                aria-checked={activeTonightCountry() === group.country}
                                class="catalog-tonight-country-option"
                                classList={{
                                  'catalog-tonight-country-option--active':
                                    activeTonightCountry() === group.country,
                                }}
                                onClick={() => {
                                  setSelectedTonightCountry(group.country);
                                  setTonightMenuOpen(false);
                                }}
                              >
                                <span>{formatCountryWithArticle(group.country)}</span>
                                <span class="catalog-tonight-country-option-count catalog-tabular">
                                  {formatNumber(group.todayCount)}
                                </span>
                              </button>
                            )}
                          </For>
                        </div>
                      </Show>
                    </div>
                  </Show>
                </div>
              </div>

              <Show when={visibleTonightEvents().length > 0}>
                <TonightPosters events={visibleTonightEvents()} dayKey={todayKey()} />
              </Show>

              <Show when={todayByCity().length > 0}>
                <div class="catalog-today-by-city ink-rule ink-rule--fine">
                  <h3 class="catalog-today-by-city-heading">Today by city</h3>
                  <div class="catalog-today-by-city-list">
                    <For each={todayByCity()}>
                      {(city) => (
                        <A
                          href={`/cities/${city.slug}?date=today`}
                          class="catalog-today-city-item"
                        >
                          <span class="catalog-today-city-name">{city.city}</span>
                          <span class="catalog-today-city-count catalog-tabular">
                            {formatNumber(city.today_count)}
                          </span>
                        </A>
                      )}
                    </For>
                    <Show when={tonightCountryGroup()}>
                      {(group) => (
                        <button
                          type="button"
                          class="catalog-today-city-all"
                          onClick={() => jumpToDirectoryCountry(group().country)}
                        >
                          All {formatCount(group().cityCount, 'city', 'cities')}
                        </button>
                      )}
                    </Show>
                  </div>
                </div>
              </Show>
              <InkTide edge="bottom" />
            </section>
          </Show>

          {/* All cities directory */}
          <section id="directory" class="catalog-section catalog-directory-section">
            <div class="catalog-directory-header">
              <h2 class="catalog-section-heading catalog-directory-title">
                All {formatCount(catalogData()!.total_cities, 'city', 'cities')}
              </h2>
              <div class="catalog-directory-tabs" role="tablist" aria-label="City directory order">
                <button
                  type="button"
                  role="tab"
                  aria-selected={directoryOrder() === 'country'}
                  class="catalog-directory-tab"
                  classList={{ 'catalog-directory-tab--active': directoryOrder() === 'country' }}
                  onClick={() => setDirectoryOrder('country')}
                >
                  By country
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={directoryOrder() === 'az'}
                  class="catalog-directory-tab"
                  classList={{ 'catalog-directory-tab--active': directoryOrder() === 'az' }}
                  onClick={() => setDirectoryOrder('az')}
                >
                  A to Z
                </button>
              </div>
            </div>

            <p class="catalog-directory-mobile-caption catalog-mobile-only">
              Numbers are upcoming events
            </p>

            <Show
              when={directoryOrder() === 'country'}
              fallback={
                <div class="catalog-az-grid ink-rule">
                  <For each={citiesAlpha()}>
                    {(city) => (
                      <A href={`/cities/${city.slug}`} class="catalog-dir-city-link">
                        <span class="catalog-dir-city-name">{city.city}</span>
                        <span class="catalog-dir-city-count catalog-tabular">
                          {formatNumber(city.upcoming_count)}
                        </span>
                      </A>
                    )}
                  </For>
                </div>
              }
            >
              <div class="catalog-countries-list ink-rule">
                <div class="catalog-countries-head ink-rule ink-rule--bottom ink-rule--fine catalog-desktop-only">
                  <span class="catalog-countries-head-name">Country</span>
                  <span class="catalog-countries-head-num">Cities</span>
                  <span class="catalog-countries-head-num">Upcoming</span>
                </div>

                <For each={countryGroups()}>
                  {(group) => {
                    const isExpanded = () => !!expandedCountries()[group.country];
                    return (
                      <div class="catalog-country-group">
                        <button
                          type="button"
                          class="catalog-country-row"
                          classList={{ 'catalog-country-row--open': isExpanded() }}
                          aria-expanded={isExpanded()}
                          onClick={() => toggleCountry(group.country)}
                        >
                          <span class="catalog-country-name">{group.country}</span>
                          <span class="catalog-country-preview catalog-desktop-only">
                            <Show when={!isExpanded()}>{group.previewText}</Show>
                          </span>
                          <span class="catalog-country-cities catalog-tabular catalog-desktop-only">
                            {formatNumber(group.cityCount)}
                          </span>
                          <span class="catalog-country-cities catalog-mobile-only">
                            {formatCount(group.cityCount, 'city', 'cities')}
                          </span>
                          <span class="catalog-country-upcoming catalog-tabular catalog-desktop-only">
                            {formatNumber(group.upcomingCount)}
                          </span>
                          <span class="catalog-country-chevron">
                            <ChevronDownIcon rotated={isExpanded()} />
                          </span>
                        </button>

                        <Show when={isExpanded()}>
                          <div class="catalog-country-cities-grid">
                            <For each={group.cities}>
                              {(city) => (
                                <A href={`/cities/${city.slug}`} class="catalog-dir-city-link">
                                  <span class="catalog-dir-city-name">{city.city}</span>
                                  <span class="catalog-dir-city-count catalog-tabular">
                                    {formatNumber(city.upcoming_count)}
                                  </span>
                                </A>
                              )}
                            </For>
                          </div>
                        </Show>
                      </div>
                    );
                  }}
                </For>
              </div>
            </Show>
          </section>
        </Show>
      </main>

      <Footer cityName={footerCity().city} citySlug={footerCity().slug} />
    </div>
  );
}
